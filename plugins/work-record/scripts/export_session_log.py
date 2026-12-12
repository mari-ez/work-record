#!/usr/bin/env python3
"""세션 로그 자동 저장 (Stop 훅).

응답이 끝날 때마다 이 세션 대화 원문을 마크다운으로 바꿔
~/.claude/pending-logs/<프로젝트 폴더 이름>/YYYY-MM-DD_<첫 요청 앞부분>_<세션ID 앞 8자리>.md 에 쓴다.
요약이 아니라 원문이다. 세션을 마무리할 때 wrap-up 스킬이 이 파일을 볼트로 복사한다.

- 설정 파일의 exclude_paths 아래에서 연 세션은 남기지 않는다(대외비 작업 폴더 등).
  설정 파일이 없거나(「일일보고 설정」 전) 깨져 읽을 수 없으면 제외 폴더를 확인할 수 없으므로 아무것도 남기지 않는다.
- 사람이 쓴 말과 Claude 답만 남긴다. 불러온 스킬 본문 · 시스템 안내(isMeta)와
  VS Code가 붙이는 열린 파일 · 선택 영역 꼬리표(파일 절대경로 포함)는 뺀다.
- 서브에이전트를 쓴 세션은 끝에 「부록 - 서브에이전트 작업 과정」을 붙인다(도구 결과 본문은 뺀다).
- 실패해도 Claude 작업을 막지 않도록 항상 0으로 끝난다.
"""
import json
import os
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import wr_config  # noqa: E402

KST = timezone(timedelta(hours=9))
PENDING_ROOT = Path.home() / ".claude" / "pending-logs"
TOOL_INPUT_KEYS = ("url", "query", "file_path", "path", "pattern", "command", "description", "prompt")


def text_of(content):
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(
            c.get("text", "") for c in content if isinstance(c, dict) and c.get("type") == "text"
        )
    return ""


def to_kst(ts):
    try:
        return datetime.fromisoformat(ts.replace("Z", "+00:00")).astimezone(KST)
    except Exception:
        return None


def one_line(s, limit):
    s = re.sub(r"\s+", " ", str(s)).strip()
    return s if len(s) <= limit else s[:limit] + "…"


def fence_for(text):
    fence = "```"
    while fence in text:
        fence += "`"
    return fence


def summarize_tool_input(name, inp):
    if not isinstance(inp, dict):
        return one_line(inp, 200)
    if name == "Bash" and inp.get("command"):
        cmd = re.sub(r'^\s*cd\s+("[^"]*"|\S+)\s*(&&|;)\s*', "", inp["command"])
        return one_line(cmd, 200)
    for key in TOOL_INPUT_KEYS:
        if inp.get(key):
            return one_line(inp[key], 200)
    return one_line(json.dumps(inp, ensure_ascii=False), 200)


# ── 서브에이전트 부록 ─────────────────────────────────────────
# 서브에이전트 대화는 <세션ID>/subagents/agent-*.jsonl 에 따로 쌓인다.
# 무엇을 시켰는지 / 어떤 도구를 불렀는지 / 에이전트가 남긴 말만 뽑는다.

def build_subagent_section(jsonl_file):
    sub_dir = jsonl_file.with_suffix("") / "subagents"
    if not sub_dir.is_dir():
        return []

    agents = []
    for f in sub_dir.glob("agent-*.jsonl"):
        meta = {}
        meta_file = f.with_suffix(".meta.json")
        if meta_file.exists():
            try:
                meta = json.loads(meta_file.read_text(encoding="utf-8"))
            except Exception:
                meta = {}
        prompt, calls, texts, errors = "", [], [], {}
        first_ts = last_ts = None
        try:
            with open(f, encoding="utf-8") as fh:
                for line in fh:
                    try:
                        e = json.loads(line)
                    except Exception:
                        continue
                    ts = e.get("timestamp")
                    if ts:
                        first_ts = first_ts or ts
                        last_ts = ts
                    msg = e.get("message")
                    if not isinstance(msg, dict):
                        continue
                    content = msg.get("content")
                    if e.get("type") == "user" and not prompt and isinstance(content, str):
                        prompt = content
                        continue
                    if not isinstance(content, list):
                        continue
                    for b in content:
                        if not isinstance(b, dict):
                            continue
                        if b.get("type") == "tool_use":
                            calls.append((to_kst(ts) if ts else None, b.get("name", "?"),
                                          summarize_tool_input(b.get("name"), b.get("input")), b.get("id")))
                        elif b.get("type") == "tool_result" and b.get("is_error"):
                            errors[b.get("tool_use_id")] = one_line(text_of(b.get("content")), 150)
                        elif b.get("type") == "text" and e.get("type") == "assistant" and b.get("text", "").strip():
                            texts.append(b["text"].strip())
        except Exception:
            continue
        agents.append({"meta": meta, "prompt": prompt, "calls": calls, "texts": texts,
                       "errors": errors, "first": first_ts or "", "last": last_ts or ""})

    if not agents:
        return []

    agents.sort(key=lambda a: a["first"])
    lines = ["", "# 부록 - 서브에이전트 작업 과정", "",
             "도구 결과(웹페이지 본문 등)는 뺐다. 최종 보고 전문은 본문에도 있다.", ""]
    for i, a in enumerate(agents, 1):
        m = a["meta"]
        start, end = to_kst(a["first"]), to_kst(a["last"])
        if start and end:
            mins = int((end - start).total_seconds() // 60)
            span = "{} ~ {} ({}분)".format(start.strftime("%m-%d %H:%M"), end.strftime("%H:%M"), mins)
        else:
            span = "-"
        lines += ["## 서브에이전트 {} - {}".format(i, m.get("description", "(설명 없음)")), "",
                  "| 항목 | 값 |", "|------|-----|",
                  "| 종류 | {} |".format(m.get("agentType", "-")),
                  "| 시간 | {} |".format(span),
                  "| 도구 호출 | {}회 (실패 {}회) |".format(len(a["calls"]), len(a["errors"])), ""]
        if a["prompt"]:
            fence = fence_for(a["prompt"])
            lines += ["### 지시", "", fence + "text", a["prompt"].strip(), fence, ""]
        if a["calls"]:
            trace = []
            for t, name, summary, tid in a["calls"]:
                stamp = t.strftime("%H:%M:%S") if t else "--:--:--"
                row = "{}  {:<10} {}".format(stamp, name, summary)
                if tid in a["errors"]:
                    row += "  → 실패: " + a["errors"][tid]
                trace.append(row)
            body = "\n".join(trace)
            fence = fence_for(body)
            lines += ["### 도구 호출", "", fence + "text", body, fence, ""]
        if a["texts"]:
            lines += ["### 에이전트가 남긴 말", ""]
            for t in a["texts"]:
                lines += [t, ""]
        lines += ["---", ""]
    return lines


def find_transcript(payload):
    path = payload.get("transcript_path") or ""
    if path and Path(path).exists():
        return Path(path)
    sid = payload.get("session_id") or ""
    projects = Path.home() / ".claude" / "projects"
    if sid and projects.is_dir():
        for d in projects.iterdir():
            cand = d / (sid + ".jsonl")
            if cand.exists():
                return cand
    return None


def main():
    try:
        raw = sys.stdin.buffer.read().decode("utf-8", "replace")
        payload = json.loads(raw) if raw.strip() else {}
    except Exception:
        payload = {}

    jsonl_file = find_transcript(payload)
    if not jsonl_file:
        return

    entries = []
    with open(jsonl_file, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                entries.append(json.loads(line))
            except Exception:
                continue

    cwd = next((e.get("cwd", "") for e in entries if isinstance(e, dict) and e.get("cwd")), "")
    if not wr_config.exists():
        return
    try:
        cfg = wr_config.load()
    except wr_config.ConfigError:
        return
    if not cfg.get("name"):  # 「일일보고 설정」을 마친 뒤(이름 · 제외 폴더를 정한 뒤)부터 기록한다
        return
    if wr_config.excluded(cwd, cfg):
        return

    conversation = []
    for e in entries:
        if e.get("type") not in ("user", "assistant") or e.get("isSidechain") or e.get("isMeta"):
            continue
        msg = e.get("message", {})
        if not isinstance(msg, dict):
            continue
        text = wr_config.clean(text_of(msg.get("content", [])))
        if text:
            conversation.append({"role": e["type"], "text": text, "timestamp": e.get("timestamp", "")})
    if not conversation:
        return

    first_ts = next((c["timestamp"] for c in conversation if c["timestamp"]), "")
    dt = to_kst(first_ts) if first_ts else None
    date_str = (dt or datetime.now(KST)).strftime("%Y-%m-%d")

    session_id = payload.get("session_id") or jsonl_file.stem
    sid8 = session_id[:8]
    project = Path(cwd).name if cwd else "unknown"
    first_user = next((c["text"] for c in conversation if c["role"] == "user"), "")
    # 파일 이름은 볼트 · 커밋 메시지에도 남으므로 키 · 토큰을 먼저 가린다
    named, _ = wr_config.mask_secrets(first_user)
    preview = re.sub(r"[^\w가-힣]", "_", named)[:25].strip("_")

    out_dir = PENDING_ROOT / project
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / "{}_{}_{}.md".format(date_str, preview, sid8)

    lines = [
        "# 세션 로그 - " + date_str, "",
        "| 항목 | 값 |", "|------|-----|",
        "| 세션 ID | `{}...` |".format(sid8),
        "| 작업 폴더 | `{}` |".format(project),
        "| 대화 수 | {}턴 |".format(len([c for c in conversation if c["role"] == "user"])), "",
        "---", "",
    ]
    turn = 0
    for c in conversation:
        if c["role"] == "user":
            turn += 1
            lines += ["## Turn {} - 요청".format(turn), "", c["text"], ""]
        else:
            lines += ["## Turn {} - 응답".format(turn), "", c["text"], "", "---", ""]
    try:
        lines += build_subagent_section(jsonl_file)
    except Exception:
        pass

    out_path.write_text("\n".join(lines), encoding="utf-8")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        pass
    sys.exit(0)
