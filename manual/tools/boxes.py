#!/usr/bin/env python3
"""실증 때 남긴 화면 요소 좌표(<그림>.boxes.json)를 다루는 도구.

좌표 파일은 실증 수행자가 `manual/verify/env/shot.js` 로 스크린샷과 같은 순간에 남긴다.
좌표는 원본 그림 픽셀(= 브라우저 css 픽셀, 창 왼쪽 위 0,0)이다. 원고 짝표 `.mk` 의 --x --y --w --h 와 같은 좌표계다.

  keep   <대상 경로(확장자 없이)>        방금 찍은 _shot/shot.png·shot.boxes.json 을 제 이름으로 옮긴다(크기 확인)
  copy   <원본.png> <대상.png>             그림과 좌표 파일을 함께 복사한다(runs → img)
  redact <그림.png> x,y,w,h [...]          가린 곳과 겹치는 요소를 좌표 파일에서 지운다(그림을 가렸으면 반드시)
  find   <그림.png> <화면 글자> [--pad 4]   글자가 맞는 요소와 짝표 좌표(--x..--h, 사방 pad 여백)를 보여 준다
  at     <그림.png> x,y,w,h                 짝표 상자가 어느 요소를 감싸는지와 맞음 점수(G13 과 같은 계산)
  overlay <그림.png> [--out 파일]          모든 요소 상자를 그림 위에 그려 눈으로 확인한다

게이트 G13 은 `match()` 를 그대로 쓴다.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
from pathlib import Path

SHOT = Path("manual/verify/runs/_shot/shot")
SUFFIX = ".boxes.json"


def sidecar(png: Path) -> Path:
    return png.with_suffix(SUFFIX)


def load(png: Path) -> dict | None:
    p = sidecar(png)
    return json.loads(p.read_text()) if p.exists() else None


def norm(t: str) -> str:
    """비교용: 공백·괄호·꺾쇠·기호를 빼고 소문자."""
    return re.sub(r"[\s\[\]「」『』()<>·:,.\-–—›>*+✓…]", "", t or "").lower()


def area(r):
    return max(0, r[2]) * max(0, r[3])


def inter(a, b):
    x, y = max(a[0], b[0]), max(a[1], b[1])
    x2, y2 = min(a[0] + a[2], b[0] + b[2]), min(a[1] + a[3], b[1] + b[3])
    return (x, y, x2 - x, y2 - y) if x2 > x and y2 > y else (0, 0, 0, 0)


def iou(a, b):
    i = area(inter(a, b))
    u = area(a) + area(b) - i
    return i / u if u else 0.0


def grow(r, pad, W=None, H=None):
    x, y, w, h = r[0] - pad, r[1] - pad, r[2] + 2 * pad, r[3] + 2 * pad
    if W is not None:
        x, y = max(0, x), max(0, y)
        w, h = min(w, W - x), min(h, H - y)
    return (x, y, w, h)


def rect(b):
    return (b["x"], b["y"], b["w"], b["h"])


def match(mark, boxes, pad=4):
    """짝표 상자(mark = (x,y,w,h))가 기록된 요소를 얼마나 맞게 감싸는지.

    점수 = 짝표 상자와 「요소 상자를 사방 pad 만큼 키운 것」의 IoU.
    요소 하나를 감싼 경우와, 짝표 안에 통째로 든 요소들의 바깥 둘레(표 한 줄·칸 묶음)를 감싼 경우 중 큰 쪽.
    돌려줌: (점수, 맞은 요소들 list, 설명)
    """
    vis = [b for b in boxes if not b.get("hid")]
    best, hit, how = 0.0, [], ""
    for b in vis:
        s = iou(mark, grow(rect(b), pad))
        if s > best:
            best, hit, how = s, [b], "요소 하나"
    inside = [b for b in vis if area(inter(mark, rect(b))) >= 0.9 * area(rect(b)) and area(rect(b)) > 0]
    if len(inside) > 1:
        x = min(b["x"] for b in inside); y = min(b["y"] for b in inside)
        x2 = max(b["x"] + b["w"] for b in inside); y2 = max(b["y"] + b["h"] for b in inside)
        s = iou(mark, grow((x, y, x2 - x, y2 - y), pad))
        if s > best:
            best, hit, how = s, inside, f"요소 {len(inside)}개 묶음"
    return best, hit, how


def text_agrees(legend: str, hit) -> bool:
    """범례에 적은 화면 글자가 맞은 요소의 글자와 같은지(포함 관계면 같다고 본다)."""
    L = norm(legend)
    if not L:
        return True
    for b in hit:
        T = norm(b.get("t", ""))
        if T and (L in T or T in L):
            return True
    return False


def parse_rect(s):
    v = [float(x) for x in s.split(",")]
    if len(v) != 4:
        raise SystemExit(f"x,y,w,h 꼴이어야 합니다: {s}")
    return tuple(v)


def png_size(p: Path):
    from PIL import Image
    with Image.open(p) as im:
        return im.size


def cmd_keep(a):
    src_png, src_js = SHOT.with_suffix(".png"), SHOT.with_suffix(SUFFIX)
    for f in (src_png, src_js):
        if not f.exists():
            raise SystemExit(f"{f} 가 없습니다 — shot.js 를 먼저 돌립니다.")
    dest = Path(a.dest)
    if dest.suffix == ".png":
        dest = dest.with_suffix("")
    d = json.loads(src_js.read_text())
    w, h = png_size(src_png)
    if (w, h) != (d["viewport"]["w"], d["viewport"]["h"]):
        raise SystemExit(f"그림 {w}×{h} 와 좌표 창 {d['viewport']} 가 다릅니다 — 배율(scale css)을 확인하고 다시 찍습니다.")
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(src_png), str(dest.with_suffix(".png")))
    shutil.move(str(src_js), str(dest.with_suffix(SUFFIX)))
    print(f"저장 {dest}.png · 좌표 {len(d['boxes'])}개 ({w}×{h})")


def cmd_copy(a):
    s, t = Path(a.src), Path(a.dest)
    t.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(s, t)
    if sidecar(s).exists():
        shutil.copy2(sidecar(s), sidecar(t))
        print(f"복사 {t} + 좌표")
    else:
        print(f"복사 {t} (좌표 파일 없음 — 짝표는 눈으로만 확인됨)")


def cmd_redact(a):
    png = Path(a.png)
    d = load(png)
    if not d:
        raise SystemExit(f"{sidecar(png)} 가 없습니다.")
    rs = [parse_rect(r) for r in a.rects]
    keep = [b for b in d["boxes"] if not any(area(inter(rect(b), r)) > 0 for r in rs)]
    gone = len(d["boxes"]) - len(keep)
    d["boxes"] = keep
    d.setdefault("redacted", []).extend([list(r) for r in rs])
    sidecar(png).write_text(json.dumps(d, ensure_ascii=False))
    print(f"가린 곳과 겹친 요소 {gone}개를 지웠습니다(남은 {len(keep)}개).")


def fmt(r):
    return ";".join(f"--{k}:{int(round(v))}" for k, v in zip("xywh", r))


def cmd_find(a):
    png = Path(a.png)
    d = load(png)
    if not d:
        raise SystemExit(f"{sidecar(png)} 가 없습니다 — 이 그림은 좌표 없이 찍혔습니다(PIL 로 확대해 잡는다).")
    W, H = d["viewport"]["w"], d["viewport"]["h"]
    q = norm(" ".join(a.text))
    rows = [b for b in d["boxes"] if q in norm(b.get("t", ""))]
    rows.sort(key=lambda b: (b.get("hid", 0), len(norm(b["t"])) - len(q), area(rect(b))))
    if not rows:
        print("맞는 요소가 없습니다. overlay 로 그림을 보고 글자를 바꿔 찾습니다.")
    for b in rows[: a.n]:
        print(f"{fmt(grow(rect(b), a.pad, W, H))}   {b['k']:<14} 「{b['t'][:40]}」{'  (가려짐)' if b.get('hid') else ''}")


def cmd_at(a):
    png = Path(a.png)
    d = load(png)
    if not d:
        raise SystemExit(f"{sidecar(png)} 가 없습니다.")
    s, hit, how = match(parse_rect(a.rect), d["boxes"], a.pad)
    print(f"맞음 점수 {s:.2f} ({how}) — " + " / ".join(f"「{b['t'][:24]}」" for b in hit[:5]))


def cmd_overlay(a):
    from PIL import Image, ImageDraw
    png = Path(a.png)
    d = load(png)
    if not d:
        raise SystemExit(f"{sidecar(png)} 가 없습니다.")
    im = Image.open(png).convert("RGB")
    dr = ImageDraw.Draw(im)
    for i, b in enumerate(d["boxes"]):
        if b.get("hid"):
            continue
        x, y, w, h = rect(b)
        dr.rectangle([x, y, x + w, y + h], outline=(0, 160, 255), width=1)
        dr.text((x + 1, y + 1), str(i), fill=(0, 90, 200))
    out = Path(a.out) if a.out else png.with_name(png.stem + ".overlay.png")
    im.save(out)
    print(out)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    p = sp.add_parser("keep"); p.add_argument("dest"); p.set_defaults(f=cmd_keep)
    p = sp.add_parser("copy"); p.add_argument("src"); p.add_argument("dest"); p.set_defaults(f=cmd_copy)
    p = sp.add_parser("redact"); p.add_argument("png"); p.add_argument("rects", nargs="+"); p.set_defaults(f=cmd_redact)
    p = sp.add_parser("find"); p.add_argument("png"); p.add_argument("text", nargs="+")
    p.add_argument("--pad", type=int, default=4); p.add_argument("-n", type=int, default=8); p.set_defaults(f=cmd_find)
    p = sp.add_parser("at"); p.add_argument("png"); p.add_argument("rect"); p.add_argument("--pad", type=int, default=4); p.set_defaults(f=cmd_at)
    p = sp.add_parser("overlay"); p.add_argument("png"); p.add_argument("--out"); p.set_defaults(f=cmd_overlay)
    a = ap.parse_args()
    a.f(a)


if __name__ == "__main__":
    sys.exit(main())
