---
name: manual-orchestrator
description: "OMF-MES 사용자 매뉴얼(omf-all-around/manual) 편집 작업 전체를 조율한다: 편집(manual-writer) → 검사 게이트(manual-gatekeeper) → 통과할 때까지 반복 → A4 PDF 출력. 매뉴얼 내용 추가·수정·디자인 변경, 새 장 추가, 표지·비밀문서 표기·목차·용어 정리·기호 정리 수정, PDF 다시 뽑기 요청 시 반드시 이 스킬을 사용할 것. 후속 작업: 매뉴얼 다시 실행, 재검사, 업데이트, 보완, 이전 결과 개선, 「개요만 다시」 같은 부분 수정 요청에도 사용."
---

# 매뉴얼 오케스트레이터

매뉴얼 편집 요청을 받아 「고치고 → 검사하고 → 통과할 때까지 반복 → PDF」로 끝낸다. 게이트 통과 없이는 PDF 를 만들지 않는다.

## 실행 모드: 서브 에이전트 (생성-검증 패턴)

편집자와 검사자가 대화할 일이 없고, 검사 결과가 게이트 보고 파일 하나로 충분히 전달되므로 팀 통신 대신 서브 에이전트를 순서대로 부른다. 작은 수정(문장 한두 줄)은 오케스트레이터가 직접 고치고 Phase 3(검사)만 서브 에이전트로 돌려도 된다. 검사는 고친 사람과 다른 눈이 보는 것이 핵심이다.

## 구성

| 에이전트 | 정의 | 스킬 | 출력 |
|---|---|---|---|
| manual-writer | `.claude/agents/manual-writer.md` | manual-style | 원고 수정, `_workspace/{n}_writer_changes.md` |
| manual-gatekeeper | `.claude/agents/manual-gatekeeper.md` | manual-gate | `_workspace/{n}_gatekeeper_report.md` |

Agent 도구를 부를 때는 `model: "opus"` 를 주고, 프롬프트 첫 줄에 해당 에이전트 정의 파일을 읽으라고 적는다(빌트인 `general-purpose` 타입 사용).

## 작업 기록 이름

`manual/_workspace/{번호 2자리}_{역할}_{내용}.{확장자}` 하나로 통일한다. 예: `00_request.md`, `00_baseline.md`, `01_writer_backup.html`(고치기 전 원고), `01_writer_changes.md`, `01_gatekeeper_report.md`, 두 번째 반복은 `02_…`. 경로는 저장소 최상위 기준이며 `manual/` 에서 열었으면 앞의 `manual/` 를 뺀다.

## 워크플로우

### Phase 0: 컨텍스트 확인
1. `manual/_workspace/` 와 `manual/_gate/report.md` 가 있는지 본다(처음이면 둘 다 없다).
2. 없으면 초기 실행. 있으면 최근 `*_writer_changes.md`·게이트 보고를 읽고, 사용자 요청이 그 후속(부분 수정)인지 새 작업인지 판단한다. 새 작업이면 기존 `_workspace/` 를 `_workspace_{YYYYMMDD_HHMM}/` 로 옮긴다.

### Phase 1: 요청 정리와 기준 측정
- 바꿀 내용을 항목으로 적어 `manual/_workspace/00_request.md` 에 남긴다.
- **고치기 전에 게이트를 한 번 돌려** 기준(쪽 수, 목차 쪽 번호, 실패 유무)을 `00_baseline.md` 에 적는다. 원래부터 있던 실패와 이번에 생긴 실패를 구분하기 위해서다.
- 화면·기능 사실이 필요하면 코드·설계서에서 확인할 목록을 함께 적는다.

### Phase 2: 편집 — manual-writer
- 입력: `00_request.md`, (있으면) 이전 게이트 보고.

### Phase 3: 검사 — manual-gatekeeper
- 게이트 + 눈 검사. 판정이 실패면 보고를 들고 Phase 2 로 돌아간다.
- **반복 상한 3회.** 세 번째에도 실패하면 멈추고 사용자에게 실패 항목과 선택지를 보고한다(예: 쪽을 늘릴지, 내용을 줄일지).

### Phase 4: 출력
- `python3 manual/tools/manual_gate.py manual/overview-final.html --fix-toc --out manual/overview-final-a4.pdf`
- 검토용 아티팩트가 이미 있으면 게이트 통과 뒤 같은 주소로 갱신한다(새 주소를 만들지 않는다). 커밋·푸시는 사용자가 요청했을 때만 한다.

### Phase 5: 보고 (한국어)
- 바꾼 것, 쪽 수와 쪽 구성, 게이트 결과, 「확인할 것」, 원어민 검토가 필요한 문구.
- 사용자에게 개선할 점이 있는지 묻는다.
- `manual/CLAUDE.md` 변경 이력에는 **하네스(스킬·에이전트·게이트·설정의 기준값) 변경만** 적는다. 원고 내용 변경은 `_workspace/` 기록으로 충분하다. 기호 등록처럼 `gate_config.json` 의 `symbols` 만 바뀐 것은 원고 변경으로 본다.

## 에러 핸들링
- 게이트가 환경 문제(크롬·poppler·글꼴)로 돌지 않으면 오류 원문을 보여 주고 멈춘다. 검사 없이 PDF 를 만들지 않는다. 새로 설치가 필요하면 사용자에게 먼저 묻는다.
- 서브 에이전트가 실패하면 1회 다시 부르고, 또 실패하면 그 단계 없이 진행하지 말고 사용자에게 보고한다.

## 테스트 시나리오
- **기호 추가**: 「참고 상자 앞에 ※ 를 붙여줘」 → writer 가 본문·`#symbols`·`gate_config.json` 세 곳 등록 → `test_gate.py` → 게이트 통과 → 보고에 「다른 참고 상자에도 붙일지」 질문.
- **정상**: 「용어 정리에 '반납'을 더해줘」 → writer 가 `#terms` 에 항목 추가 → gatekeeper 게이트 통과(용어 쪽 채움 비율 변화만) → `--out` 으로 PDF → 보고.
- **실패 반복**: 「개요-1 에 기기 카드 하나 더」 → 카드가 쪽 끝에서 잘림(G2) → writer 가 배치 조정 → 다시 G2 → 세 번째 실패 → 「개요-1 을 3쪽으로 늘릴지, 카드 설명을 줄일지」 사용자에게 질문.
- **게이트 변경**: 「빈 쪽 기준을 50%로 낮춰줘」 → 사용자 지시이므로 `gate_config.json` 수정 → `test_gate.py` 로 게이트 자체 시험 → 변경 이력 기록.
