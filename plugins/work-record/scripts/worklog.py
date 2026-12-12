#!/usr/bin/env python3
"""일일보고 도우미 (결정론 코어). 문장은 만들지 않고, 어디에 어떻게 넣을지만 맡는다.

볼트의 월별 파일 <볼트>/<report_dir>/YYYY.MM.md 에 날짜별 엔트리를 최신이 위로 쌓는다.

    ### 2026-11-26
    (빈 줄)
    **[팀공유]**
    (빈 줄)
    일일보고 (이름) - 2026. 11. 26. (목)
    ...
    ---
    (빈 줄)
    **[작업기록]**
    (빈 줄)
    일일보고 (이름) - 2026. 11. 26. (목)
    ...
    ---

명령
  config                                  설정 · 볼트 · 원격 상태 보기 (설정이 없으면 종료 코드 3)
  setup --name 이름 [--vault 폴더] [--exclude 폴더 ...]
                                          설정 저장 + 볼트 폴더 · 깃 · 이번 달 파일 만들기
                                          --exclude: 세션 로그를 남기지 않을 폴더(대외비 작업 폴더). 여러 번 쓸 수 있다
  remote-check                            원격 저장소가 깃허브 비공개인지 확인. 비공개일 때만 이후 올리기를 허용한다
  tmpdir                                  재료 · 본문을 쓸 새 임시 폴더를 만들고 경로를 출력 (하루 지난 임시 폴더는 지운다)
  commit [--date D]                       그 달 파일을 직접 고친 뒤 커밋 (비공개로 확인한 원격이면 올린다)
  path [--date D]                         그 달 파일 경로
  show [--date D] [--section 작업기록|팀공유]  그날 엔트리(또는 한 칸) 출력
  prev [--date D]                         그날 이전 가장 최근 팀공유 (「이후 업무」 · 링크 이어 받기용)
  insert --section 작업기록|팀공유 --body-file F [--date D]
                                          본문 끼워 넣기. 작업기록은 이어 붙이고, 팀공유는 이미 있으면 멈춘다
  sessions [--date D] --out F             그날 Claude Code 세션 대화(그날 턴만)를 모아 F 에 쓴다

D 는 YYYY-MM-DD, 빼면 오늘(한국 시간).
"""
import argparse
import json
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import wr_config  # noqa: E402

KST = timezone(timedelta(hours=9))
TMP_ROOT = Path.home() / ".cache" / "work-record" / "tmp"
WORKLOG = "**[작업기록]**"
SHARE = "**[팀공유]**"
WEEKDAYS = "월화수목금토일"
GITIGNORE = """.DS_Store
.obsidian/workspace.json
.obsidian/workspace-mobile.json
.obsidian/cache
.obsidian/.trash/
.trash/
"""


# ── 공통 ─────────────────────────────────────────────

def today():
    return datetime.now(KST).date()


def parse_date(s):
    return datetime.strptime(s, "%Y-%m-%d").date() if s else today()


def load_config():
    try:
        return wr_config.load()
    except wr_config.ConfigError as exc:
        sys.stderr.write(str(exc) + "\n설정 파일을 고치거나 지운 뒤 setup 을 다시 하세요.\n")
        sys.exit(5)


def need_config():
    if not wr_config.exists():
        sys.stderr.write("설정 없음: 먼저 setup 으로 이름과 볼트 위치를 정하세요.\n")
        sys.exit(3)
    cfg = load_config()
    if not cfg.get("name"):
        sys.stderr.write("설정에 이름이 없습니다: setup --name 으로 넣으세요.\n")
        sys.exit(3)
    return cfg


def month_file(cfg, d):
    return wr_config.report_dir(cfg) / "{}.{:02d}.md".format(d.year, d.month)


def title_line(cfg, d):
    return "일일보고 ({}) - {}. {}. {}. ({})".format(cfg["name"], d.year, d.month, d.day, WEEKDAYS[d.weekday()])


def ensure_month_file(path, d):
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("# {}.{:02d} 일일업무보고\n\n---\n".format(d.year, d.month), encoding="utf-8")


def find_day_block(lines, d):
    """(제목 줄, 끝 구분선 줄) 인덱스. 끝 구분선은 다음 ### 직전의 --- 다."""
    heading = "### " + d.isoformat()
    start = next((i for i, l in enumerate(lines) if l.strip() == heading), None)
    if start is None:
        return None
    end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith("### ")), len(lines))
    sep = end
    for i in range(end - 1, start, -1):
        if lines[i].strip() == "---":
            sep = i
            break
    return start, sep


def find_section(lines, block, header):
    """그날 블록 안 한 칸의 (헤더 줄, 그 칸 끝) 인덱스. 칸 끝은 다음 --- 다."""
    start, sep = block
    h = next((i for i in range(start, sep) if lines[i].strip() == header), None)
    if h is None:
        return None
    e = next((i for i in range(h + 1, sep) if lines[i].strip() == "---"), sep)
    return h, e


# ── 깃 ───────────────────────────────────────────────

def git(vault, *args):
    return subprocess.run(["git", "-C", str(vault)] + list(args), capture_output=True, text=True)


def repo_state(vault):
    """'own' 볼트 자체가 저장소 / 'none' 저장소 아님 / 'inside' 다른 저장소 안에 있음.
    볼트 폴더가 아직 없으면 위로 올라가며 처음 있는 폴더로 판단한다(만들기 전에 막으려고)."""
    probe = Path(vault).expanduser()
    while not probe.is_dir() and probe != probe.parent:
        probe = probe.parent
    r = git(probe, "rev-parse", "--show-toplevel")
    if r.returncode != 0:
        return "none"
    top = Path(r.stdout.strip()).resolve()
    return "own" if top == Path(vault).expanduser().resolve() else "inside"


def origin_url(vault):
    return git(vault, "remote", "get-url", "origin").stdout.strip() if Path(vault).is_dir() else ""


def commit_and_push(cfg, path, message):
    """그 파일만 커밋하고, 비공개로 확인한 원격일 때만 올린다. 실패해도 기록은 파일에 남아 있다."""
    vault = wr_config.vault(cfg)
    state = repo_state(vault)
    if state == "none":
        return "깃 저장소가 아니라 커밋은 건너뜀"
    if state == "inside":
        return "볼트가 다른 깃 저장소 안에 있어 커밋하지 않음 (setup 을 다시 확인하세요)"
    if not (git(vault, "config", "user.name").stdout.strip() and git(vault, "config", "user.email").stdout.strip()):
        # 없으면 깃이 「맥 계정@컴퓨터이름」으로 작성자를 지어 커밋하므로 멈춘다
        return "커밋하지 않음 (깃 작성자 user.name · user.email 이 없음 - daily-report 「처음 한 번」 2단계)"
    rel = str(path.relative_to(vault))
    git(vault, "add", "--", rel)
    if git(vault, "diff", "--cached", "--quiet", "--", rel).returncode == 0:
        return "바뀐 것 없음"
    r = git(vault, "commit", "-q", "-m", message, "--", rel)
    if r.returncode != 0:
        return "커밋 실패: " + (r.stderr.strip().splitlines() or ["?"])[-1]
    url = origin_url(vault)
    if not url:
        return "커밋함 (원격 저장소 없음)"
    if url != cfg.get("push_ok_remote"):
        return "커밋함 (원격이 비공개로 확인되지 않아 올리지 않음 - remote-check 를 하세요)"
    vis = visibility(url)
    if vis != "PRIVATE":
        if vis:  # 공개 등으로 바뀐 것이 확인되면 허용을 거둔다
            cfg["push_ok_remote"] = ""
            wr_config.save(cfg)
            return "커밋함 (원격 저장소가 비공개가 아니게 바뀌어 올리지 않음 - remote-check 를 하세요)"
        # gh 가 없거나 로그아웃 · 시간 초과로 확인 못 하면 이번에는 올리지 않는다(허용은 남겨 둠)
        return "커밋함 (비공개인지 지금 확인하지 못해 올리지 않음 - gh 로그인을 확인하세요)"
    p = git(vault, "push", "-q")
    return "커밋 · 올리기 완료" if p.returncode == 0 else "커밋함 (올리기 실패 - 다음에 다시 올림)"


# ── 명령 ─────────────────────────────────────────────

def cmd_config(a):
    if not wr_config.exists():
        print("설정 없음")
        return 3
    cfg = load_config()
    print(json.dumps(cfg, ensure_ascii=False, indent=2))
    v = wr_config.vault(cfg)
    state = repo_state(v)
    print("볼트 있음" if v.is_dir() else "볼트 폴더 없음")
    print({"own": "깃 저장소", "none": "깃 저장소 아님", "inside": "주의: 볼트가 다른 깃 저장소 안에 있음"}[state])
    url = origin_url(v) if state == "own" else ""
    print("원격: " + (url or "없음"))
    if url:
        print("올리기: " + ("허용 (비공개 확인됨)" if url == cfg.get("push_ok_remote") else "안 함 (remote-check 필요)"))
    return 0


def cmd_setup(a):
    cfg = load_config()
    if a.name:
        cfg["name"] = a.name.strip()
    if a.vault:
        cfg["vault"] = str(Path(a.vault).expanduser())
    if not cfg.get("name"):
        sys.stderr.write("--name 이 필요합니다\n")
        return 2
    v = wr_config.vault(cfg)
    if repo_state(v) == "inside":
        sys.stderr.write("볼트 폴더가 다른 깃 저장소 안에 있습니다: {}\n"
                         "그 저장소에 업무 기록이 섞이지 않도록 다른 위치를 고르세요.\n".format(v))
        return 6
    for raw in a.exclude or []:
        ex = Path(raw).expanduser()
        if not ex.is_absolute():
            sys.stderr.write("남기지 않을 폴더는 전체 경로로 넣으세요(맥: ~/ 또는 / 로 시작, 윈도우: C:\\ 처럼 드라이브로 시작): {}\n".format(raw))
            return 7
        if not ex.is_dir():
            sys.stderr.write("남기지 않을 폴더가 없습니다(오타 확인): {}\n".format(ex))
            return 7
        ex = str(ex.resolve())
        if ex not in cfg["exclude_paths"]:
            cfg["exclude_paths"].append(ex)
    wr_config.save(cfg)

    done = []
    for d in (wr_config.report_dir(cfg), wr_config.session_log_dir(cfg) / "업무", wr_config.session_log_dir(cfg) / "개인"):
        if not d.is_dir():
            d.mkdir(parents=True, exist_ok=True)
            done.append("폴더 만듦: " + str(d.relative_to(v)))
    gi = v / ".gitignore"
    if not gi.exists():
        gi.write_text(GITIGNORE, encoding="utf-8")
        done.append(".gitignore 만듦")
    if repo_state(v) == "none":
        git(v, "init", "-q", "-b", "main")
        done.append("깃 저장소 만듦")
    d = today()
    mf = month_file(cfg, d)
    if not mf.exists():
        ensure_month_file(mf, d)
        done.append("이번 달 파일 만듦: " + mf.name)
    print("설정 저장: " + str(wr_config.CONFIG_PATH))
    for line in done or ["이미 준비돼 있음"]:
        print("- " + line)
    print("- 세션 로그를 남기지 않는 폴더: " + (", ".join(cfg["exclude_paths"]) or "없음"))
    missing = [k for k in ("user.name", "user.email") if not git(v, "config", k).stdout.strip()]
    if missing:
        print("- 확인 필요: 깃 작성자({})가 없습니다. 넣기 전까지 도우미는 커밋하지 않습니다".format(" · ".join(missing)))
    if origin_url(v) and origin_url(v) != cfg.get("push_ok_remote"):
        print("- 확인 필요: 원격 저장소가 있습니다. remote-check 로 비공개인지 확인하기 전에는 올리지 않습니다")
    return 0


def cmd_remote_check(a):
    cfg = need_config()
    v = wr_config.vault(cfg)
    if repo_state(v) != "own":
        print("볼트가 자기 깃 저장소가 아닙니다 - 올리지 않음")
        return 1
    url = origin_url(v)
    if not url:
        print("원격 저장소 없음")
        return 0
    vis = visibility(url)
    if vis == "PRIVATE":
        cfg["push_ok_remote"] = url
        wr_config.save(cfg)
        print("비공개 저장소 확인 - 앞으로 기록을 올립니다: " + url)
        return 0
    cfg["push_ok_remote"] = ""
    wr_config.save(cfg)
    if vis:
        print("경고: 원격 저장소가 비공개가 아닙니다({}). 올리지 않습니다: {}".format(vis, url))
    else:
        print("원격 저장소가 비공개인지 확인하지 못했습니다(gh 로그인 · 깃허브 저장소인지 확인). 올리지 않습니다: " + url)
    return 1


def visibility(url):
    """깃허브 저장소 공개 여부(PRIVATE · PUBLIC · INTERNAL). gh 가 없거나 확인 못 하면 빈 문자열."""
    try:
        r = subprocess.run(["gh", "repo", "view", url, "--json", "visibility", "-q", ".visibility"],
                           capture_output=True, text=True, timeout=20)
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return ""
    return r.stdout.strip().upper() if r.returncode == 0 else ""


def cmd_tmpdir(a):
    TMP_ROOT.mkdir(parents=True, exist_ok=True)
    cutoff = time.time() - 24 * 3600
    for old in TMP_ROOT.iterdir():  # 이 도우미가 만든 임시 폴더 중 하루 지난 것만
        if old.is_dir() and old.stat().st_mtime < cutoff:
            shutil.rmtree(old, ignore_errors=True)
    d = TMP_ROOT / datetime.now(KST).strftime("%Y%m%d-%H%M%S-%f")
    d.mkdir()
    print(d)
    return 0


def cmd_commit(a):
    cfg = need_config()
    path = month_file(cfg, parse_date(a.date))
    if not path.exists():
        print("그 달 파일이 없습니다: " + str(path))
        return 1
    print(commit_and_push(cfg, path, "docs(worklog): {} 직접 수정".format(parse_date(a.date).isoformat())))
    return 0


def cmd_path(a):
    cfg = need_config()
    print(month_file(cfg, parse_date(a.date)))
    return 0


def cmd_show(a):
    cfg = need_config()
    d = parse_date(a.date)
    path = month_file(cfg, d)
    if not path.exists():
        return 0
    lines = path.read_text(encoding="utf-8").split("\n")
    block = find_day_block(lines, d)
    if not block:
        return 0
    if a.section:
        sec = find_section(lines, block, WORKLOG if a.section == "작업기록" else SHARE)
        if sec:
            print("\n".join(lines[sec[0]:sec[1]]).strip())
    else:
        print("\n".join(lines[block[0]:block[1]]).strip())
    return 0


def cmd_prev(a):
    cfg = need_config()
    d = parse_date(a.date)
    files = sorted(wr_config.report_dir(cfg).glob("[0-9][0-9][0-9][0-9].[0-9][0-9].md"), reverse=True)
    for f in files:
        lines = f.read_text(encoding="utf-8").split("\n")
        days = []
        for l in lines:
            m = re.match(r"^### (\d{4}-\d{2}-\d{2})\s*$", l)
            if m:
                days.append(datetime.strptime(m.group(1), "%Y-%m-%d").date())
        for day in sorted(set(days), reverse=True):
            if day >= d:
                continue
            block = find_day_block(lines, day)
            sec = find_section(lines, block, SHARE) if block else None
            if sec:
                print("### " + day.isoformat())
                print("\n".join(lines[sec[0]:sec[1]]).strip())
                return 0
    print("이전 팀공유 없음")
    return 0


def insert_worklog(cfg, lines, d, body):
    block = find_day_block(lines, d)
    if block is None:
        anchor = next((i for i, l in enumerate(lines) if l.strip() == "---"), None)
        if anchor is None:
            raise SystemExit("일일보고 파일 형식이 예상과 다릅니다 (제목 아래 --- 없음)")
        lines[anchor + 1:anchor + 1] = ["", "### " + d.isoformat(), "", WORKLOG, "", title_line(cfg, d), "",
                                        *body.split("\n"), "", "---"]
        return "새 날짜 엔트리에 작업기록 만듦"
    sec = find_section(lines, block, WORKLOG)
    if sec is None:
        start, sep = block
        lines[sep:sep] = ["---", "", WORKLOG, "", title_line(cfg, d), "", *body.split("\n"), ""]
        return "팀공유 아래에 작업기록 만듦"
    h, e = sec
    tail = e
    while tail > h and not lines[tail - 1].strip():
        tail -= 1
    lines[tail:tail] = ["", *body.split("\n")]
    return "기존 작업기록에 이어 붙임"


def insert_share(cfg, lines, d, body):
    share = [SHARE, "", title_line(cfg, d), "", *body.split("\n"), ""]
    block = find_day_block(lines, d)
    if block is None:
        anchor = next((i for i, l in enumerate(lines) if l.strip() == "---"), None)
        if anchor is None:
            raise SystemExit("일일보고 파일 형식이 예상과 다릅니다 (제목 아래 --- 없음)")
        lines[anchor + 1:anchor + 1] = ["", "### " + d.isoformat(), "", *share, "---"]
        return "새 날짜 엔트리에 팀공유 만듦"
    if find_section(lines, block, SHARE):
        sys.stderr.write("그날 팀공유가 이미 있습니다. 고칠 때는 파일을 직접 편집하세요 (사용자가 고친 내용이 최종본).\n")
        sys.exit(4)
    start, _ = block
    pos = start + 1
    while pos < len(lines) and not lines[pos].strip():
        pos += 1
    lines[pos:pos] = [*share, "---", ""]
    return "작업기록 위에 팀공유 만듦"


def cmd_insert(a):
    cfg = need_config()
    d = parse_date(a.date)
    body = Path(a.body_file).read_text(encoding="utf-8").strip("\n").rstrip()
    if not body.strip():
        raise SystemExit("본문이 비어 있어 기록하지 않습니다")
    for h in (WORKLOG, SHARE):
        if h in body:
            raise SystemExit("본문에 {} 헤더를 넣지 마세요. 헤더와 제목 줄은 스크립트가 붙입니다.".format(h))
    path = month_file(cfg, d)
    ensure_month_file(path, d)
    original = path.read_text(encoding="utf-8")
    lines = original.split("\n")
    if a.section == "작업기록":
        action = insert_worklog(cfg, lines, d, body)
        guard = SHARE
    else:
        action = insert_share(cfg, lines, d, body)
        guard = WORKLOG
    updated = "\n".join(lines)
    # 안전장치: 건드리지 않는 칸의 개수가 바뀌면 쓰지 않는다
    if original.count(guard) != updated.count(guard):
        raise SystemExit("다른 칸이 바뀌어 기록을 멈춥니다 (파일은 그대로)")
    path.write_text(updated, encoding="utf-8")
    print("{}: {}".format(action, path))
    print(commit_and_push(cfg, path, "docs(worklog): {} {}".format(d.isoformat(), a.section)))
    return 0


# ── 그날 세션 대화 모으기 ─────────────────────────────

def cmd_sessions(a):
    cfg = need_config()  # 훅과 같은 원칙: 설정(남기지 않을 폴더) 전에는 모으지 않는다
    d = parse_date(a.date)
    day_start = datetime(d.year, d.month, d.day, tzinfo=KST).timestamp()
    root = Path.home() / ".claude" / "projects"
    out = []
    n_sessions = n_turns = 0
    files = sorted(root.glob("*/*.jsonl"), key=lambda p: p.stat().st_mtime) if root.is_dir() else []
    for f in files:
        if f.stat().st_mtime < day_start:
            continue
        turns, cwd = [], ""
        try:
            with open(f, encoding="utf-8") as fh:
                for line in fh:
                    try:
                        e = json.loads(line)
                    except Exception:
                        continue
                    cwd = cwd or e.get("cwd", "")
                    if e.get("type") not in ("user", "assistant") or e.get("isSidechain") or e.get("isMeta"):
                        continue
                    ts = e.get("timestamp", "")
                    try:
                        t = datetime.fromisoformat(ts.replace("Z", "+00:00")).astimezone(KST)
                    except Exception:
                        continue
                    if t.date() != d:
                        continue
                    msg = e.get("message") or {}
                    content = msg.get("content") if isinstance(msg, dict) else None
                    if isinstance(content, str):
                        text = content
                    elif isinstance(content, list):
                        text = "\n".join(c.get("text", "") for c in content if isinstance(c, dict) and c.get("type") == "text")
                    else:
                        text = ""
                    text = wr_config.clean(text)
                    if not text:
                        continue
                    limit = 3000 if e["type"] == "user" else 1500
                    if len(text) > limit:
                        text = text[:limit] + " …(줄임)"
                    turns.append((t, e["type"], text))
        except Exception:
            continue
        if not turns or wr_config.excluded(cwd, cfg):
            continue
        n_sessions += 1
        n_turns += sum(1 for x in turns if x[1] == "user")
        first_user = next((x[2] for x in turns if x[1] == "user"), "")
        out += ["## {} · {} · {}".format(Path(cwd).name if cwd else "?", re.sub(r"\s+", " ", first_user)[:40], f.stem[:8]), ""]
        for t, role, text in turns:
            out += ["### {} {}".format(t.strftime("%H:%M"), "요청" if role == "user" else "응답"), "", text, ""]
    Path(a.out).write_text("# {} 세션 대화 (그날 턴만)\n\n".format(d.isoformat()) + "\n".join(out), encoding="utf-8")
    print("세션 {}개, 요청 {}개 → {}".format(n_sessions, n_turns, a.out))
    return 0


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("config")
    sub.add_parser("remote-check")
    sub.add_parser("tmpdir")
    sub.add_parser("commit").add_argument("--date")
    s = sub.add_parser("setup")
    s.add_argument("--name")
    s.add_argument("--vault")
    s.add_argument("--exclude", action="append")
    for name in ("path", "prev"):
        sub.add_parser(name).add_argument("--date")
    s = sub.add_parser("show")
    s.add_argument("--date")
    s.add_argument("--section", choices=["작업기록", "팀공유"])
    s = sub.add_parser("insert")
    s.add_argument("--section", choices=["작업기록", "팀공유"], required=True)
    s.add_argument("--body-file", required=True)
    s.add_argument("--date")
    s = sub.add_parser("sessions")
    s.add_argument("--date")
    s.add_argument("--out", required=True)
    a = p.parse_args()
    return {"config": cmd_config, "remote-check": cmd_remote_check, "tmpdir": cmd_tmpdir, "commit": cmd_commit,
            "setup": cmd_setup, "path": cmd_path,
            "show": cmd_show, "prev": cmd_prev, "insert": cmd_insert, "sessions": cmd_sessions}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
