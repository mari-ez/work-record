#!/usr/bin/env python3
"""세션 로그 저장 (세션 마무리 때).

Stop 훅이 쌓아 둔 ~/.claude/pending-logs/<프로젝트>/..._<세션ID 앞 8자리>.md 를
볼트 <볼트>/<session_log_dir>/<업무|개인>/ 로 복사하고, 그 파일만 커밋한다(비공개로 확인한 원격이면 올린다).
복사하면서 키 · 토큰처럼 생긴 문자열은 [가림]으로 바꾼다.
pending-logs 원본은 지우지 않는다(이 세션이 이어지면 훅이 계속 고쳐 쓴다).

명령
  find [--session ID]            이 세션의 로그 파일 경로 (ID 를 빼면 CLAUDE_CODE_SESSION_ID)
  save 업무|개인 [--session ID]   볼트로 저장
"""
import argparse
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import wr_config  # noqa: E402
from worklog import commit_and_push, need_config  # noqa: E402  (need_config 는 설정이 깨지면 멈춘다)

PENDING_ROOT = Path.home() / ".claude" / "pending-logs"


def session_id(arg):
    sid = arg or os.environ.get("CLAUDE_CODE_SESSION_ID", "")
    if not sid:
        sys.stderr.write("세션 ID를 모릅니다. --session 으로 넣으세요.\n")
        sys.exit(2)
    return sid


def find_log(sid):
    hits = sorted(PENDING_ROOT.glob("*/*_{}.md".format(sid[:8])), key=lambda p: p.stat().st_mtime, reverse=True)
    return hits[0] if hits else None


def cmd_find(a):
    log = find_log(session_id(a.session))
    if not log:
        print("이 세션 로그가 아직 없음 (훅이 설치돼 있는지 확인)")
        return 1
    print(log)
    return 0


def cmd_save(a):
    cfg = need_config()
    log = find_log(session_id(a.session))
    if not log:
        sys.stderr.write("이 세션 로그를 pending-logs 에서 찾지 못했습니다. work-record 플러그인 훅이 켜져 있는지 확인하세요.\n")
        return 1
    dest_dir = wr_config.session_log_dir(cfg) / a.kind
    dest_dir.mkdir(parents=True, exist_ok=True)
    safe_name, name_masked = wr_config.mask_secrets(log.name)
    safe_name = safe_name.replace("[가림]", "_가림_")
    dest = dest_dir / safe_name
    text, masked = wr_config.mask_secrets(log.read_text(encoding="utf-8"))
    masked += name_masked
    dest.write_text(text, encoding="utf-8")
    print("저장(복사): " + str(dest))
    if masked:
        print("키 · 토큰처럼 생긴 문자열 {}곳을 [가림]으로 바꿈".format(masked))
    print(commit_and_push(cfg, dest, "log: 세션 로그 저장 - " + safe_name))
    return 0


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("find")
    s.add_argument("--session")
    s = sub.add_parser("save")
    s.add_argument("kind", choices=["업무", "개인"])
    s.add_argument("--session")
    a = p.parse_args()
    return {"find": cmd_find, "save": cmd_save}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
