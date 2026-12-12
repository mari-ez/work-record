---
name: work-map
description: >
  개인 업무 관리 페이지 「업무 지도」(내 claude.ai 계정의 아티팩트)를 시험하고, 깔고, 지난 일일보고로 채우고,
  세션에서 한 일을 반영한다. 업무 지도는 업무(진행 중 · 대기 · 보류 등), 선행 · 후속 관계, 일정, 날짜별 작업 기록을
  한 화면에서 본다. 세션 마무리(wrap-up) 첫 단계에서 묻지 않고 갱신하고, 사용자가 구두 · 메신저로 받은 업무를
  말하면 분류 전으로 등록한다. Trigger on: "업무 지도 시험해줘", "업무 지도 만들어줘", "업무 지도 깔아줘",
  "지난 일일보고로 업무 지도 채워줘", "업무 지도 소급해줘", "업무 지도 갱신", "업무 지도에 올려줘",
  "업무 추가해줘", "받은 업무 넣어줘", "이거 폐기로", "업무 지도 화면 업데이트", "업무 지도 영역 바꿔줘".
---

# 업무 지도

## 쓰려면 필요한 것

- work-record 설정(daily-report 스킬 「처음 한 번」). 지도 주소도 같은 설정 파일에 저장된다
- claude.ai 구독 계정으로 로그인한 Claude Code, 그리고 아티팩트 게시와 페이지 저장 기능(DB)이 되는 계정. 깔기 전에 「시험」으로 확인한다
- 업무 지도는 각자 자기 계정에 하나씩 만든다(개인 계정끼리는 한 지도를 같이 쓸 수 없다). 다른 사람에게 보여 줄 페이지가 아니다
- 업무 지도 화면은 Pretendard 글꼴 기준이다. 컴퓨터에 설치돼 있으면 그 글꼴로, 없으면 시스템 기본 고딕으로 보인다(설치는 선택, 무료 글꼴). 페이지는 외부에서 글꼴이나 파일을 받지 않는다

## 도우미와 작업 폴더

- `WM` = `python3 <플러그인 폴더>/scripts/wm.py` (`<플러그인 폴더>` = 이 스킬 폴더의 두 단계 위). `python3` 가 안 되는 PC(주로 Windows)는 `python` 또는 `py -3`
- `<작업>` = 세션 스크래치패드 안의 `wm` 폴더(스크래치패드가 없으면 `python3 <플러그인 폴더>/scripts/worklog.py tmpdir` 가 출력한 폴더). 매번 `<작업>/now` · `<작업>/out` 을 비우고 시작한다. 지금 연 작업 폴더(프로젝트) 안에는 쓰지 않는다
- 데이터는 `ArtifactData` 도구로 읽고 쓴다. 도구 목록에 없으면 ToolSearch `select:ArtifactData` 로 불러온다
- 페이지를 올릴 때(`Artifact` 게시) 저장 기능 선언을 넣어야 하므로, 도구 설명대로 artifact-capabilities 스킬을 먼저 불러온다. 선언은 늘 이것: `{"db":{"rules":[{"path":"","read":"admin","write":"owner"}]}}` (쓰기는 본인만, 읽기는 본인과 본인이 편집 권한을 준 사람. 편집 권한을 아무에게도 주지 않으면 본인만 본다)
- 내 지도 주소: `WM url` (없으면 「없음」)

## 시험 (「업무 지도 시험해줘」)

게시와 저장이 둘 다 되는지 본다. 업무 지도를 깔기 전에 한 번 한다.

1. `assets/check.html` 을 `<작업>/업무지도-시험.html` 로 복사해 게시한다(icon `check`, 위 저장 기능 선언).
   - 링크(claude.ai/.../artifact/...)가 나오면 게시 통과. 링크 없이 내 컴퓨터에 HTML 파일만 생기거나 올릴 수 없다고 하면 아래 「안 될 때」로.
2. `ArtifactData` set: 방금 주소 · collection `check` · doc_id `ping` · data `{"at": "<지금 시각 ISO>"}`. 이어서 get 으로 같은 값이 읽히는지 본다.
   - 읽히면 저장 통과. 쓰기가 거절되면 아래 「안 될 때」의 「게시는 되는데 저장이 안 될 때」로.
3. 결과를 두 줄로 알리고(게시 · 저장), 시험 페이지를 지울지 묻는다. 지우기로 하면 `Artifact` delete.

### 안 될 때

링크 없이 내 컴퓨터에 HTML 파일만 생기거나 「올릴 수 없다」고 할 때 위에서부터 확인한다.

| 확인할 것 | 방법 | 고치기 |
|---|---|---|
| 요금제 | claude.ai 설정의 요금제 | Pro · Max 이상. 무료 요금제는 Claude Code 자체를 쓸 수 없다 |
| 로그인 방식 | `/status` | claude.ai 구독 계정이어야 한다. 아니면 `/logout` → `/login` → 「Claude account with subscription」. API 키 환경변수(ANTHROPIC_API_KEY)가 잡혀 있으면 그게 먼저 쓰인다. 다른 용도로 쓰는 키일 수 있으니 직접 지우지 말고 사용자에게 알려 정하게 한다 |
| 버전 | `claude --version` 또는 VS Code 확장 버전 | 2.1.281 이상. 확장을 업데이트하고 「Developer: Reload Window」 |
| 꺼 둔 설정 | `/config` 의 Artifacts 항목 | 켠다 |
| 회사 네트워크 | VPN · 보안 프로그램 | api.anthropic.com 과 *.claudeusercontent.com 이 막혀 있으면 게시가 안 된다 |
| VS Code에서만 안 됨 | 터미널에서 `claude` 를 열어 같은 말로 시험 | 공식 문서에 적힌 게시 지원 환경은 터미널과 데스크톱 앱이다 |

- 「Artifacts need a claude.ai login」 오류: 위 표의 로그인 방식과 같다.
- 게시는 되는데 저장이 안 될 때: 그 계정에 저장 기능이 켜져 있지 않은 것일 수 있다. 업무 지도는 쓸 수 없지만 일일보고 · 세션 로그 · 마무리는 그대로 쓴다. 저장소 관리자에게 알린다.
- 다 해도 안 될 때: 증상, 버전, `/status` 의 로그인 방식 줄(계정 메일은 가림)을 저장소 관리자에게 보낸다.

## 깔기 (「업무 지도 만들어줘」)

1. `WM url` 이 주소를 보이면 이미 깔려 있다. 새로 만들지 말고 「화면 업데이트」를 할지 묻는다.
2. 영역(업무를 나누는 칸)을 사용자 업무에 맞춰 정한다. 기본값을 바로 쓰지 말고 먼저 하는 일(직무, 주로 맡는 업무, 자주 하는 회의 · 관리 일)을 묻는다. 답에 맞춰 영역 3~6개와 묶음(보통 「실무」 · 「관리」 둘, 하는 일에 맞으면 다른 이름도 된다)을 제안하고 확인받는다. 사용자가 기본을 원하면 실무(주 업무 · 협업·지원) · 관리(회의·조직 · 업무 환경) 네 개를 쓴다.
3. `assets/work-map.html` 을 `<작업>/업무-지도.html` 로 복사해 게시한다(icon `map`, 위 저장 기능 선언). 게시 결과의 주소를 `WM url --set <주소>` 로 저장한다.
4. 정한 영역이 기본과 다르면 `WM areas <작업>/areas.json <아이디>:<묶음>:<이름> ...` (예: `design:실무:디자인 시안`) → `ArtifactData` set · collection `meta` · doc_id `areas` · file_path `<작업>/areas.json`.
5. 확인: `ArtifactData` list 로 `meta` · `streams` · `days` 를 한 번씩 읽어 오류가 없는지 본다(새 지도는 비어 있는 게 정상).
6. 링크를 알리고, 볼트에 지난 일일보고가 있으면 「소급」을 할지 묻는다. claude.ai 사이드바에 고정해 두면 찾기 쉽다고 알린다(고정은 사용자가 원할 때만 `Artifact` pin).

## 소급 (「지난 일일보고로 업무 지도 채워줘」)

지난 일일보고에서 업무를 찾아 업무와 날짜별 작업 기록을 넣는다. 지도가 쓸모 있으려면 이 단계가 중요하다.

1. 지금 상태 읽기: `ArtifactData` list · collection `streams` · `query.limit` 1000 · out_dir `<작업>/now`. `meta`, `days` 도 같은 방식으로 받는다. 결과에 찍힌 version 을 메모한다(이미 기록이 있는 날짜만 필요).
2. `WM reports <작업>/reports.md [--from YYYY-MM-DD] [--to YYYY-MM-DD]` 로 일일보고 개요를 만들고 나눠 읽는다. 세부가 더 필요한 날짜는 `python3 <플러그인 폴더>/scripts/worklog.py show --date <날짜>` 로 본다.
3. 업무로 묶는다.
   - 여러 날에 걸쳐 나오는 같은 일은 업무 하나로. 이름은 결과물 중심으로 짧게.
   - 같은 일이라도 달이 바뀌며 방향이 크게 바뀐 단계는 업무를 나누고 선행 업무(`prev`)로 잇는다.
   - 영역은 `WM table <작업>/now` 첫 줄의 영역 아이디 중 하나. 유형(`worktype`)은 영역과 따로 고른다(아래 「유형 고르기」). 애매하면 빈 값(일반)으로 둔다.
   - 상태: 최근 2주 안에 나온 업무는 진행 중(`doing`), 그보다 오래된 업무는 완료(`done`)로 두되 애매하면 묻는다. 회의만 있던 날은 회의 업무 하나에 모아도 된다.
   - 대외비 업무는 일반 이름(예: 「대외비 - 고객 시연 준비」)과 `"confidential": true` 만. 세부는 적지 않는다.
4. 넣기 전에 업무 목록(이름 · 기간 · 상태 · 영역, 업무 수)을 사용자에게 보여 주고 고칠 것을 받는다.
5. 소급 계획 `<작업>/backfill.json`:

```json
{
  "versions": {"days/2026-11-03": 2},
  "create": [
    {"id": "store-catalog", "title": "스토어 카탈로그 시안", "area": "main", "status": "done",
     "goal": "", "requester": "", "source": "자체", "prev": []}
  ],
  "logs": [
    {"date": "2026-11-03", "stream": "store-catalog", "kind": "진행", "text": "카탈로그 시안 2종 정리"}
  ]
}
```

   - `start` · `lastActive` 는 빼면 그 업무 기록의 첫날 · 마지막 날로 채운다. `status` 를 빼면 완료.
   - 기록 종류: 진행 · 결정 · 완료 · 접수 · 보류 · 재개 · 폐기. 한 줄은 결과 중심으로 짧게.
6. `WM backfill <작업>/now <작업>/backfill.json <작업>/out` → 출력된 `writes-1.json` ... 을 차례로 `ArtifactData` batch(writes = 파일 내용 그대로). 다시 돌려도 같은 기록은 두 번 들어가지 않는다.
7. 넣은 업무 수 · 기록 수를 알리고 지도를 열어 보라고 한다.

## 갱신 (세션 마무리 첫 단계, 받은 업무 등록)

| 상황 | 할 일 |
|---|---|
| 세션 마무리(wrap-up) | **묻지 않고** 아래 절차로 반영하고 바뀐 것을 3~6줄로 알린다. 지도 주소가 없으면 건너뛰고 한 줄로 알린다 |
| 받은 업무를 말함(「팀장님이 ~ 해 달래요」) | 분류 전(`inbox`)으로 등록하고 `접수` 기록. 지금 하던 일을 멈추고 이것부터 한다고 하면 하던 업무를 보류로, `pausedReason` 에 「「업무명」 우선 진행」 |
| 업무를 그만두자고 함 | 폐기(`dropped`) + `droppedReason` |
| 업무 진척이 없는 세션 | 「업무 지도: 바꿀 업무 없음」 한 줄 |

**반영하는 것은 이 세션 대화에서 확인되는 사실뿐이다. 추정으로 상태를 바꾸지 않는다.**

| 세션에서 일어난 일 | 반영 |
|---|---|
| 작업을 했다 | 그 업무에 작업 기록 한 줄(`진행`), 필요하면 `nextAction` |
| 단계 하나를 끝냈다 | `done_steps` (단계 이름은 table 결과 그대로) |
| 결과물이 확정됐고 사용자가 끝났다고 했다 | `status: done` |
| 남의 답 · 결정을 기다리게 됐다 | `status: waiting` + `waitingOn` + `waitingWhat` |
| 사용자가 멈추자고 했다 | `status: paused` + `pausedReason` |
| 정한 것이 있다 | 작업 기록 `결정` |
| 지도에 없는 업무다 | 기존 업무의 단계(`add_steps`)로 넣을 수 있는지 먼저 보고, 아니면 `create` |
| 마감일이 정해졌다 | `due` |

절차:

1. 읽기(out_dir 로 받아 대화에 본문이 쏟아지지 않게): `ArtifactData` list `streams`(query.limit 1000) · list `meta` · get `days` 오늘(YYYY-MM-DD, 없으면 「없음」이 정상) → `<작업>/now`. 바꿀 문서의 version 을 메모한다.
2. `WM table <작업>/now` 로 업무 id 와 영역을 본다.
3. 갱신 계획 `<작업>/plan.json`:

```json
{
  "date": "2026-11-26",
  "versions": {"streams/store-catalog": 4, "days/2026-11-26": 1},
  "update": [
    {"id": "store-catalog", "set": {"nextAction": "팀장님 의견 반영", "status": "waiting", "waitingOn": "팀장님", "waitingWhat": "시안 선택"},
     "done_steps": ["시안 2종"], "add_steps": [{"t": "의견 반영", "done": false}]}
  ],
  "create": [
    {"id": "report-numbers", "title": "보고서 숫자 다시 확인", "area": "main", "worktype": "reply", "status": "inbox",
     "requester": "팀장님", "source": "메신저", "due": ""}
  ],
  "log": [
    {"stream": "store-catalog", "kind": "진행", "text": "시안 2종 정리해 전달"},
    {"stream": "report-numbers", "kind": "접수", "text": "메신저로 접수"}
  ]
}
```

   - `versions`: 바꾸는 업무마다 `"streams/<id>"`, 오늘 기록 문서가 이미 있으면 `"days/<날짜>"`. 기록만 남기는 업무도 필요하다(최근 작업일이 바뀐다).
   - `set` 에 넣을 수 있는 것: title, area, worktype, goal, status, progress, nextAction, waitingOn, waitingWhat, prev, start, due, requester, source, docs, note, focus, pausedReason, droppedReason, wbs
   - area · worktype 만 바꾸는 갱신(분류 정리)은 최근 작업일을 바꾸지 않고 작업 기록도 요구하지 않는다(「오늘」 화면에 뜨지 않게).
   - 상태를 바꾸면 「상태 변경: A → B」 기록이 자동으로 붙고, 완료 · 폐기면 오늘 할 일 표시가 꺼진다. `focus`(오늘 할 일)는 사용자가 고른 것만 켠다.
4. `WM build <작업>/now <작업>/plan.json <작업>/out > <작업>/writes.json`. 종료 코드 1이면 stderr 대로 계획을 고친다(아무것도 쓰지 않은 상태).
5. `ArtifactData` batch · url 내 지도 · writes = `<작업>/writes.json` 내용 그대로. 「version 이 다르다」로 거절되면 그 사이 페이지에서 고친 것이니 1부터 다시 한다(덮어쓰지 않는다).
6. 바뀐 업무 · 새 업무 · 상태 변경을 3~6줄로 알리고, 판단으로 정한 것(상태 변경 · 새 업무 · 폐기)은 「아니면 말씀해 주세요」로 짚는다.

- 대외비 업무(`confidential: true`)는 도우미가 다음 할 일 · 기록 문구를 「세부는 지도에 쓰지 않음」으로 바꾸고 대기 내용은 비운다(새로 만들 때 · 갱신 · 소급 모두). 대외비 내용은 지도에 쓰지 않는다.
- 키 · 토큰 · 이메일 · 개인 절대경로는 넣지 않는다(도우미가 막는다). 문서는 저장소 상대경로나 https 주소로.

## 화면 업데이트 (「업무 지도 화면 업데이트」)

플러그인이 업데이트되면 새 화면 틀이 들어온다. 데이터는 그대로 두고 화면만 바꾼다.

1. `Artifact` read 로 내 지도(`WM url`)를 먼저 읽는다(이 세션에서 읽지 않은 아티팩트에는 다시 올릴 수 없다).
2. `assets/work-map.html` 을 `<작업>/업무-지도.html` 로 복사해 `url` 을 내 지도 주소로 게시한다. 저장 기능 선언(capabilities)과 icon 은 넣지 않는다(기존 선언이 그대로 이어진다).
3. 한 줄로 알린다. 같은 주소에 다시 올리면 업무 · 기록 데이터는 그대로 남는다.

## 영역 바꾸기 (「업무 지도 영역 바꿔줘」)

`WM table <작업>/now` 첫 줄로 지금 영역을 보여 주고, 바꿀 목록을 받아 「깔기」 4단계처럼 `meta/areas` 를 쓴다. 영역 아이디를 지우면 그 영역 업무는 「미분류」로 보이니, 지우기 전에 그 업무들을 다른 영역으로 옮긴다(갱신 계획의 `set.area`). 하는 일이 바뀌었다고 하면 「깔기」 2단계처럼 하는 일을 다시 묻고 영역을 새로 제안한다.

## 유형 고르기

- 유형(`worktype`)은 일을 어떤 방식으로 하는지다. 영역(무엇에 관한 일)과 따로 고른다. 값: 빈 값 일반 · `ops` 상시 운영 · `research` 조사 · `db` DB 개발요청 · `dev` 화면·기능 개발요청 · `reply` 외부 요청 대응 · `vendor` 외주 관리 · `event` 행사·발표 준비
- 끝나는 때와 기다리는 상대로 고른다: 개발이 반영하면 끝나는 일 `dev`(DB면 `db`), 상대에게 회신하면 끝나는 일 `reply`, 업체 산출물을 받으면 끝나는 일 `vendor`, 행사 날 끝나는 일 `event`, 끝없이 계속 돌보는 일 `ops`, 알아보고 정리하는 일 `research`. 내가 만들어서 끝내는 문서 · 시안이나 유형이 분명하지 않은 업무는 빈 값(일반)으로 둔다.
- 새 업무를 만들 때(갱신 · 소급)도 영역과 유형을 따로 정한다. 사용자가 유형을 정리해 달라고 하면 `WM table` 의 유형 열을 보여 주고 갱신 계획의 `set.worktype` 으로 바꾼다.
- 페이지에서는 업무 추가 창과 상세 창에서 고르고, 「오늘」 화면의 정렬(유형별) · 유형 필터, 「업무 관계도」 · 「일정」의 「유형별」 묶기로 본다.

## 반복 일정

- 사용자가 페이지 「오늘」 화면 날짜 옆 「반복 일정」 버튼에서 직접 추가 · 수정 · 지운다. 그날 걸린 반복 일정이 날짜 옆에 보인다. 세션에서 반복 일정을 넣어 달라고 하면 이 버튼을 안내한다(도우미는 반복 일정을 쓰지 않는다).
- 요일마다: 요일을 고른다. 일곱 요일이면 「매일」, 월~금이면 「평일」로 보인다.
- 매달 같은 날짜: 날짜를 여러 개 고를 수 있다. 그 달에 없는 날짜는 말일로 보고, 「말일」을 고르면 매달 마지막 날이다. 휴무일(주말 · 공휴일)에 걸리면 다음 영업일로 옮김(기본) · 앞 영업일로 옮김 · 그날 그대로 중에 고른다. 공휴일은 페이지에 든 2026 · 2027년 목록 기준이다.
- 연결 업무를 고르면 「오늘」 화면에서 그 반복 일정을 눌러 업무 상세 창을 연다.

## 데이터 구조

- `streams/<id>`: title, area(영역 아이디), worktype(유형, 빈 값 = 일반. 「유형 고르기」), goal, status(inbox 분류 전 · doing 진행 중 · next 시작 전 · waiting 대기 · paused 보류 · backlog 백로그 · done 완료 · dropped 폐기), progress, steps[{t, done, date}], nextAction, waitingOn, waitingWhat, prev[선행 업무 id], start, due, lastActive, requester, source(구두 · 메신저 · 회의 · 메일 · 자체), docs[{label, ref}], confidential, note, focus, pausedReason, droppedReason, wbs(선택: 외부 일정표. `us` 에 우리 쪽 이름을 넣으면 담당 칸에 그 이름이 든 행을 「참여」로 표시), createdAt, updatedAt
- `days/<YYYY-MM-DD>`: {date, entries:[{stream, kind, text, at}]} - 하루 한 문서
- `meta/areas`: {items:[{id, g(묶음), n(이름)}]} - 없으면 기본 영역
- `meta/routines`: {items:[{title, time, days[0-6]} 또는 {title, time, monthDays[1-31], shift, stream?}]} - 「오늘」 화면의 반복 일정(선택). 요일마다는 `days`(0 = 일요일), 매달 같은 날짜는 `monthDays`(31 = 말일)와 `shift`(휴무일이면 `next` 다음 영업일 · `prev` 앞 영업일 · `none` 그대로), `stream` = 연결 업무 id. 페이지가 items 배열을 통째로 쓴다

## 하지 않는 것

- 다른 사람의 업무 지도를 읽거나 쓰지 않는다.
- 페이지 코드(HTML)를 이 자리에서 고치지 않는다. 화면은 플러그인의 틀로만 바꾼다(틀은 저장소 관리자가 만든다).
