#!/usr/bin/env python3
"""게이트를 검사한다: 원고를 일부러 망가뜨린 사본마다 게이트가 그 규칙으로 실패하는지 본다.
사례에 기대 문구가 있으면(G13 처럼 한 규칙에 사례가 여럿) 그 문구가 「실패」 항목에 있어야 잡은 것으로 본다.

    python3 manual/tools/test_gate.py manual/overview-final.html

게이트(manual_gate.py)나 gate_config.json 을 고친 뒤에는 반드시 돌린다.
원고 자체는 건드리지 않는다(임시 폴더에 사본을 만든다).
"""
import re
import subprocess
import sys
import tempfile
from pathlib import Path

GATE = Path(__file__).resolve().parent / "manual_gate.py"


def once(s, a, b):
    assert a in s, f"시험용 치환 대상이 원고에 없습니다: {a[:50]}"
    return s.replace(a, b, 1)


def mutate_split(s):  # 담당 카드 하나를 한 쪽보다 길게
    return re.sub(r'(<div class="work">)', lambda m: m.group(1) + "아주 긴 설명 줄입니다. " * 400, s, count=1)


def mutate_symbol(s):
    return re.sub(r'(<p class="muted">)', r"\1★ ", s, count=1)


def mutate_code(s):
    return re.sub(r'(<p class="lede">)', r"\1W-CO-02 화면에서 ", s, count=1)


def mutate_notice(s):
    return re.sub(r'<p data-role="no-modify"><b>Nghiêm cấm.*?</p>', "", s, count=1, flags=re.S)


def mutate_font(s):
    return re.sub(r"(@media print\{)", r"\1\n  .k{font-size:7px !important}", s, count=1)


def mutate_sparse(s):
    return re.sub(r"(@media print\{)", r"\1\n  .quick{break-before:page}", s, count=1)


def mutate_toc(s):
    return re.sub(r'(data-toc="ov-2".*?<span class="pg">)\d+', r"\g<1>99", s, count=1, flags=re.S)


def mutate_order(s):
    m = re.search(r'<section class="front wrap" id="notice">.*?</section>\n', s, re.S)
    s2 = s[:m.start()] + s[m.end():]
    i = s2.index('<nav class="toc"')
    return s2[:i] + m.group(0) + s2[i:]


def mutate_page(s):
    return once(s, "size:A4;", "size:letter;")


def mutate_company(s):
    return once(s, "consent of CREFLE inc.", "consent of CREFLE")


def mutate_orphan(s):  # 제목이 쪽 끝에 남도록 바로 뒤 내용을 다음 쪽으로 민다
    s = re.sub(r'(<h3 id="ov-1-label">)', r'<div style="height:0"></div>\1', s, count=1)
    return re.sub(r"(@media print\{)", r"\1\n  #ov-1-label + p{break-before:page}\n  #ov-1-label{break-after:auto !important}", s, count=1)


def mutate_scene_crop(s):  # 장면 그림을 잘라 낸 꼴(.ph.cut + 자르기 좌표)로
    return once(s, '<div class="ph r-web">', '<div class="ph r-web cut" style="--x:200;--y:48;--w:760;--h:600">')


def mutate_mark_out(s):  # 첫 짝표 상자를 그림 오른쪽 밖으로
    s2, k = re.subn(r'(<span class="mk [rltb]" style="--x:)\d+', r"\g<1>1300", s, count=1)
    assert k, "짝표 상자가 원고에 없습니다"
    return s2


def mutate_key_missing(s):  # 첫 범례에서 「가」 줄을 뺀다(그림에는 남음)
    s2, k = re.subn(r'<dt><i class="mkn">가</i></dt><dd>.*?</dd>', "", s, count=1, flags=re.S)
    assert k, "범례 「가」 줄이 원고에 없습니다"
    return s2


def mutate_mark_order(s):  # 첫 장면 단계 글에서 짝표 가·나 자리를 바꾼다(나가 먼저 나옴)
    i = s.index('<ol class="steps"')
    a = s.index('<i class="mkn">가</i>', i)
    b = s.index('<i class="mkn">나</i>', a)
    ga, na = '<i class="mkn">가</i>', '<i class="mkn">나</i>'
    return s[:a] + na + s[a + len(ga):b] + ga + s[b + len(na):]


def mutate_scene_sparse(s):  # 장면 하나를 그림만 남기고 쪽을 끊는다 → 장면 쪽이 50% 미만(장면에 사유를 붙여도 실패해야 함)
    img = 'img/0/U01-02.png'
    assert img in s, "시험용 그림이 원고에 없습니다"
    i = s.rindex('<div class="scene"', 0, s.index(img))
    s = s[:i] + '<div class="scene" data-gate-sparse-ok="장면 하나가 한 쪽"' + s[i + len('<div class="scene"'):]
    sel = '.scene:has(img[src$="U01-02.png"])'
    return re.sub(r"(@media print\{)", r"\1\n  " + sel + r" > .steps{display:none}\n  " + sel + r" + *{break-before:page}", s, count=1)


# --- G13 좌표 기록(.boxes.json) 사례: 사본 폴더에 첫 그림의 좌표 기록을 만들어 쓴다 ---
BOX_IMG = "img/0/U01-01.png"
BOX_MARKS = [("가", (542, 356, 356, 78), "아이디"), ("나", (542, 440, 356, 78), "비밀번호"),
             ("다", (544, 533, 352, 56), "로그인"), ("라", (1329, 8, 103, 40), "한국어")]


def with_boxes(s, td):
    """첫 그림을 사본 폴더의 boxl/ 로 돌리고, 짝표마다 사방 4px 안쪽 요소를 기록한 좌표 파일을 둔다."""
    import json
    assert BOX_IMG in s, "시험용 그림이 원고에 없습니다"
    d = td / "boxl"
    d.mkdir(exist_ok=True)
    png = d / "U01-01.png"
    if not png.exists():
        png.symlink_to((Path(sys.argv[1]).resolve().parent / BOX_IMG))
    boxes = [{"t": t, "k": "text", "x": x + 4, "y": y + 4, "w": w - 8, "h": h - 8} for _, (x, y, w, h), t in BOX_MARKS]
    (d / "U01-01.boxes.json").write_text(json.dumps({"v": 1, "viewport": {"w": 1440, "h": 900}, "boxes": boxes}, ensure_ascii=False))
    return s.replace(f'src="{BOX_IMG}"', 'src="boxl/U01-01.png"', 1)


def mutate_mark_off_record(s, td):  # 좌표 기록이 있는 그림에서 짝표 「가」를 엉뚱한 자리로(그림 안이라 「그림 범위」는 통과)
    s = with_boxes(s, td)
    a = '<span class="mk r" style="--x:542;--y:356;'
    assert a in s, "시험용 짝표가 원고에 없습니다"
    return s.replace(a, '<span class="mk r" style="--x:980;--y:356;', 1)


CASES = [
    ("G2 잘림", mutate_split),
    ("G8 기호 정리", mutate_symbol),
    ("G10 화면 코드", mutate_code),
    ("G9 비밀 표기", mutate_notice),
    ("G7 글자 크기", mutate_font),
    ("G5 빈 쪽", mutate_sparse),
    ("G6 목차", mutate_toc),
    ("G4 앞붙이", mutate_order),
    ("G1 쪽 크기", mutate_page),
    ("G3 외톨이 제목", mutate_orphan),
    ("G12 회사명", mutate_company),
    ("G13 장면 판면", mutate_scene_crop, "잘라 낸 그림"),
    ("G13 장면 판면", mutate_mark_out, "그림 범위"),
    ("G13 장면 판면", mutate_key_missing, "범례(dl.key)에 없습니다"),
    ("G13 장면 판면", mutate_mark_order, "처음 나오는 순서"),
    ("G5 빈 쪽", mutate_scene_sparse, "장면 쪽 기준"),
    ("G13 장면 판면", mutate_mark_off_record, "실증 때 기록한 화면 요소와 어긋납니다"),
]


def gate(path):
    r = subprocess.run([sys.executable, str(GATE), str(path)], capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


def main():
    src = Path(sys.argv[1]).resolve()
    base = src.read_text()
    code, out = gate(src)
    ok = True
    print(f"{'통과' if code == 0 else '실패'}  원고 그대로 → 게이트 통과해야 함")
    if code != 0:
        ok = False
        print(out)
    with tempfile.TemporaryDirectory() as td:
        # 사본 옆에 그림 폴더를 이어 둔다(img/ 경로가 살아야 그림 크기·장면 배치를 원고와 같게 잰다)
        if (src.parent / "img").is_dir():
            (Path(td) / "img").symlink_to(src.parent / "img")
        for rule, fn, *want in CASES:
            p = Path(td) / "case.html"
            p.write_text(fn(base, Path(td)) if fn.__code__.co_argcount == 2 else fn(base))
            code, out = gate(p)
            fail_lines = out.split("## 경고")[0].split("## 참고")[0]
            hit = code == 1 and f"[{rule}]" in fail_lines and all(w in fail_lines for w in want)
            ok &= hit
            print(f"{'통과' if hit else '실패'}  {rule}{' — ' + want[0] if want else ''} 를 깬 사본 → 게이트가 잡아야 함")
            if not hit:
                print(out[-1500:])
        # 좌표 기록이 맞는 사본은 통과해야 하고, 기록과 맞춰 본 것이 보고에 나와야 한다
        p = Path(td) / "case.html"
        p.write_text(with_boxes(base, Path(td)))
        code, out = gate(p)
        hit = code == 0 and "좌표 기록이 있는 그림 1장" in out and "어긋납니다" not in out
        ok &= hit
        print(f"{'통과' if hit else '실패'}  G13 좌표 기록과 맞는 짝표 → 게이트 통과 + 기록 대조 보고")
        if not hit:
            print(out[-1500:])
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
