# 업무 기록 세트 (work-record-kit)

Claude Code에서 일한 내용이 세션 로그, 일일보고, 업무 지도로 이어지게 하는 개인용 플러그인입니다.
그림이 있는 자세한 안내는 [업무 기록 가이드](https://claude.ai/artifact/WiQK5BZ3gXu6EkBdFeQLtz)를 보세요.

## 처음 한 번

1. **기본 도구**
   - Windows: PowerShell에서 `winget install --id Git.Git -e` · `winget install --id Python.Python.3.12 -e`
   - macOS: 터미널에서 `xcode-select --install`
2. **Claude Code에 등록하고 설치**
   ```
   /plugin marketplace add mari-ez/work-record
   /plugin install work-record@work-record-kit
   /reload-plugins
   ```
   `/plugin` → Marketplaces 탭 → `work-record-kit` 에서 자동 업데이트(auto-update)를 켜 두면 고친 내용을 알아서 받습니다.
3. **일일보고 설정**: 세션에서 「일일보고 설정」이라고 말하면 이름 · 기록 폴더 · 기록하지 않을 폴더를 묻습니다. 이 설정을 마친 뒤부터 세션 로그가 저장됩니다.
4. **업무 지도**: 「업무 지도 시험해줘」로 게시 · 저장이 되는지 보고, 「업무 지도 만들어줘」라고 하면 하는 일을 묻고 거기에 맞춰 업무 칸(영역)을 정해 내 claude.ai 계정에 지도를 만듭니다. 하는 일이 바뀌면 「업무 지도 영역 바꿔줘」.

## 매일

| 말하기 | 하는 일 |
|---|---|
| 「업무 추가해줘」 | 받은 업무를 지도에 「분류 전」으로 등록 |
| 「마무리할게요」 | 업무 지도 갱신 → 작업기록 → 세션 로그 저장 |
| 「오늘 작업 기록해줘」 | 오늘 세션 대화로 작업기록 쓰기 |
| 「일일보고 작성」 | 작업기록을 줄여 공유용 요약 쓰기 |
| 「업무 지도 화면 업데이트」 | 새 화면이 나왔을 때 데이터는 두고 화면만 바꾸기 |

## 알아 둘 것

- 필요한 것: claude.ai Pro 또는 Max 계정으로 로그인한 Claude Code(VS Code 확장 · 터미널 · 데스크톱 앱).
- 기록은 각자 PC의 기록 폴더와 각자 claude.ai 계정의 비공개 업무 지도에만 남습니다. 이 저장소에는 아무 기록도 올라오지 않습니다.
- 일일보고 · 세션 로그에는 비밀번호 · 인증 키 · 개인정보를 쓰지 마세요.
- 선택: 기록 폴더(볼트)를 내 깃허브 비공개 저장소에 백업하려면 깃허브 명령(gh)을 깔고 로그인하세요. 설치는 macOS `brew install gh` 또는 https://cli.github.com, Windows `winget install --id GitHub.cli -e`.
  ```
  gh auth login --hostname github.com --git-protocol https --web
  gh auth setup-git
  ```
