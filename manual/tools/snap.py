#!/usr/bin/env python3
"""매뉴얼 눈 검사용 그림을 manual/_gate/ 아래에 만든다(원고 폴더를 어지럽히지 않게).

    python3 manual/tools/snap.py manual/overview-final.html            # 쪽 그림(80dpi) + 화면 1280px·390px
    python3 manual/tools/snap.py manual/overview-final.html --pages 4,7 --dpi 110   # 바뀐 쪽만 크게

- 쪽 그림: manual/_gate/pages/p-NN.png (게이트가 만든 PDF 가 아니라 원고를 새로 뽑아 찍는다)
- 화면: manual/_gate/screens/w1280.png, w390.png
  헤드리스 크롬은 창 폭이 약 500px 아래로 줄지 않으므로 390px 는 iframe 에 넣어 찍는다.
"""
import argparse
import json
import subprocess
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("html", type=Path)
    ap.add_argument("--pages", help="쉼표로 쪽 번호(없으면 전부)")
    ap.add_argument("--dpi", type=int, default=80)
    ap.add_argument("--no-screen", action="store_true")
    a = ap.parse_args()
    chrome = json.loads((HERE / "gate_config.json").read_text())["chrome"]
    src = a.html.resolve()
    out = src.parent / "_gate"
    pages_dir, screens = out / "pages", out / "screens"
    pages_dir.mkdir(parents=True, exist_ok=True)
    screens.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as td:
        pdf = Path(td) / "p.pdf"
        subprocess.run([chrome, "--headless=new", "--disable-gpu", "--no-pdf-header-footer",
                        "--virtual-time-budget=10000", f"--print-to-pdf={pdf}", src.as_uri()], capture_output=True)
        for old in pages_dir.glob("p-*.png"):
            old.unlink()
        nums = [int(x) for x in a.pages.split(",")] if a.pages else [None]
        for n in nums:
            rng = ["-f", str(n), "-l", str(n)] if n else []
            subprocess.run(["pdftoppm", "-r", str(a.dpi), "-png", *rng, str(pdf), str(pages_dir / "p")], check=True)
        if not a.no_screen:
            subprocess.run([chrome, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--window-size=1280,2400",
                            f"--screenshot={screens / 'w1280.png'}", src.as_uri()], capture_output=True)
            frame = Path(td) / "frame.html"
            frame.write_text(f'<!doctype html><body style="margin:0"><iframe src="{src.as_uri()}" '
                             f'style="width:390px;height:2400px;border:0"></iframe>')
            subprocess.run([chrome, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--allow-file-access-from-files",
                            "--window-size=600,2400", f"--screenshot={screens / 'w390.png'}", frame.as_uri()], capture_output=True)
    print(f"쪽 그림: {pages_dir}")
    if not a.no_screen:
        print(f"화면: {screens}/w1280.png, w390.png (390px 그림은 왼쪽 390px 만 보면 된다)")


if __name__ == "__main__":
    main()
