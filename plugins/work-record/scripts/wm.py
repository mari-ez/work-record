#!/usr/bin/env python3
"""업무 지도 도우미 (결정론 코어, 표준 라이브러리만).

업무 지도 데이터는 각자 claude.ai 계정의 업무 지도 페이지 DB에 있고, Claude 가 ArtifactData 도구로 읽고 쓴다.
이 도우미는 DB에 직접 닿지 않는다. ArtifactData list/get 으로 받아 둔 폴더(now_dir)를 읽고,
검사를 통과한 쓰기 목록(ArtifactData batch 의 writes)과 문서 파일을 만든다.

  url [--set 주소]
      이 PC에 기록된 내 업무 지도 주소를 보거나 저장한다(~/.config/work-record/config.json 의 work_map_url).

  areas <out_file> 아이디:묶음:이름 ...
      영역 목록(meta/areas 문서 본문)을 검사해 out_file 에 쓴다. 예: main:실무:주 업무 org:관리:회의·조직

  table <now_dir>
      업무를 한 줄씩 요약한다(세션 업무와 id 맞추기용). 영역 목록도 함께 보인다.

  build <now_dir> <plan.json> <out_dir>
      그날 갱신 계획을 검사하고 writes 배열(JSON)을 stdout 에 찍는다. 요약은 stderr. 걸리면 종료 코드 1.

  reports <out_file> [--from YYYY-MM-DD] [--to YYYY-MM-DD] [--detail]
      볼트의 일일보고(월별 파일)에서 날짜별 [작업기록] 업무 제목과 [팀공유] 업무 줄을 뽑아 개요 파일로 쓴다(소급 재료).
      --detail 을 주면 작업기록 세부 줄도 업무마다 6줄까지 짧게 넣는다.

  backfill <now_dir> <plan.json> <out_dir>
      지난 일일보고로 만든 소급 계획(새 업무 + 날짜별 작업 기록)을 검사하고,
      50개씩 나눈 writes 파일(out_dir/writes-1.json ...)을 만든다. 같은 기록은 두 번 넣지 않는다.

now_dir 은 ArtifactData list/get 에 out_dir 로 준 폴더다(streams/<id>.json, days/<날짜>.json, meta/<id>.json).
"""
import datetime
import glob
import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import wr_config  # noqa: E402

# 영역을 정하지 않은 지도의 기본값. 페이지 틀(work-map.html)의 기본값과 같아야 한다.
DEFAULT_AREAS = [
    {"id": "main", "g": "실무", "n": "주 업무"},
    {"id": "support", "g": "실무", "n": "협업·지원"},
    {"id": "org", "g": "관리", "n": "회의·조직"},
    {"id": "env", "g": "관리", "n": "업무 환경"},
]
STATUS = {"inbox": "분류 전", "doing": "진행 중", "next": "시작 전", "waiting": "대기",
          "paused": "보류", "backlog": "백로그", "done": "완료", "dropped": "폐기"}
ST_ORDER = list(STATUS)
CLOSED = {"done", "dropped"}
KINDS = {"진행", "결정", "완료", "접수", "보류", "재개", "폐기"}
SOURCES = {"", "구두", "메신저", "회의", "메일", "자체"}
# 유형 = 일을 어떤 방식으로 하는지(영역과 따로 고른다). 빈 값 = 일반. 페이지 틀(work-map.html)의 WTYPES 와 같아야 한다.
WORKTYPES = {"": "일반", "ops": "상시 운영", "research": "조사", "db": "DB 개발요청",
             "dev": "화면·기능 개발요청", "reply": "외부 요청 대응", "vendor": "외주 관리", "event": "행사·발표 준비"}
# 이 칸만 바꾸는 갱신은 분류 정리라서 최근 작업일을 바꾸지 않는다(「오늘」 화면에 뜨지 않게)
CLASSIFY_ONLY = {"area", "worktype"}
UPDATABLE = {"title", "area", "worktype", "goal", "status", "progress", "nextAction", "waitingOn", "waitingWhat",
             "prev", "start", "due", "requester", "source", "docs", "note", "focus", "pausedReason", "droppedReason",
             "wbs"}
CONF_UPDATABLE = {"status", "nextAction", "waitingOn", "waitingWhat", "due", "focus", "pausedReason", "droppedReason"}
CONF_LOG_TEXT = "대외비 업무 진행(세부는 지도에 쓰지 않음)"
CONF_NEXT = "세부는 지도에 쓰지 않음"
ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,60}$")
AREA_ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,30}$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
LINT = [
    (re.compile(r"[—–]"), "긴 하이픈은 쓰지 않는다(짧은 하이픈 -)"),
    (re.compile(r"[①-⑳]"), "동그라미 숫자는 쓰지 않는다"),
    (re.compile(r"/Users/|~/|[A-Za-z]:[\\\\/]Users[\\\\/]"), "개인 절대경로는 넣지 않는다(저장소 상대경로나 https 주소)"),
    (re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+"), "이메일 주소는 넣지 않는다"),
    (re.compile(r"(api[_-]?key|token|secret|password|비밀번호|토큰|인증\s?키)\s*[:=]", re.I), "키·토큰·비밀번호 값은 넣지 않는다"),
]
BATCH = 50


def die(msgs):
    for m in msgs:
        print("검사 실패:", m, file=sys.stderr)
    sys.exit(1)


def load_dir(now_dir, coll):
    out = {}
    for f in glob.glob(os.path.join(now_dir, coll, "*.json")):
        raw = json.load(open(f, encoding="utf-8"))
        body = raw.get("data", raw) if isinstance(raw, dict) and isinstance(raw.get("data"), dict) else raw
        out[os.path.basename(f)[:-5]] = body
    return out


def areas_of(metas):
    items = (metas.get("areas") or {}).get("items")
    ok = [a for a in items or [] if isinstance(a, dict) and AREA_ID_RE.match(str(a.get("id", ""))) and a.get("n")]
    return ok or DEFAULT_AREAS


def texts(v):
    if isinstance(v, str):
        yield v
    elif isinstance(v, list):
        for x in v:
            yield from texts(x)
    elif isinstance(v, dict):
        for x in v.values():
            yield from texts(x)


def lint(where, value, errs):
    for t in texts(value):
        for rx, why in LINT:
            if rx.search(t):
                errs.append(f"{where}: {why} -> {t[:60]}")


WBS_STATUS = {"완료", "진행", "예정", "일정 조율 중", "보류", "취소"}


def check_wbs(sid, w, errs):
    """외부 일정표(WBS). 업무 상세 창의 「일정표」 절이 그린다. None 이면 지운다."""
    if w is None:
        return
    if not isinstance(w, dict) or not isinstance(w.get("rows"), list) or not w["rows"]:
        errs.append(f"{sid}: wbs 는 rows(한 줄 이상)를 가진 객체")
        return
    for k in ("title", "from", "received"):
        if not w.get(k):
            errs.append(f"{sid}: wbs.{k} 를 채우세요")
    if w.get("received") and not DATE_RE.match(w["received"]):
        errs.append(f"{sid}: wbs.received 는 YYYY-MM-DD")
    rng = w.get("range") or {}
    if not (DATE_RE.match(rng.get("start", "")) and DATE_RE.match(rng.get("end", ""))):
        errs.append(f"{sid}: wbs.range 에 간트로 그릴 start·end(YYYY-MM-DD)를 넣으세요")
    if w.get("sheet") and not str(w["sheet"]).startswith("https://"):
        errs.append(f"{sid}: wbs.sheet 는 https 주소")
    for i, r in enumerate(w["rows"]):
        where = f"{sid}: wbs.rows[{i}]({r.get('no', '')})"
        if not r.get("no") or not r.get("task"):
            errs.append(f"{where} no·task 는 필수")
        for k in ("start", "end"):
            if r.get(k) and not DATE_RE.match(r[k]):
                errs.append(f"{where} {k} 는 YYYY-MM-DD 또는 빈 값(미정)")
        if r.get("start") and r.get("end") and r["start"] > r["end"]:
            errs.append(f"{where} start 가 end 보다 늦습니다")
        if r.get("status") and r["status"] not in WBS_STATUS:
            errs.append(f"{where} status 는 {sorted(WBS_STATUS)} 중 하나(시트 표기 그대로)")


def match_step(steps, key, sid, errs):
    hits = [i for i, x in enumerate(steps) if x.get("t") == key] or [i for i, x in enumerate(steps) if key in x.get("t", "")]
    if len(hits) != 1:
        errs.append(f"{sid}: 단계 「{key}」를 하나로 찾지 못했습니다(찾은 수 {len(hits)}). 단계 이름을 정확히 적으세요.")
        return None
    return hits[0]


def new_stream(c, date, now, area_ids, errs):
    """새 업무 문서 본문. errs 에 문제를 쌓는다."""
    sid = c.get("id", "")
    body = {"title": "", "area": "", "worktype": "", "goal": "", "status": "doing", "progress": 0, "steps": [], "nextAction": "",
            "waitingOn": "", "waitingWhat": "", "prev": [], "start": date, "due": "", "lastActive": date,
            "requester": "", "source": "자체", "docs": [], "confidential": False, "note": "", "focus": False,
            "pausedReason": "", "droppedReason": ""}
    unknown = set(c) - set(body) - {"id"}
    if unknown:
        errs.append(f"{sid}: 모르는 필드 {sorted(unknown)}")
    body.update({k: v for k, v in c.items() if k != "id"})
    body["steps"] = [{"t": x["t"], "done": bool(x.get("done")), "date": x.get("date") or (date if x.get("done") else "")}
                     for x in body["steps"]]
    body.update({"createdAt": now, "updatedAt": now})
    if not body["title"]:
        errs.append(f"{sid}: title 이 비었습니다")
    if body["area"] not in area_ids:
        errs.append(f"{sid}: area 는 영역 목록 {sorted(area_ids)} 중 하나")
    if body["worktype"] not in WORKTYPES:
        errs.append(f"{sid}: worktype 은 {list(WORKTYPES)} 중 하나(빈 값 = 일반)")
    if body["status"] not in STATUS:
        errs.append(f"{sid}: status 는 {list(STATUS)} 중 하나")
    if body["source"] not in SOURCES:
        errs.append(f"{sid}: source 는 {sorted(SOURCES)} 중 하나")
    if body["status"] == "waiting" and not body["waitingOn"]:
        errs.append(f"{sid}: 대기 상태면 waitingOn 을 채우세요")
    for k in ("start", "due", "lastActive"):
        if body.get(k) and not DATE_RE.match(body[k]):
            errs.append(f"{sid}: {k} 는 YYYY-MM-DD")
    if body.get("confidential"):
        if body.get("steps") or body.get("goal") or body.get("note") or body.get("docs") or body.get("wbs"):
            errs.append(f"{sid}: 대외비 업무에는 단계 · 목표 · 메모 · 문서 · 일정표를 적지 않습니다(일반 이름만)")
        if body.get("nextAction"):
            body["nextAction"] = CONF_NEXT
        body["waitingWhat"] = ""
    lint(sid, body, errs)
    return body


def write_files(payloads, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    writes = []
    for (coll, did), (op, body, ver) in payloads.items():
        fp = os.path.abspath(os.path.join(out_dir, f"{coll}__{did}.json"))
        json.dump(body, open(fp, "w", encoding="utf-8"), ensure_ascii=False)
        w = {"op": op, "collection": coll, "doc_id": did, "file_path": fp}
        if ver is not None:
            w["if_version"] = ver
        writes.append(w)
    return writes


# ── 명령 ─────────────────────────────────────────────

def cmd_url(args):
    try:
        cfg = wr_config.load()
    except wr_config.ConfigError as exc:
        die([str(exc)])
    if args[:1] == ["--set"] and len(args) == 2:
        if not wr_config.exists() or not cfg.get("name"):
            die(["「일일보고 설정」(daily-report 스킬 「처음 한 번」)을 먼저 하세요. 설정 전에는 지도 주소를 저장하지 않습니다"])
        url = args[1].strip()
        if not re.match(r"^https://claude\.ai/(code/)?artifact/[A-Za-z0-9-]+$", url):
            die(["업무 지도 주소는 https://claude.ai/artifact/... 또는 https://claude.ai/code/artifact/... 형식"])
        cfg["work_map_url"] = url
        wr_config.save(cfg)
        print("저장: " + url)
        return
    print(cfg.get("work_map_url") or "없음")


def cmd_areas(out_file, specs):
    items, errs, seen = [], [], set()
    for sp in specs:
        parts = sp.split(":", 2)
        if len(parts) != 3:
            errs.append(f"「{sp}」: 아이디:묶음:이름 형식")
            continue
        aid, g, n = (x.strip() for x in parts)
        if not AREA_ID_RE.match(aid):
            errs.append(f"「{aid}」: 아이디는 영문 소문자 · 숫자 · 하이픈")
        if aid in seen:
            errs.append(f"「{aid}」: 아이디가 겹칩니다")
        if not g or not n:
            errs.append(f"「{sp}」: 묶음과 이름을 채우세요(묶음 예: 실무 · 관리)")
        seen.add(aid)
        items.append({"id": aid, "g": g, "n": n})
    if not 1 <= len(items) <= 12:
        errs.append("영역은 1~12개")
    lint("영역", items, errs)
    if errs:
        die(errs)
    json.dump({"items": items}, open(out_file, "w", encoding="utf-8"), ensure_ascii=False)
    print(" · ".join(f"{a['g']}/{a['n']}({a['id']})" for a in items))


def cmd_table(now_dir):
    streams = load_dir(now_dir, "streams")
    areas = areas_of(load_dir(now_dir, "meta"))
    print("영역: " + " · ".join(f"{a['id']}={a.get('g', '')}/{a['n']}" for a in areas))
    if not streams:
        print("업무 없음 (새 지도이거나 streams 를 아직 받지 않음)")
        return
    rows = sorted(streams.items(), key=lambda kv: (ST_ORDER.index(kv[1].get("status")) if kv[1].get("status") in ST_ORDER else 99,
                                                   "".join(chr(0x10FFFF - ord(c)) for c in kv[1].get("lastActive", ""))))
    for sid, s in rows:
        st = s.get("steps") or []
        steps = f"{sum(1 for x in st if x.get('done'))}/{len(st)}" if st else "-"
        lock = " [대외비]" if s.get("confidential") else ""
        focus = " *오늘" if s.get("focus") else ""
        print(f"{sid:34} {STATUS.get(s.get('status'), s.get('status')):5} {s.get('lastActive', ''):10} {steps:5} {s.get('area', ''):8} {s.get('worktype', '') or '-':8} {s.get('title', '')}{lock}{focus}")
    print(f"\n업무 {len(streams)}개", file=sys.stderr)


def cmd_build(now_dir, plan_path, out_dir):
    plan = json.load(open(plan_path, encoding="utf-8"))
    streams = load_dir(now_dir, "streams")
    days = load_dir(now_dir, "days")
    area_ids = {a["id"] for a in areas_of(load_dir(now_dir, "meta"))}
    versions = plan.get("versions", {})
    date = plan.get("date", "")
    errs, notes = [], []
    if not DATE_RE.match(date):
        errs.append("plan.date 는 YYYY-MM-DD")
    now = datetime.datetime.now(datetime.timezone.utc).isoformat()
    payloads, log, created, conf_new = {}, list(plan.get("log", [])), set(), set()

    for c in plan.get("create", []):
        sid = c.get("id", "")
        if not ID_RE.match(sid):
            errs.append(f"새 업무 id 「{sid}」: 영문 소문자·숫자·하이픈만")
            continue
        if sid in streams:
            errs.append(f"새 업무 id 「{sid}」가 이미 있습니다. update 로 바꾸세요.")
            continue
        c = dict(c)
        c.setdefault("lastActive", date)
        body = new_stream(c, date, now, area_ids, errs)
        payloads[("streams", sid)] = ("set", body, None)
        created.add(sid)
        if body.get("confidential"):
            conf_new.add(sid)
        notes.append(f"+ 새 업무 {sid} 「{body['title']}」 ({STATUS.get(body['status'])})")

    for u in plan.get("update", []):
        sid = u.get("id", "")
        s = streams.get(sid)
        if s is None:
            errs.append(f"업무 id 「{sid}」가 없습니다. table 결과에서 id 를 확인하세요.")
            continue
        ver = versions.get(f"streams/{sid}")
        if not isinstance(ver, int):
            errs.append(f"{sid}: versions 에 \"streams/{sid}\" 의 version 이 없습니다(list 결과에 찍힌 숫자)")
        conf = bool(s.get("confidential"))
        patch = dict(u.get("set", {}))
        bad = set(patch) - (CONF_UPDATABLE if conf else UPDATABLE)
        if bad:
            errs.append(f"{sid}: 바꿀 수 없는 필드 {sorted(bad)}" + (" (대외비 업무는 상태·다음 할 일·대기·마감만)" if conf else ""))
        if conf and patch.get("nextAction"):
            patch["nextAction"] = CONF_NEXT
        if conf and "waitingWhat" in patch:
            patch["waitingWhat"] = ""
        if "status" in patch and patch["status"] not in STATUS:
            errs.append(f"{sid}: status 는 {list(STATUS)} 중 하나")
        if "area" in patch and patch["area"] not in area_ids:
            errs.append(f"{sid}: area 는 영역 목록 {sorted(area_ids)} 중 하나")
        if "worktype" in patch and patch["worktype"] not in WORKTYPES:
            errs.append(f"{sid}: worktype 은 {list(WORKTYPES)} 중 하나(빈 값 = 일반)")
        if "source" in patch and patch["source"] not in SOURCES:
            errs.append(f"{sid}: source 는 {sorted(SOURCES)} 중 하나")
        for k in ("due", "start"):
            if patch.get(k) and not DATE_RE.match(patch[k]):
                errs.append(f"{sid}: {k} 는 YYYY-MM-DD")
        if "wbs" in patch:
            check_wbs(sid, patch["wbs"], errs)
        if "prev" in patch:
            missing = [p for p in patch["prev"] if p not in streams and p not in created]
            if missing:
                errs.append(f"{sid}: 없는 선행 업무 id {missing}")
        steps = [dict(x) for x in (s.get("steps") or [])]
        changed = False
        if (u.get("done_steps") or u.get("add_steps")) and conf:
            errs.append(f"{sid}: 대외비 업무에는 단계를 적지 않습니다")
        for key in u.get("done_steps", []):
            i = match_step(steps, key, sid, errs)
            if i is not None and not steps[i].get("done"):
                steps[i]["done"] = True
                steps[i]["date"] = steps[i].get("date") or date
                changed = True
                notes.append(f"  {sid}: 단계 완료 「{steps[i]['t']}」")
        for x in u.get("add_steps", []):
            steps.append({"t": x["t"], "done": bool(x.get("done")), "date": x.get("date") or (date if x.get("done") else "")})
            changed = True
            notes.append(f"  {sid}: 단계 추가 「{x['t']}」")
        if changed:
            patch["steps"] = steps
        old, new = s.get("status"), patch.get("status", s.get("status"))
        if new != old:
            if new in CLOSED:
                patch["focus"] = False
            if old == "paused" and "pausedReason" not in patch:
                patch["pausedReason"] = ""
            if old == "dropped" and "droppedReason" not in patch:
                patch["droppedReason"] = ""
            if new == "waiting" and not (patch.get("waitingOn") or s.get("waitingOn")):
                errs.append(f"{sid}: 대기로 바꾸면 waitingOn 을 채우세요")
            if new == "dropped" and not (patch.get("droppedReason") or s.get("droppedReason")) and not conf:
                errs.append(f"{sid}: 폐기로 바꾸면 droppedReason(폐기 사유)을 채우세요")
            kind = ("완료" if new == "done" else "폐기" if new == "dropped" else "보류" if new == "paused"
                    else "재개" if old in ("paused", "dropped") else "진행")
            log.append({"stream": sid, "kind": kind, "text": f"상태 변경: {STATUS.get(old, old)} → {STATUS.get(new, new)}"})
        classify_only = bool(u.get("set")) and set(u["set"]) <= CLASSIFY_ONLY and not changed
        if not classify_only:
            patch["lastActive"] = date
        patch["updatedAt"] = now
        lint(sid, patch, errs)
        payloads[("streams", sid)] = ("update", patch, ver)
        shown = {k: v for k, v in patch.items() if k not in ("steps", "updatedAt", "lastActive", "wbs")}
        notes.append(f"~ {sid} 「{s.get('title', '')}」 " + (json.dumps(shown, ensure_ascii=False) if shown else "(최근 작업일만)"))

    entries_new, touched = [], {sid for (_, sid) in payloads}
    for i, e in enumerate(log):
        sid = e.get("stream", "")
        if sid not in streams and sid not in created:
            errs.append(f"작업 기록의 업무 id 「{sid}」가 없습니다")
            continue
        if e.get("kind") not in KINDS:
            errs.append(f"작업 기록 종류는 {sorted(KINDS)} 중 하나 (받은 {e.get('kind')})")
        text = (e.get("text") or "").strip()
        if ((streams.get(sid) or {}).get("confidential") or sid in conf_new) and not text.startswith("상태 변경"):
            text = CONF_LOG_TEXT
        if not text:
            errs.append(f"{sid}: 작업 기록 내용이 비었습니다")
        lint(f"작업 기록 {sid}", text, errs)
        entries_new.append({"stream": sid, "kind": e.get("kind"), "text": text,
                            "at": (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(milliseconds=i)).isoformat()})
        if sid not in touched and sid in streams:
            ver = versions.get(f"streams/{sid}")
            if not isinstance(ver, int):
                errs.append(f"{sid}: 작업 기록만 남겨도 최근 작업일을 바꾸므로 versions 에 \"streams/{sid}\" 가 필요합니다")
            payloads[("streams", sid)] = ("update", {"lastActive": date, "updatedAt": now}, ver)
            touched.add(sid)
    by_id = {u.get("id"): u for u in plan.get("update", [])}
    for sid in touched:
        u = by_id.get(sid) or {}
        if u.get("set") and set(u["set"]) <= CLASSIFY_ONLY and not u.get("done_steps") and not u.get("add_steps"):
            continue
        if not any(e["stream"] == sid for e in entries_new):
            notes.append(f"  주의: {sid} 는 바뀌었는데 작업 기록이 없습니다. 한 줄 남기는 것을 권합니다.")
    if entries_new:
        day = days.get(date)
        if day is not None:
            ver = versions.get(f"days/{date}")
            if not isinstance(ver, int):
                errs.append(f"versions 에 \"days/{date}\" 의 version 이 없습니다(get 결과에 찍힌 숫자)")
            payloads[("days", date)] = ("set", {"date": date, "entries": list(day.get("entries", [])) + entries_new}, ver)
        else:
            if f"days/{date}" in versions:
                errs.append(f"days/{date} version 이 있는데 파일이 없습니다. get 을 out_dir 로 다시 받으세요.")
            payloads[("days", date)] = ("set", {"date": date, "entries": entries_new}, None)
        for e in entries_new:
            notes.append(f"  기록 [{e['kind']}] {e['stream']}: {e['text']}")

    if errs:
        die(errs)
    if not payloads:
        print("[]")
        print("바꿀 것이 없습니다.", file=sys.stderr)
        return
    if len(payloads) > BATCH:
        die([f"한 번에 쓸 문서가 {len(payloads)}개입니다(최대 {BATCH}). 계획을 나누세요."])
    print(json.dumps(write_files(payloads, out_dir), ensure_ascii=False))
    print("\n".join(notes), file=sys.stderr)


# ── 소급: 지난 일일보고 → 업무 지도 ─────────────────────

DAY_RE = re.compile(r"^### (\d{4}-\d{2}-\d{2})\s*$")
TOP_RE = re.compile(r"^(\d+)\.\s+(.*\S)\s*$")


def strip_md(s):
    return re.sub(r"\*\*(.+?)\*\*", r"\1", s).strip()


def cmd_reports(out_file, args):
    try:
        cfg = wr_config.load()
    except wr_config.ConfigError as exc:
        die([str(exc)])
    rdir = wr_config.report_dir(cfg)
    detail = "--detail" in args
    lo = args[args.index("--from") + 1] if "--from" in args else "0000-00-00"
    hi = args[args.index("--to") + 1] if "--to" in args else "9999-99-99"
    files = sorted(rdir.glob("[0-9][0-9][0-9][0-9].[0-9][0-9].md"))
    if not files:
        die([f"일일보고 월별 파일이 없습니다: {rdir}"])
    out, n_days, n_items, dates, per = [], 0, 0, [], 0
    for f in files:
        cur, sec, items = None, None, []
        lines = f.read_text(encoding="utf-8").split("\n")

        def flush():
            nonlocal n_days, n_items
            if cur and items and lo <= cur <= hi:
                out.append((cur, items))
                n_days += 1
                n_items += sum(1 for x in items if x.startswith("- "))
                dates.append(cur)

        for line in lines:
            m = DAY_RE.match(line)
            if m:
                flush()
                cur, sec, items = m.group(1), None, []
                continue
            if cur is None:
                continue
            s = line.strip()
            if s == "**[작업기록]**":
                sec = "작업기록"
                continue
            if s == "**[팀공유]**":
                sec = "팀공유"
                continue
            if s == "---" or s.startswith("일일보고 ("):
                continue
            if sec == "작업기록":
                t = TOP_RE.match(line)
                if t and not line.startswith("\t"):
                    items.append(f"- [작업기록] {strip_md(t.group(2))[:140]}")
                    per = 0
                    continue
                sub = re.match(r"^\t(\d+)\.\s+(.*\S)", line)
                if detail and sub and per < 6:
                    items.append(f"    - {strip_md(sub.group(2))[:80]}")
                    per += 1
            elif sec == "팀공유":
                sub = re.match(r"^\t(\d+)\.\s+(.*\S)", line)
                if sub:
                    items.append(f"- [팀공유] {strip_md(sub.group(2))[:140]}")
        flush()
    if not out:
        die([f"{lo} ~ {hi} 사이에 일일보고 항목이 없습니다"])
    head = [f"# 일일보고 개요 ({min(dates)} ~ {max(dates)}, {n_days}일, 업무 항목 {n_items}개)", "",
            "각 날짜의 [작업기록] 업무 제목(아래 들여쓴 줄은 세부)과 [팀공유] 업무 줄. 같은 업무가 여러 날에 걸쳐 나온다.", ""]
    body = []
    for d, items in sorted(out, key=lambda x: x[0]):
        body += [f"## {d}", *items, ""]
    Path(out_file).write_text("\n".join(head + body), encoding="utf-8")
    print(f"{n_days}일 · 업무 항목 {n_items}개 ({min(dates)} ~ {max(dates)}) → {out_file}")


def cmd_backfill(now_dir, plan_path, out_dir):
    plan = json.load(open(plan_path, encoding="utf-8"))
    streams = load_dir(now_dir, "streams")
    days = load_dir(now_dir, "days")
    area_ids = {a["id"] for a in areas_of(load_dir(now_dir, "meta"))}
    versions = plan.get("versions", {})
    now = datetime.datetime.now(datetime.timezone.utc).isoformat()
    errs, notes, payloads = [], [], {}
    logs = plan.get("logs", [])
    creates = plan.get("create", [])
    new_ids = {c.get("id") for c in creates}
    # 업무별 기록 날짜 범위로 start · lastActive 를 채운다
    span = {}
    for e in logs:
        d, sid = e.get("date", ""), e.get("stream", "")
        if not DATE_RE.match(d):
            errs.append(f"기록 날짜 「{d}」: YYYY-MM-DD")
            continue
        if sid not in streams and sid not in new_ids:
            errs.append(f"기록의 업무 id 「{sid}」가 없습니다(create 에도 기존 업무에도)")
            continue
        lo, hi = span.get(sid, (d, d))
        span[sid] = (min(lo, d), max(hi, d))
    for c in creates:
        sid = c.get("id", "")
        if not ID_RE.match(sid):
            errs.append(f"새 업무 id 「{sid}」: 영문 소문자·숫자·하이픈만")
            continue
        if sid in streams:
            if streams[sid].get("title") == c.get("title"):
                notes.append(f"  {sid}: 이미 있는 업무라 건너뜀(다시 돌린 소급)")
                continue
            errs.append(f"새 업무 id 「{sid}」가 다른 이름의 업무로 이미 있습니다. 다른 id 를 쓰세요")
            continue
        lo, hi = span.get(sid, ("", ""))
        if not lo:
            errs.append(f"{sid}: 이 업무의 기록(logs)이 하나도 없습니다")
            continue
        c = dict(c)
        c.setdefault("start", lo)
        c.setdefault("lastActive", hi)
        c.setdefault("status", "done")
        body = new_stream(c, hi, now, area_ids, errs)
        if body.get("prev"):
            missing = [p for p in body["prev"] if p not in streams and p not in new_ids]
            if missing:
                errs.append(f"{sid}: 없는 선행 업무 id {missing}")
        payloads[("streams", sid)] = ("set", body, None)
    conf_ids = {k for k, v in streams.items() if v.get("confidential")} | {c.get("id") for c in creates if c.get("confidential")}
    by_day = {}
    for i, e in enumerate(logs):
        d, sid = e.get("date", ""), e.get("stream", "")
        if not DATE_RE.match(d) or (sid not in streams and sid not in new_ids):
            continue
        if e.get("kind") not in KINDS:
            errs.append(f"{d} {sid}: 기록 종류는 {sorted(KINDS)} 중 하나")
        text = (e.get("text") or "").strip()
        if not text:
            errs.append(f"{d} {sid}: 기록 내용이 비었습니다")
        if sid in conf_ids:
            text = CONF_LOG_TEXT
        lint(f"기록 {d} {sid}", text, errs)
        by_day.setdefault(d, []).append({"stream": sid, "kind": e.get("kind"), "text": text, "_i": i})
    n_new_entries = 0
    for d, es in by_day.items():
        old = list((days.get(d) or {}).get("entries", []))
        have = {(x.get("stream"), x.get("text")) for x in old}
        add = []
        for k, e in enumerate(es):
            if (e["stream"], e["text"]) in have:
                continue  # 다시 돌려도 같은 기록을 두 번 넣지 않는다
            have.add((e["stream"], e["text"]))
            add.append({"stream": e["stream"], "kind": e["kind"], "text": e["text"],
                        "at": f"{d}T09:00:00.{k:03d}+09:00"})
        if not add:
            continue
        n_new_entries += len(add)
        if d in days:
            ver = versions.get(f"days/{d}")
            if not isinstance(ver, int):
                errs.append(f"versions 에 \"days/{d}\" 의 version 이 없습니다(이미 기록이 있는 날)")
            payloads[("days", d)] = ("set", {"date": d, "entries": old + add}, ver)
        else:
            payloads[("days", d)] = ("set", {"date": d, "entries": add}, None)
    if errs:
        die(errs)
    if not payloads:
        if notes:
            print("\n".join(notes), file=sys.stderr)
        print("바꿀 것이 없습니다(이미 모두 들어가 있음).", file=sys.stderr)
        return
    writes = write_files(payloads, out_dir)
    # 업무 문서를 먼저 쓰고 날짜 문서를 뒤에 쓴다
    writes.sort(key=lambda w: (w["collection"] != "streams", w["doc_id"]))
    parts = [writes[i:i + BATCH] for i in range(0, len(writes), BATCH)]
    for n, part in enumerate(parts, 1):
        fp = os.path.join(out_dir, f"writes-{n}.json")
        json.dump(part, open(fp, "w", encoding="utf-8"), ensure_ascii=False)
        print(fp)
    n_streams = sum(1 for k in payloads if k[0] == "streams")
    if notes:
        print("\n".join(notes), file=sys.stderr)
    print(f"새 업무 {n_streams}개 · 새 기록 {n_new_entries}건 · 날짜 {len(by_day)}일 → batch {len(parts)}번", file=sys.stderr)


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["url"]:
        cmd_url(a[1:])
    elif a[:1] == ["areas"] and len(a) >= 3:
        cmd_areas(a[1], a[2:])
    elif a[:1] == ["table"] and len(a) == 2:
        cmd_table(a[1])
    elif a[:1] == ["build"] and len(a) == 4:
        cmd_build(a[1], a[2], a[3])
    elif a[:1] == ["reports"] and len(a) >= 2:
        cmd_reports(a[1], a[2:])
    elif a[:1] == ["backfill"] and len(a) == 4:
        cmd_backfill(a[1], a[2], a[3])
    else:
        print(__doc__)
        sys.exit(2)
