---
name: manual-gate
description: "OMF-MES 사용자 매뉴얼의 A4 PDF 검사 게이트(manual/tools/manual_gate.py)를 실행하고 실패를 고치는 방법. 매뉴얼 HTML 을 고친 뒤, PDF 를 뽑을 때, 「쪽 잘림·빈 쪽·장면 쪽·목차 쪽 번호·기호 정리·비밀 표기·화면 코드·장면 판면(짝표·범례)」을 확인할 때, 게이트 실패 메시지를 해석할 때, 게이트나 gate_config.json 을 고칠 때 반드시 이 스킬을 사용할 것."
---

# 매뉴얼 검사 게이트

게이트는 원고를 A4 PDF 로 뽑아 규칙을 기계로 검사한다. **통과해야만 PDF 를 쓴다.** 사람 눈으로 10쪽을 넘겨 보며 잘린 카드를 찾는 일은 놓치기 쉽기 때문에 게이트가 대신한다.

## 실행

```bash
# 검사만
python3 manual/tools/manual_gate.py manual/overview-final.html
# 목차 쪽 번호를 실제 쪽으로 고친 뒤 다시 검사
python3 manual/tools/manual_gate.py manual/overview-final.html --fix-toc
# 통과하면 PDF 를 쓴다(이것이 PDF 를 만드는 유일한 방법)
python3 manual/tools/manual_gate.py manual/overview-final.html --fix-toc --out manual/overview-final-a4.pdf
```

경로는 저장소 최상위 기준이다. `manual/` 에서 열었으면 앞의 `manual/` 를 뺀다.

필요한 것: Google Chrome(경로는 `gate_config.json` 의 `chrome`), poppler(`pdftotext`, `pdffonts`), 인터넷(Google Fonts). 결과는 `manual/_gate/report.md`·`report.json` 에 남는다. 종료 코드 0 = 통과, 1 = 실패.

## 원리

검사용 사본을 임시 폴더에 만들어, 끊기면 안 되는 요소(인쇄 CSS 의 `break-inside:avoid` 대상)와 제목·장 머리마다 보이지 않는 표식(`ZZG12S`/`ZZG12E`)을 시작과 끝에 심는다. 사본을 PDF 로 뽑아 `pdftotext -bbox` 로 표식이 몇 쪽에 있는지 읽는다. 시작과 끝 표식의 쪽이 다르면 그 요소가 잘린 것이다. 글자 크기는 사본에 인쇄 CSS 를 켜 놓고 computed font-size 로 잰다. 원고 파일은 `--fix-toc` 외에는 건드리지 않는다.

## 규칙과 고치는 법

| 규칙 | 실패 뜻 | 고치는 법 |
|---|---|---|
| G1 쪽 크기 | A4 가 아닌 쪽 | `@page{size:A4}` 확인. 다른 `@page` 이름 규칙에 size 를 따로 주지 않는다 |
| G2 잘림 | 요소가 두 쪽에 걸침 | 그 요소가 한 쪽보다 길면 나눈다. 아니면 앞 내용을 줄이거나 배치를 바꾼다. `break-inside:avoid` 를 빼서 통과시키지 않는다 |
| G3 외톨이 제목 | 제목만 쪽 끝에 남음 | 제목에 `break-after:avoid`, 제목과 첫 덩어리를 묶거나 앞 내용을 조정 |
| G4 앞붙이 | 표지·비밀 표기·목차 순서나 한 쪽 넘침 | 순서를 되돌리고, 넘친 쪽은 글·여백을 줄인다 |
| G5 빈 쪽 | `sparse_min_fill`(60%)보다 덜 찬 쪽. **장면 쪽**(장면 = 그림 + 단계로 끝나는 쪽)은 `scene.page_min_fill`(50%) 이상이면 자동 허용(「참고」에 「장면 쪽」), 미만이면 실패 | 강제 쪽 나눔(`break-before`)을 다시 보거나 내용을 당긴다. 장면 쪽은 장면을 합치거나 참고·주의 상자를 그 쪽으로(manual-style 8.7). 장면이 아닌 의도된 빈 쪽(장 끝 등)만 `data-gate-sparse-ok="사유"` — `div.scene` 에 단 사유는 받지 않고 경고 |
| G6 목차 | 목차 쪽 번호 ≠ 실제 | `--fix-toc` |
| G7 글자 크기 | 인쇄 글자 < 7pt | 글자를 키우고 배치로 공간을 만든다 |
| G8 기호 정리 | 등록 안 된 기호 / 정리에 빠진 기호 | manual-style 6절대로 본문·`#symbols`·`gate_config.json` 세 곳을 맞춘다 |
| G9 비밀 표기 | 3개 언어 문구 빠짐 | `#notice` 의 ko·en·vi 상자와 두 문단(confidential, no-modify) 복구 |
| G10 화면 코드 | 본문에 설계 화면 코드 | 화면 이름·메뉴 경로로 바꾼다 |
| G11 글꼴 | 내장 안 된 글꼴 | 글꼴 링크·`font-family` 확인 |
| G12 회사명 | 회사명 표기 어긋남 | 한국어 「크레플 (주)」, 외국어 「CREFLE inc.」 (`gate_config.json` 의 `company`) |
| G13 장면 판면 | 본문 장(`section.sc`)에서: 잘라 낸 그림(`.ph.cut`·`.ph` 의 `--x/--y`·`.cut` CSS·기기 크기와 다른 그림 파일·`figure.scn .ph` 밖 그림), 장면당 그림 ≠ 1장, 짝표 상자가 그림 범위(0~W, 0~H) 밖, 짝표 글자가 「가」부터 빠짐·겹침, 그림 짝표 ≠ 범례 짝표, 그림에 없는 글 속 짝표, 글 속 짝표가 처음 나오는 순서가 가→나→다 아님, 장면 밖 짝표 | manual-style 8.2·8.4. 좌표를 고치면 8.5 대로 다시 확인. 단계 행당 짝표 `max_marks_per_step`(3) 초과는 **경고** — 단계를 나눌지 판단. 그림 옆 실증 좌표 기록(`<그림>.boxes.json`)이 있으면: 짝표 상자의 맞음 점수(`scene.boxes`: 요소 상자 사방 `pad` 4px 와의 IoU, 요소 하나 또는 짝표 안 요소 묶음)가 `fail_below`(0.35) 미만이면 **실패**(대상과 어긋남), `warn_below`(0.6) 미만이면 경고, 범례 화면 글자 ≠ 그 자리 화면 글자면 경고. 기록 없는 그림 수는 「참고」 |

G13 은 **좌표 기록이 있는 그림만** 짝표가 대상 위에 있는지 본다(`manual/tools/boxes.py` 의 `match()` 와 같은 계산). 기록이 없는 그림(2026-12-07 까지 찍은 0장·A-1)은 좌표가 그림 안이기만 하면 통과하므로 아래 눈 검사가 맡는다. 글자 상자가 화면 글자를 덮는지는 기록이 있어도 눈 검사 몫이다. 기준값(`scene.page_min_fill`, `letters`, `max_marks_per_step`)은 `gate_config.json` 의 `scene` 에 있다.

경고(`G8 … 쓰지 않습니다`)는 실패가 아니지만, 기호 정리에 쓰지 않는 기호가 남았다는 뜻이니 지울지 판단한다. 「참고 · 링크」는 아직 합쳐지지 않은 본문 장으로 가는 링크 목록이다.

## 게이트를 고칠 때

게이트를 느슨하게 만들어 통과시키는 것은 규칙 위반이다. 규칙을 바꿔야 한다면 이유를 사용자에게 먼저 말하고 승인을 받는다. 게이트(`manual_gate.py`)나 `gate_config.json` 을 고친 뒤에는 반드시 게이트 자체 시험을 돌린다:

```bash
python3 manual/tools/test_gate.py manual/overview-final.html
```

원고를 일부러 망가뜨린 사본 17가지(G1~G10, G12, G13 다섯 — 자르기 흔적·그림 밖 짝표·범례 짝 빠짐·순서 어긋남·좌표 기록과 어긋난 짝표, G5 장면 쪽 50% 미만)와, 좌표 기록과 맞는 사본 1가지(통과 + 「기록과 맞춰 보았습니다」 보고)마다 게이트가 그 규칙으로 실패하는지, 원고 그대로는 통과하는지 본다. 하나라도 「실패」면 게이트가 무뎌진 것이다. 새 규칙을 더하면 `test_gate.py` 의 `CASES` 에도 망가뜨리는 사례를 더한다 — 한 규칙에 사례가 여럿이면 세 번째 값으로 실패 문구 일부를 적어 그 검사가 잡았는지까지 본다. 사본은 임시 폴더에 `img` 를 이어 두고 만든다(그림이 있어야 배치가 원고와 같다). 3분쯤 걸린다.

## 사람 눈 확인(게이트가 못 보는 것)

겹친 글자, 어색한 줄바꿈, 색 대비, 화면 가로 넘침은 게이트가 보지 못한다. `snap.py` 로 그림을 만들어 본다(그림은 `manual/_gate/` 아래에만 생긴다):

```bash
python3 manual/tools/snap.py manual/overview-final.html                       # 전 쪽 80dpi + 화면 1280px·390px
python3 manual/tools/snap.py manual/overview-final.html --pages 4,7 --dpi 110 --no-screen   # 바뀐 쪽만 크게
```

| 바꾼 것 | 볼 것 |
|---|---|
| 글자만(문장 추가·수정) | 바뀐 쪽 110dpi |
| 배치·CSS·새 카드·새 장 | 전 쪽 80dpi + 바뀐 쪽 110dpi + 화면 1280px·390px |
| 화면 그림·짝표(장면 판면) | 바뀐 장면 쪽 **150dpi**: 짝표 상자가 가리키는 대상 둘레에 맞는지(어긋남 = 실패), 글자 상자가 화면 글자·다른 단추를 덮지 않는지, 겹친 상자의 글자 상자가 가려지지 않는지. 그리고 화면 1280px·390px |
