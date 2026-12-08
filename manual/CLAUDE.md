# OMF-MES 사용자 매뉴얼

## 하네스: 매뉴얼 편집

**목표:** 누가 고쳐도 A4 PDF 가 잘림 없이 나오고, 기호·비밀 표기·목차 규칙이 지켜지게 한다.

**트리거:** 이 폴더의 매뉴얼을 고치거나 PDF 를 뽑는 작업은 `manual-orchestrator` 스킬을 따른다(규칙은 `manual-style`, 검사는 `manual-gate`). 단순 질문은 직접 답해도 된다.

**바꿀 수 없는 것:** PDF 는 `python3 manual/tools/manual_gate.py manual/overview-final.html --fix-toc --out manual/overview-final-a4.pdf` 로만 만든다. 게이트를 통과하지 못하면 PDF 도 없다.

하네스 구조를 한눈에 보려면 `harness-guide.html` 을 브라우저로 연다. 에이전트·스킬은 이 폴더의 `.claude/` 에 있다. 저장소 최상위에서 Claude Code 를 열면 스킬은 `manual:` 접두로 보이고, 에이전트 정의를 바로 쓰려면 이 폴더(`manual/`)에서 연다.

**변경 이력:**
| 날짜 | 변경 내용 | 대상 | 사유 |
|------|----------|------|------|
| 2026-12-05 | 초기 구성: 검사 게이트(G1~G11)·게이트 자체 시험, 편집·검사 에이전트, 스타일·게이트·오케스트레이터 스킬 | 전체 | 다른 팀원이 고쳐도 A4 잘림 등 규칙을 지키게 하라는 요청 |
| 2026-12-05 | 사용자 지정 기호 우선·기호 등록 권한 명확화, 작업 기록 이름 통일, 기준 측정 단계, 눈 검사 도구(snap.py)·범위 표, 실행 위치별 경로, 변경 이력 범위 | skills 3종, agents 2종, tools/snap.py | 시험 운용(새 팀원 역할 에이전트) 피드백 8건 |
| 2026-12-05 | 회사명 표기 규칙(G12) 추가: 한국어 「크레플 (주)」, 외국어 「CREFLE inc.」 | tools/manual_gate.py, gate_config.json, test_gate.py, manual-style, manual-gate | 사용자 지시 |
| 2026-12-07 | 실증 하네스 추가: 환경·현장 역할·판정·수정 에이전트, 실증 스킬, 실증 DB 도구(venv.sh·seed.cjs), 단위 카드(0장). 실행 기록(verify/runs)·로그인 값은 git 제외 | agents/verify-*, skills/manual-verify, verify/, .gitignore | 매뉴얼 단계·그림을 실제 화면 실증에서 얻으라는 지시(0장 「처음 사용하기」) |
| 2026-12-07 | 장면 판면: 게이트 G13(자르기 금지·짝표 그림 안·가나다 차례·범례 짝·단계당 3개 경고), G5 장면 쪽 기준(장면으로 끝나는 쪽 50% 이상 자동 허용, `scene.page_min_fill`), 자체 시험 5사례 추가, 옛 0장 CSS(`.c0`·`.st0`·`figure.shot`·`.shots`·`dl.meta0`) 정리, manual-style 8절(PDA 205px·`break-after:auto`·`.who0`·겹친 짝표·번호 참조·G8 글자)·manual-gate·writer(PIL→150dpi, 사본·장 조각 병렬)·gatekeeper(짝표 눈 검사)·orchestrator(장 나눠 바꾸기 흐름) | tools/manual_gate.py, test_gate.py, gate_config.json, skills 3종, agents 2종 | 「스크린샷이 작아 본문과 비교가 어렵다」 피드백 → 시안 B2(장면 판면) 선택, 사용자 「하네스를 수정하라」 지시 |
| 2026-12-08 | 실증 촬영 때 화면 요소 좌표 기록: `verify/env/shot.js`(스크린샷과 같은 순간의 좌표 → `<그림>.boxes.json`)·`tools/boxes.py`(keep·copy·redact·find·at·overlay). G13 이 좌표 기록이 있는 그림의 짝표를 기록과 맞춰 봄(맞음 점수 `scene.boxes` 0.35 미만 실패·0.6 미만 경고, 범례 글자 ≠ 화면 글자 경고, 기록 없는 그림 수 참고). 자체 시험 1+1사례. 용어·기호·개요 장 머리를 `sc-head` 로, 비밀문서·목차 머리·목차 갈래 줄을 장면 판면 모양으로 | tools/manual_gate.py, boxes.py, test_gate.py, gate_config.json, verify/env/shot.js, agents(verify-operator·judge, manual-writer·gatekeeper), skills(manual-verify·style·gate), harness-guide.html, overview-final.html | 사용자 지시 「실증 촬영 시점에 좌표를 남기고 G13 도 갱신」 「나머지 장도 맞춰」 |
