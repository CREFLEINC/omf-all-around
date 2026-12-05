#!/usr/bin/env python3
"""게이트를 검사한다: 원고를 일부러 망가뜨린 사본마다 게이트가 그 규칙으로 실패하는지 본다.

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
        for rule, fn in CASES:
            p = Path(td) / f"case.html"
            p.write_text(fn(base))
            code, out = gate(p)
            hit = code == 1 and f"[{rule}]" in out
            ok &= hit
            print(f"{'통과' if hit else '실패'}  {rule} 를 깬 사본 → 게이트가 잡아야 함")
            if not hit:
                print(out[-1500:])
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
