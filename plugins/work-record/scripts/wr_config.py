"""work-record 공통 설정.

설정 파일은 PC마다 하나: ~/.config/work-record/config.json (Windows: C:\\Users\\<이름>\\.config\\work-record\\config.json)
플러그인 폴더는 업데이트 때 통째로 바뀌므로 설정을 플러그인 안에 두지 않는다.

  name             일일보고 제목에 들어가는 이름 (「일일보고 (이름) - ...」)
  vault            업무 기록 볼트 폴더 (일일보고 · 세션 로그가 들어간다)
  report_dir       볼트 안 일일보고 폴더 (월별 파일 YYYY.MM.md)
  session_log_dir  볼트 안 세션 로그 폴더 (그 아래 업무/ · 개인/)
  exclude_paths    이 폴더 아래에서 연 세션은 세션 로그를 남기지 않는다 (대외비 작업 폴더 등)
  push_ok_remote   비공개로 확인한 원격 저장소 주소. 원격 주소가 이것과 같을 때만 올린다
  work_map_url     내 업무 지도 페이지 주소(claude.ai 아티팩트)
"""
import json
import os
import re
import sys
from pathlib import Path

# Windows 기본 입출력 인코딩(cp949)으로는 한글 · 기호가 깨지거나 멈추므로 UTF-8 로 맞춘다(맥은 원래 UTF-8)
for _s in (sys.stdin, sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

CONFIG_PATH = Path.home() / ".config" / "work-record" / "config.json"

DEFAULTS = {
    "name": "",
    "vault": str(Path.home() / "업무기록"),
    "report_dir": "일일보고",
    "session_log_dir": "세션로그",
    "exclude_paths": [],
    "push_ok_remote": "",
    "work_map_url": "",
}


class ConfigError(Exception):
    """설정 파일이 있는데 읽을 수 없음. 기본값으로 돌아가면 제외 폴더가 풀리므로 멈춘다."""


def exists():
    return CONFIG_PATH.exists()


def load():
    cfg = dict(DEFAULTS)
    if CONFIG_PATH.exists():
        try:
            data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        except Exception as exc:
            raise ConfigError("설정 파일을 읽을 수 없습니다: {} ({})".format(CONFIG_PATH, exc))
        if not isinstance(data, dict):
            raise ConfigError("설정 파일 형식이 다릅니다: " + str(CONFIG_PATH))
        cfg.update(data)
    return cfg


def save(cfg):
    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    CONFIG_PATH.write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def vault(cfg):
    return Path(cfg["vault"]).expanduser()


def report_dir(cfg):
    return vault(cfg) / cfg["report_dir"]


def session_log_dir(cfg):
    return vault(cfg) / cfg["session_log_dir"]


def _norm(path):
    """비교용 경로: Windows는 \\ 를 / 로 바꾼다. 맥 · 윈도우 기본 디스크는 대소문자를 가리지 않으므로 대소문자 무시."""
    s = str(path)
    if os.name == "nt":
        s = s.replace("\\", "/")
    return s.rstrip("/").casefold()


def excluded(cwd, cfg):
    """cwd 가 exclude_paths 중 하나와 같거나 그 아래면 True."""
    if not cwd:
        return False
    forms = {_norm(cwd)}
    try:
        forms.add(_norm(Path(cwd).resolve()))  # 바로가기(심볼릭 링크) 경로로 연 경우
    except Exception:
        pass
    for p in cfg.get("exclude_paths") or []:
        base = _norm(Path(p).expanduser())
        if base and any(c == base or c.startswith(base + "/") for c in forms):
            return True
    return False


# ── 대화에서 떼어 낼 꼬리표 ─────────────────────────────
# 시스템 안내, VS Code가 붙이는 열린 파일 · 선택 영역(파일 절대경로 포함), 명령 출력 등.
# 사람이 쓴 말이 아니므로 세션 로그 · 재료에서 뺀다.
SYSTEM_TAGS = re.compile(r"<(system-reminder|command-[a-z-]+|local-command-[a-z-]+|ide_[a-z_]+)>.*?</\1>", re.S)


def clean(text):
    return SYSTEM_TAGS.sub("", text).strip()


# ── 비밀값처럼 생긴 문자열 가리기 ────────────────────────
# 볼트로 내보내기(깃허브 백업) 전에 쓴다. 완벽하지 않으므로 SKILL 의 저장 전 확인과 함께 쓴다.
# 통째로 가리는 것
SECRET_PATTERNS = [
    r"sk-ant-[A-Za-z0-9_\-]{20,}",
    r"\bsk-(?:proj-)?[A-Za-z0-9_\-]{32,}",
    r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{30,}",
    r"github_pat_[A-Za-z0-9_]{40,}",
    r"\bxox[abprs]-[A-Za-z0-9-]{10,}",
    r"\bxapp-[A-Za-z0-9-]{10,}",
    r"\bntn_[A-Za-z0-9]{20,}",
    r"\bsecret_[A-Za-z0-9]{30,}",
    r"\bfigd_[A-Za-z0-9_\-]{20,}",
    r"\beyJ[A-Za-z0-9_\-]{10,}\.eyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}",
    r"\bAKIA[0-9A-Z]{16}\b",
    r"\bAIza[0-9A-Za-z_\-]{35}\b",
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z ]*PRIVATE KEY-----",
]
_SECRET_RE = re.compile("|".join("(?:{})".format(p) for p in SECRET_PATTERNS))
# 앞부분(이름)은 남기고 값만 가리는 것
_KEYED_RE = re.compile(
    r"(?i)(\bBearer\s+"
    r"|\b(?:password|passwd|secret|api[_-]?key|access[_-]?token|auth[_-]?token|client[_-]?secret|token)[\"']?\s*[:=]\s*[\"']?"
    r"|(?:비밀번호|비번|암호|패스워드|토큰|인증\s?키|API\s?키|시크릿)\s*[:=]\s*[\"']?)"
    r"([^\s\"'&,]{6,})"
)


def mask_secrets(text):
    """(가린 글, 가린 개수)"""
    text, n1 = _SECRET_RE.subn("[가림]", text)
    text, n2 = _KEYED_RE.subn(lambda m: m.group(1) + "[가림]", text)
    return text, n1 + n2
