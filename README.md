# Chibi Hive Desk — AI 치비 오피스 데스크

**Antigravity · Claude Code · Codex(GPT)** 작업을 윈도우 우하단 **미니 치비 오피스**와 시스템 트레이로 실시간 시각화하는 경량 데스크톱 위젯입니다.

작업이 돌면 치비들이 오피스 책상에서 코딩하고, 서류를 들고 좌우로 뛰어다니며 배달하고, 러버덕 디버깅·소화기 출동·종이비행기 PR 투척 같은 **캐릭터당 123종 미니 에피소드**를 끊임없이 이어갑니다. 작업이 끝나면 머리 위에 **`!`**가 뜨고, **클릭 한 번으로 원래 작업 창으로 바로 복귀**할 수 있습니다.

![15초 실제 동작 미리보기](docs/media/demo-15s.webp)

> 🎬 **15초 실제 움직이는 데모**: [`demo-15s.webp` (7.5MB · 20fps 무빙 WebP)](docs/media/demo-15s.webp) · [`demo-15s.mp4` (1.5MB · H.264 MP4)](docs/media/demo-15s.mp4) · [`demo-preview.gif` (경량 GIF)](docs/media/demo-preview.gif)

---

## 주요 특징

- **보유 하네스 자동 감지 & 캐릭터 매핑**
  - PC에 실제로 설치된 하네스만 자동 감지해 입주합니다(우클릭 메뉴에서 수동 ON/OFF 가능).
  - **Antigravity** = `젬짱` · **Claude Code** = `클로드짱` · **GPT / Codex 직접 세션** = `지피짱`
  - 백그라운드 위임 **Codex 워커**는 **`워커`** 표기로 오피스에서 돌아다니며 일하고, 완료 시 **`!` 알림은 띄우지 않아** 메인 세션 알림을 방해하지 않습니다.
- **캐릭터당 123종 참신한 오피스 에피소드 (초경량)**
  - 21종 투명 루프 무빙 WebP(좌우반전 지원) 위에 40종 벡터 소품·이펙트(러버덕, 핫픽스 소화기, 서류 와르르 줍기, 종이비행기 PR & `LGTM` 스탬프, 버그 잠자리채 추격, USB 3번 뒤집기, 에스프레소 오버클럭, 2인 협업 20종 등)를 비반복 셔플로 이어갑니다.
- **다중 작업 배치 & `!` 원클릭 세션 전환**
  - 세션이 여러 개일 때 오피스에 **최대 `3 / 4 / 6 / 8 / 10명`**까지 개별 치비를 배치하거나 **`하네스당 1명 압축 모드`**로 전환할 수 있습니다(초과분은 우상단 `+N` 배지).
- **화면 방해 없는 커스터마이징**
  - **배경 투명도 5단계**(기본 `55%` 반투명 ~ `0%` 배경 없음) · **표시 크기 5단계**(`1단계 1/3 초소형` ~ `4단계 기본` ~ `5단계 크게`) · **투명 데스크 모드** · **클릭 통과(`Ctrl+Alt+Shift+C`)** 지원.
- **약관 친화적·0토큰 자동 감시**
  - 각 하네스의 내장 파일이나 기존 설정(`config.toml` `notify` 등)을 변조하지 않고 공식 훅·Sidecar·로컬 read-only 로그만 사용합니다.

---

## `!` 완료 알림 확인 및 세션 전환 안내

![완료 알림 확인과 세션 전환 안내](docs/media/notify-and-session-switch.png)

1. **알림 확인 (`!`)**: 작업이 끝나면 **골드 `!`**, 권한 승인이나 응답이 필요하면 **빨강 `!`**이 치비 머리 위에 표시됩니다.
2. **세션 목록 열기**: 미확인 `!`이 1건이면 치비 좌클릭 한 번으로 바로 원래 창으로 이동합니다. 세션이 여러 개면 치비 위로 세션 목록이 열립니다(바깥 아무 곳이나 클릭하거나 `Esc`를 누르면 바로 닫힘).
3. **원래 창으로 즉시 전환**: 목록에서 작업을 클릭하면 해당 에디터·터미널 창으로 포커스가 이동하고 해당 세션의 `!`가 자동 해제됩니다. Claude 세션은 실제 세션 제목이 자동 표시되며, 각 행 우측 **`>_`** 버튼을 누르면 `claude --resume`으로 해당 세션을 터미널에서 바로 이어갈 수 있습니다.

---

## 화면 미리보기

### 반투명 미니 오피스 (기본 4단계 · 55% 반투명)
![미니 오피스 화면](docs/media/office-overview.png)

### 투명 데스크 모드 & 5단계 크기·배경 투명도
![투명 데스크와 5단계 크기 비교](docs/media/modes-and-sizes.png)

---

## 빠른 시작 (Windows 10 / 11 전용)

> **지원 OS 안내**: 현재 **Windows 10 / 11** 기준으로 제작·검증되었습니다.  
> macOS·Linux에서는 창 전환(Win32 API), 전역 단축키(`RegisterHotKey`), `.vbs`/`.ps1` 런처 및 Windows 경로 기반 훅 템플릿이 지원되지 않습니다.

### 🤖 AI 에이전트에게 바로 설치 맡기기 (복사해서 붙여넣기)

Antigravity · Claude Code · Codex 중 아무 에이전트에게 아래 문장을 그대로 붙여넣으면 클론·패키지 설치·훅 연동·자동 실행 등록까지 한 번에 처리할 수 있습니다.

```text
https://github.com/totokim222111/chibi-hive-desk 를 내 PC에 설치해 줘.
1) 적당한 작업 폴더에 git clone 하고 Python 3.11+ 환경에 requirements.txt 를 설치해 줘.
2) `python hooks/install_hooks.py --install` 로 내 PC에 설치된 하네스(Antigravity / Claude Code / Codex)와 연동해 줘(기존 훅·설정은 보존).
3) Windows 로그인 시 `start_desk.vbs`가 자동 실행되도록 시작프로그램 바로가기를 등록하고, 내가 바로 실행할 수 있게 경로를 알려줘.
```

*(선택)* 훅 대신/함께 초저토큰 MCP(`chibi_start` / `chibi_done`)까지 연결하고 싶다면 아래 문장도 같이 붙여넣어 주세요.

```text
추가로 chibi-hive-desk 의 `mcp_server/chibi_mood_mcp.py` 를 내 하네스 MCP 서버로 등록하고, 세션 시작 시 `chibi_start`, 완료/확인 필요 시 `chibi_done`을 가볍게 호출할 수 있게 설정해 줘.
```

### 직접 설치하기

### 1. 저장소 받기 및 패키지 설치
Python 3.11 이상이 필요합니다.

```powershell
git clone https://github.com/totokim222111/chibi-hive-desk.git
cd chibi-hive-desk
pip install -r requirements.txt
```

### 2. 훅 & Antigravity 플러그인 연동 (0토큰 자동 감시)
기존 Claude Code 훅 설정을 자동 백업·보존한 채 병합하고, Antigravity 사용자 플러그인(`~/.gemini/config/plugins/chibi-hive/`)을 현재 폴더 경로에 맞게 설치합니다.

```powershell
python hooks/install_hooks.py --install
```

> 되돌리기(설치 제거): `python hooks/install_hooks.py --uninstall`

### 3. 실행하기
- **간편 실행 (콘솔 창 없음)**: 탐색기에서 `start_desk.vbs` 더블클릭
- **PowerShell 실행**: `.\start_desk.ps1`
- **데모 모드 바로 구경하기**: `python -B ui/app.py --demo`

### 4. Windows 로그인 시 자동 실행 등록 (선택)
```powershell
$lnk = Join-Path ([Environment]::GetFolderPath('Startup')) 'ChibiHiveDesk.lnk'
$sc = (New-Object -ComObject WScript.Shell).CreateShortcut($lnk)
$sc.TargetPath = "$env:SystemRoot\System32\wscript.exe"
$sc.Arguments = "`"$((Get-Location).Path)\start_desk.vbs`""
$sc.WorkingDirectory = (Get-Location).Path
$sc.Save()
```

---

## 조작법 요약

| 동작 | 방법 |
| :--- | :--- |
| 세션 복귀 / 목록 열기 | 치비 **좌클릭** (1건이면 즉시 창 전환, 다중 세션이면 목록 팝업) |
| 가장 급한 `!` 바로 이동 | 스테이지 **더블클릭** |
| 위치 이동 | 오피스 빈 공간 **좌클릭 드래그** (`위치 초기화`로 우하단 복귀) |
| 설정 메뉴 | 오피스 또는 작업표시줄 트레이 아이콘 **우클릭** |
| **클릭 통과 켜기 / 해제** | 전역 단축키 **`Ctrl+Alt+Shift+C`** 또는 **트레이 아이콘 좌클릭** |
| 세션 목록 닫기 | 팝업 **바깥 클릭** 또는 **`Esc`** |
| 에피소드 즉시 감상 | 우클릭 → **`재밌는 행동 바로 보기`** 또는 **`데모 연출`** |

---

## 선택형 초저토큰 MCP (`chibi_start` / `chibi_done`)

기본 훅·로그 감시만으로도 토큰 소모 0으로 자동 동작합니다. 훅을 쓰기 어려운 환경이거나 에이전트가 직접 시작/완료 알람을 보내고 싶을 때는 경량 MCP 서버(`mcp_server/chibi_mood_mcp.py`, 전체 툴 스키마 약 1,019자 / 응답 `"ok"`)를 연결할 수 있습니다.

```powershell
# Claude Code
claude mcp add chibi-hive -- python -B "<설치경로>/mcp_server/chibi_mood_mcp.py"

# Codex
codex mcp add chibi-hive -- python -B "<설치경로>/mcp_server/chibi_mood_mcp.py"
```

- `chibi_start(h, t="", s="", k="")`: 작업 시작 보고 (`h`: `antigravity` | `claude` | `codex`)
- `chibi_done(h, m="", need=false, s="")`: 작업 완료 골드 `!` (또는 `need=true`로 확인 요청 빨강 `!`)
- 이미 훅/감시기로 추적 중인 활성 세션이 있으면 자동으로 병합되어 치비가 중복 생성되지 않습니다.

---

## 보안 및 프라이버시

- 상태 허브는 **`127.0.0.1` 루프백 전용**으로만 열리며, 실행마다 생성되는 48자리 로컬 접근 토큰(`hub_runtime.json`, Git 제외)을 검증합니다.
- 외부 서버로 어떠한 텔레메트리나 대화 내용도 전송하지 않습니다.

---

## 라이선스

- **코드·스크립트·UI·플러그인·문서·오피스 소품 (캐릭터 제외 전체)**: [**The Unlicense**](LICENSE) (퍼블릭 도메인 — 조건 없이 자유롭게 사용·수정·재배포 가능)
- **제외 대상 — 캐릭터 자산 (`assets/characters/**` 및 `docs/media/` 내 캐릭터 그래픽)**: 본 프로젝트의 The Unlicense 적용 대상에서 제외되며, 원 출처 저장소([`totokim222111/ai-character-sheets`](https://github.com/totokim222111/ai-character-sheets))의 라이선스 및 권리 정책을 따릅니다.
- 문서에 언급된 제품명·상표(Antigravity, Claude, Codex, ChatGPT 등)는 각 권리자에게 귀속되며, 본 프로젝트는 비공식 커뮤니티 도구입니다.
