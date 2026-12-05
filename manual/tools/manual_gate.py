#!/usr/bin/env python3
"""OMF-MES 사용자 매뉴얼 검사 게이트.

HTML 원고를 A4 PDF 로 뽑아 아래 규칙을 검사한다. 하나라도 어기면 종료 코드 1.

  G1 쪽 크기      모든 쪽이 A4
  G2 잘림         끊기면 안 되는 요소(인쇄 CSS 의 break-inside:avoid)가 두 쪽에 걸치지 않는다
  G3 외톨이 제목   제목(h2~h5)이 쪽 끝에 홀로 남지 않는다
  G4 앞붙이       표지·비밀문서 표기·목차가 이 순서로 각각 한 쪽, 그 뒤 용어 정리·기호 정리
  G5 빈 쪽        마지막 쪽이 아닌데 절반 넘게 빈 쪽이 없다(data-gate-sparse-ok 로 사유를 적은 곳은 예외)
  G6 목차 쪽 번호  목차의 쪽 번호가 실제 쪽과 같다(--fix-toc 로 고친다)
  G7 글자 크기     인쇄 글자가 min_font_pt 보다 작지 않다
  G8 기호 정리     문서에 쓴 그림 표시·글자 기호가 모두 「기호 정리」에 있다
  G9 비밀 표기     한국어·영어·베트남어 비밀문서·무단 변경 금지 문구가 모두 있다
  G10 화면 코드    본문에 화면 코드(W-CO-02 꼴)를 적지 않는다
  G11 글꼴        PDF 글꼴이 모두 내장됐다
  G12 회사명      한국어는 「크레플 (주)」, 영어·외국어는 「CREFLE inc.」(gate_config.json company)

사용:
  python3 manual/tools/manual_gate.py manual/overview-final.html
  python3 manual/tools/manual_gate.py manual/overview-final.html --fix-toc
  python3 manual/tools/manual_gate.py manual/overview-final.html --out manual/overview-final-a4.pdf

--out 은 검사를 모두 통과했을 때만 PDF 를 쓴다. 검사 결과는 manual/_gate/ 에 남는다.
"""
from __future__ import annotations

import argparse
import html as htmllib
import json
import re
import shutil
import subprocess
import sys
import tempfile
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
MM = 72 / 25.4

INSTRUMENT_JS = r"""
(function(){
  const CFG = __CFG__;
  const out = {keep:[], heads:[], toc:[], sparse:[], ids:{}, symbols:{used:{}, indexed:[], chars:{}, svg:{}}, notice:{}, order:[]};
  let n = 0;
  const mk = (el, kind) => {
    const id = ++n;
    const sp = document.createElement('span');
    sp.textContent = 'ZZG' + id + kind;
    sp.setAttribute('data-gate-marker', '');
    sp.style.cssText = 'position:absolute;left:0;' + (kind === 'S' ? 'top:3px;' : 'bottom:1px;') +
      'font:2px/1 sans-serif;color:#fff;white-space:nowrap;pointer-events:none;margin:0;padding:0;border:0;background:none;width:auto;height:auto';
    if (getComputedStyle(el).position === 'static') el.style.position = 'relative';
    el.appendChild(sp);
    return id;
  };
  const desc = el => {
    const t = (el.innerText || el.textContent || '').replace(/ZZG\d+[SE]/g, '').replace(/\s+/g, ' ').trim();
    return t.slice(0, 40);
  };
  // 1) 인쇄 CSS 에서 break-inside:avoid 인 선택자를 모은다
  const sels = new Set();
  const walk = (rules, inPrint) => {
    for (const r of rules) {
      if (r.type === CSSRule.MEDIA_RULE) { walk(r.cssRules, inPrint || /print/.test(r.media.mediaText)); continue; }
      if (r.type === CSSRule.STYLE_RULE && r.style && r.style.getPropertyValue('break-inside') === 'avoid') {
        r.selectorText.split(',').forEach(s => sels.add(s.trim()));
      }
    }
  };
  for (const ss of document.styleSheets) { try { walk(ss.cssRules, false); } catch(e) {} }
  const keepEls = new Map();
  sels.forEach(sel => { let list = []; try { list = document.querySelectorAll(sel); } catch(e) {} list.forEach(el => { if (!keepEls.has(el)) keepEls.set(el, sel); }); });
  // 2) 제목과 그 다음 요소
  const heads = [...document.querySelectorAll('main h2, main h3, main h4, main h5, section h2, section h3')];
  // 3) 목차 대상, 쪽 단위 요소, 빈 쪽 허용
  const tocLinks = [...document.querySelectorAll('[data-toc]')];
  const ids = new Set([...CFG.single_pages, ...CFG.required_order, ...tocLinks.map(a => a.getAttribute('data-toc'))]);
  // 표식 심기 전에 기호·문자 분석(표식 글자가 섞이지 않게)
  const symRoot = document.getElementById('symbols');
  const inSym = el => symRoot && symRoot.contains(el);
  for (const [key, d] of Object.entries(CFG.symbols)) {
    if (d.selector) {
      let c = 0; document.querySelectorAll(d.selector).forEach(el => { if (!inSym(el)) c++; });
      out.symbols.used[key] = c;
    }
  }
  if (symRoot) symRoot.querySelectorAll('[data-sym]').forEach(el => out.symbols.indexed.push(el.getAttribute('data-sym')));
  const tw = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  let node;
  while ((node = tw.nextNode())) {
    const p = node.parentElement;
    if (!p || inSym(p) || p.closest('script,style')) continue;
    for (const ch of node.data) out.symbols.chars[ch] = (out.symbols.chars[ch] || 0) + 1;
  }
  document.querySelectorAll('use').forEach(u => { if (inSym(u)) return; const h = u.getAttribute('href') || u.getAttribute('xlink:href') || ''; out.symbols.svg[h] = (out.symbols.svg[h] || 0) + 1; });
  // 비밀 표기
  for (const lang of CFG.notice_langs) {
    const box = document.querySelector('#notice [data-notice="' + lang + '"]');
    out.notice[lang] = {};
    for (const role of CFG.notice_roles) {
      const el = box && box.querySelector('[data-role="' + role + '"]');
      out.notice[lang][role] = el ? el.textContent.trim().length : 0;
    }
    out.notice[lang].lang_attr = !!(box && box.getAttribute('lang') === lang);
  }
  // 차례
  const want = CFG.required_order.map(id => document.getElementById(id));
  out.order = want.map((el, i) => el ? [...document.querySelectorAll('[id]')].indexOf(el) : -1);
  // 표식 심기
  keepEls.forEach((sel, el) => out.keep.push({sel, text: desc(el), s: mk(el, 'S'), e: mk(el, 'E')}));
  heads.forEach(h => {
    let nx = h.nextElementSibling, host = h;
    while (!nx && host.parentElement) { host = host.parentElement; nx = host.nextElementSibling; }
    if (!nx) return;
    out.heads.push({text: desc(h), e: mk(h, 'E'), next: mk(nx, 'S'), nextText: desc(nx)});
  });
  ids.forEach(id => { const el = document.getElementById(id); if (el) out.ids[id] = {s: mk(el, 'S'), e: mk(el, 'E')}; });
  tocLinks.forEach(a => { const pg = a.querySelector('.pg'); out.toc.push({target: a.getAttribute('data-toc'), shown: pg ? pg.textContent.trim() : ''}); });
  document.querySelectorAll('[data-gate-sparse-ok]').forEach(el => out.sparse.push({why: el.getAttribute('data-gate-sparse-ok'), e: mk(el, 'E')}));
  // 인쇄 글자 크기: 분석용 실행(#gate-dom)에서만 인쇄 CSS 를 화면에 켜고 잰다
  out.small = [];
  if (location.hash === '#gate-dom') {
    const flip = rules => { for (const r of rules) { if (r.type === CSSRule.MEDIA_RULE) {
      const t = r.media.mediaText;
      if (/print/.test(t)) r.media.mediaText = 'all'; else if (/screen/.test(t)) r.media.mediaText = 'not all';
      flip(r.cssRules); } } };
    for (const ss of document.styleSheets) { try { flip(ss.cssRules); } catch(e) {} }
    const seen = new Set();
    const tw2 = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    let t2;
    while ((t2 = tw2.nextNode())) {
      const p = t2.parentElement;
      if (!p || !t2.data.trim() || p.closest('script,style,[data-gate-marker],[aria-hidden="true"]')) continue;
      if (!p.getClientRects().length) continue;
      const pt = parseFloat(getComputedStyle(p).fontSize) * 0.75;
      if (pt < CFG.min_font_pt && !seen.has(p)) {
        seen.add(p);
        const sec = p.closest('[id]');
        out.small.push({pt: Math.round(pt * 10) / 10, text: t2.data.trim().slice(0, 24), where: sec ? sec.id : ''});
      }
    }
  }
  const res = document.createElement('script');
  res.type = 'application/json'; res.id = '__gate_result';
  res.textContent = JSON.stringify(out);
  document.body.appendChild(res);
})();
"""


def run(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, **kw)


def chrome_pdf(cfg, src: Path, pdf: Path):
    r = run([cfg["chrome"], "--headless=new", "--disable-gpu", "--no-pdf-header-footer",
             "--virtual-time-budget=10000", f"--print-to-pdf={pdf}", src.as_uri()])
    if not pdf.exists():
        sys.exit(f"크롬 PDF 출력 실패: {r.stderr[-400:]}")


def chrome_dom(cfg, src: Path) -> str:
    # 창 폭 = A4 인쇄 폭(210mm − 좌우 여백 24mm ≈ 703px). 인쇄 CSS 를 켜고 글자 크기를 잰다.
    r = run([cfg["chrome"], "--headless=new", "--disable-gpu", "--virtual-time-budget=10000",
             "--window-size=703,1000", "--dump-dom", src.as_uri() + "#gate-dom"])
    return r.stdout


def pdf_words(pdf: Path):
    """쪽마다 (폭, 높이, [(x0,y0,x1,y1,글자)]) 를 돌려준다."""
    r = run(["pdftotext", "-bbox", str(pdf), "-"])
    pages = []
    for m in re.finditer(r'<page width="([\d.]+)" height="([\d.]+)">(.*?)</page>', r.stdout, re.S):
        words = [(float(a), float(b), float(c), float(d), htmllib.unescape(t)) for a, b, c, d, t in
                 re.findall(r'<word xMin="([\d.]+)" yMin="([\d.]+)" xMax="([\d.]+)" yMax="([\d.]+)">(.*?)</word>', m.group(3))]
        pages.append((float(m.group(1)), float(m.group(2)), words))
    return pages


def visible_text(src_html: str) -> str:
    t = re.sub(r"<(script|style)\b.*?</\1>", " ", src_html, flags=re.S | re.I)
    t = re.sub(r"<!--.*?-->", " ", t, flags=re.S)
    t = re.sub(r"<[^>]+>", " ", t)
    return htmllib.unescape(t)


def check(src: Path, cfg: dict, workdir: Path):
    fails, warns, infos = [], [], []
    src_html = src.read_text()

    # G10 화면 코드
    codes = sorted(set(re.findall(cfg["screen_code_pattern"], visible_text(src_html))))
    if codes:
        fails.append(("G10 화면 코드", f"본문에 화면 코드가 있습니다: {', '.join(codes)} — 매뉴얼 본문에는 화면 이름만 적습니다."))

    # G12 회사명
    co = cfg.get("company")
    if co:
        vt = visible_text(src_html)
        ko, fo = co["ko"], co["foreign"]
        ko_word, fo_word = ko.split()[0], fo.split()[0]
        bad_ko = len(re.findall(re.escape(ko_word), vt)) - vt.count(ko)
        bad_fo = len(re.findall(re.escape(fo_word), vt)) - vt.count(fo)
        if bad_ko > 0:
            fails.append(("G12 회사명", f"「{ko_word}」를 「{ko}」 없이 쓴 곳 {bad_ko}곳"))
        if bad_fo > 0:
            fails.append(("G12 회사명", f"「{fo_word}」를 「{fo}」 없이 쓴 곳 {bad_fo}곳"))
        for lang in cfg["notice_langs"]:
            m_ = re.search(r'data-notice="' + lang + r'"(.*?)</div>\s*(?=<div class="conf"|</div>)', src_html, re.S)
            want = ko if lang == "ko" else fo
            if m_ and want not in htmllib.unescape(m_.group(1)):
                fails.append(("G12 회사명", f"{lang} 비밀 문구에 「{want}」가 없습니다."))

    # 검사용 사본
    inst = workdir / "instrumented.html"
    js = INSTRUMENT_JS.replace("__CFG__", json.dumps(cfg, ensure_ascii=False))
    body_end = src_html.rfind("</body>")
    if body_end < 0:
        sys.exit("</body> 를 찾지 못했습니다.")
    inst.write_text(src_html[:body_end] + "<script>" + js + "</script>\n" + src_html[body_end:])

    dom = chrome_dom(cfg, inst)
    m = re.search(r'<script type="application/json" id="__gate_result">(.*?)</script>', dom, re.S)
    if not m:
        sys.exit("검사용 사본에서 분석 결과를 읽지 못했습니다(크롬 --dump-dom).")
    info = json.loads(htmllib.unescape(m.group(1)) if "&quot;" in m.group(1) else m.group(1))

    inst_pdf, clean_pdf = workdir / "instrumented.pdf", workdir / "clean.pdf"
    chrome_pdf(cfg, inst, inst_pdf)
    chrome_pdf(cfg, src, clean_pdf)
    pages = pdf_words(inst_pdf)
    clean_pages = pdf_words(clean_pdf)
    npages = len(pages)
    if len(clean_pages) != npages:
        warns.append(("검사 정확도", f"검사용 사본({npages}쪽)과 실제 PDF({len(clean_pages)}쪽)의 쪽 수가 다릅니다. 표식이 배치를 바꿨을 수 있습니다."))

    where = {}  # 표식 번호+종류 → 쪽(1부터)
    text_words = defaultdict(list)
    for pi, (_, _, words) in enumerate(pages, 1):
        for w in words:
            found = re.findall(r"ZZG(\d+)([SE])", w[4])
            if found:
                for num, kind in found:
                    where[(int(num), kind)] = pi
                continue
            text_words[pi].append(w)
    pg = lambda num, kind: where.get((num, kind))

    # G1 쪽 크기
    pc = cfg["page"]
    bad = [str(i) for i, (w, h, _) in enumerate(pages, 1)
           if abs(w - pc["width_pt"]) > pc["tolerance_pt"] or abs(h - pc["height_pt"]) > pc["tolerance_pt"]]
    if bad:
        fails.append(("G1 쪽 크기", f"A4가 아닌 쪽: {', '.join(bad)}"))

    # G2 잘림
    for k in info["keep"]:
        a, b = pg(k["s"], "S"), pg(k["e"], "E")
        if a and b and a != b:
            fails.append(("G2 잘림", f"{a}→{b}쪽에 걸침: `{k['sel']}` 「{k['text']}」"))

    # G3 외톨이 제목
    for h in info["heads"]:
        a, b = pg(h["e"], "E"), pg(h["next"], "S")
        if a and b and a != b:
            fails.append(("G3 외톨이 제목", f"{a}쪽 끝에 제목만 남음: 「{h['text']}」 (이어지는 내용은 {b}쪽)"))

    # G4 앞붙이
    order = info["order"]
    missing = [cfg["required_order"][i] for i, v in enumerate(order) if v < 0]
    if missing:
        fails.append(("G4 앞붙이", f"없는 부분: {', '.join('#' + x for x in missing)}"))
    elif order != sorted(order):
        fails.append(("G4 앞붙이", "순서가 다릅니다. 기대: " + " → ".join("#" + x for x in cfg["required_order"])))
    expect_page = 1
    for pid in cfg["single_pages"]:
        d = info["ids"].get(pid)
        if not d:
            continue
        a, b = pg(d["s"], "S"), pg(d["e"], "E")
        if a != b:
            fails.append(("G4 앞붙이", f"#{pid} 가 한 쪽이 아닙니다({a}~{b}쪽)."))
        elif a != expect_page:
            fails.append(("G4 앞붙이", f"#{pid} 는 {expect_page}쪽이어야 하는데 {a}쪽입니다."))
        expect_page += 1

    # G5 빈 쪽
    front = {pg(info["ids"][p]["s"], "S") for p in cfg["single_pages"] if p in info["ids"]}
    sparse_ok = {}
    for s_ in info["sparse"]:
        p_ = pg(s_["e"], "E")
        if p_:
            sparse_ok[p_] = s_["why"]
    top = pc["margin_top_mm"] * MM
    for pi, (w, h, _) in enumerate(pages, 1):
        if pi == npages or pi in front:
            continue
        body_bottom = h - pc["margin_bottom_mm"] * MM
        ys = [y1 for (_, _, _, y1, _) in text_words[pi] if y1 < body_bottom - 2]
        fill = (max(ys) - top) / (body_bottom - top) if ys else 0
        if fill < cfg["sparse_min_fill"]:
            if pi in sparse_ok:
                infos.append(("G5 빈 쪽", f"{pi}쪽 {fill:.0%} 채움 — 허용: {sparse_ok[pi]}"))
            else:
                fails.append(("G5 빈 쪽", f"{pi}쪽이 {fill:.0%}만 채워졌습니다. 내용을 당기거나, 의도라면 그 쪽에서 끝나는 요소에 data-gate-sparse-ok=\"사유\"를 적습니다."))

    # G6 목차 쪽 번호
    toc_actual = {}
    for t in info["toc"]:
        d = info["ids"].get(t["target"])
        actual = pg(d["s"], "S") if d else None
        toc_actual[t["target"]] = actual
        if actual is None:
            fails.append(("G6 목차", f"목차 대상 #{t['target']} 를 찾지 못했습니다."))
        elif t["shown"] != str(actual):
            fails.append(("G6 목차", f"#{t['target']}: 목차 {t['shown'] or '(빈칸)'}쪽 ≠ 실제 {actual}쪽 (--fix-toc 로 고칩니다)"))

    # G7 글자 크기
    # 인쇄 CSS 를 켠 상태의 computed font-size 로 잰다(글꼴마다 다른 PDF 글자 상자 비율에 휘둘리지 않게).
    small = [f"#{s_['where']} 「{s_['text']}」 {s_['pt']}pt" for s_ in info.get("small", [])]
    if small:
        fails.append(("G7 글자 크기", f"인쇄 글자가 {cfg['min_font_pt']}pt 보다 작은 곳 {len(small)}개: " + "; ".join(small[:8])))

    # G8 기호 정리
    reg = cfg["symbols"]
    indexed = set(info["symbols"]["indexed"])
    used = {k for k, v in info["symbols"]["used"].items() if v}
    char_owner = {c: k for k, d in reg.items() for c in d.get("chars", "")}
    for c, cnt in info["symbols"]["chars"].items():
        if c.isspace() or c.isalpha() or c.isdecimal() and c.isascii() or c in cfg["basic_chars"]:
            continue
        if c in char_owner:
            used.add(char_owner[c])
        else:
            fails.append(("G8 기호 정리", f"등록 안 된 글자 기호 「{c}」(U+{ord(c):04X}) {cnt}번 — gate_config.json symbols 와 「기호 정리」에 더합니다."))
    known_svg = set()
    for k, d in reg.items():
        for sid in re.findall(r"#([\w-]+)", d.get("selector", "")):
            known_svg.add("#" + sid)
    for h_, cnt in info["symbols"]["svg"].items():
        if h_ not in known_svg:
            fails.append(("G8 기호 정리", f"등록 안 된 그림 기호 {h_} {cnt}번 — gate_config.json symbols 와 「기호 정리」에 더합니다."))
    for k in sorted(used - indexed):
        fails.append(("G8 기호 정리", f"문서에 쓴 기호 `{k}` 가 「기호 정리」에 없습니다(data-sym=\"{k}\")."))
    for k in sorted(indexed - set(reg)):
        fails.append(("G8 기호 정리", f"「기호 정리」의 `{k}` 가 gate_config.json 에 없습니다."))
    for k in sorted(indexed & set(reg) - used):
        warns.append(("G8 기호 정리", f"「기호 정리」의 `{k}` 를 본문에서 쓰지 않습니다. 지울지 확인하세요."))

    # G9 비밀 표기
    for lang, roles in info["notice"].items():
        if not roles.get("lang_attr"):
            fails.append(("G9 비밀 표기", f"{lang} 문구 상자에 lang=\"{lang}\" 가 없습니다."))
        for role in cfg["notice_roles"]:
            if roles.get(role, 0) < 20:
                fails.append(("G9 비밀 표기", f"{lang} 의 {role} 문구가 없거나 너무 짧습니다."))

    # G11 글꼴
    r = run(["pdffonts", str(clean_pdf)])
    lines = r.stdout.splitlines()[2:]
    not_emb = [ln.split()[0] for ln in lines if len(ln.split()) >= 5 and ln.split()[-5] == "no"]
    if not_emb:
        fails.append(("G11 글꼴", f"내장되지 않은 글꼴: {', '.join(not_emb)}"))

    # 참고: 갈 곳 없는 장 번호 링크(본문 장이 아직 없을 때)
    ids_in = set(re.findall(r'\bid="([^"]+)"', src_html))
    dangling = sorted({h for h in re.findall(r'href="#([^"]+)"', src_html) if h not in ids_in})
    if dangling:
        infos.append(("링크", f"이 문서 안에 대상이 없는 링크 {len(dangling)}종(본문 장이 합쳐지면 이어짐): {', '.join(dangling[:12])}{' …' if len(dangling) > 12 else ''}"))

    return dict(fails=fails, warns=warns, infos=infos, pages=npages, toc_actual=toc_actual, clean_pdf=clean_pdf)


def fix_toc(src: Path, toc_actual: dict) -> int:
    s = src.read_text()
    changed = 0
    for target, page in toc_actual.items():
        if page is None:
            continue
        pat = re.compile(r'(data-toc="' + re.escape(target) + r'"[^>]*>.*?<span class="pg">)([^<]*)(</span>)', re.S)
        s2, k = pat.subn(lambda m: m.group(1) + str(page) + m.group(3), s, count=1)
        if k and s2 != s:
            changed += 1
        s = s2
    src.write_text(s)
    return changed


def report(res, src: Path, outdir: Path):
    lines = [f"# 매뉴얼 검사 게이트 — {src.name}", "", f"- 쪽 수: {res['pages']}",
             f"- 결과: {'통과' if not res['fails'] else '실패 ' + str(len(res['fails'])) + '건'}", ""]
    for title, items in (("실패", res["fails"]), ("경고", res["warns"]), ("참고", res["infos"])):
        if items:
            lines.append(f"## {title}")
            lines += [f"- [{g}] {msg}" for g, msg in items]
            lines.append("")
    text = "\n".join(lines)
    outdir.mkdir(parents=True, exist_ok=True)
    (outdir / "report.md").write_text(text)
    (outdir / "report.json").write_text(json.dumps({k: v for k, v in res.items() if k != "clean_pdf"}, ensure_ascii=False, indent=1))
    print(text)


def main():
    ap = argparse.ArgumentParser(description="OMF-MES 매뉴얼 A4 PDF 검사 게이트")
    ap.add_argument("html", type=Path)
    ap.add_argument("--fix-toc", action="store_true", help="목차 쪽 번호를 실제 쪽으로 고친 뒤 다시 검사")
    ap.add_argument("--out", type=Path, help="통과했을 때만 이 경로에 PDF 를 쓴다")
    ap.add_argument("--config", type=Path, default=HERE / "gate_config.json")
    a = ap.parse_args()
    cfg = json.loads(a.config.read_text())
    for tool in ("pdftotext", "pdffonts"):
        if not shutil.which(tool):
            sys.exit(f"{tool} 가 없습니다(poppler). 설치 후 다시 실행하세요.")
    if not Path(cfg["chrome"]).exists():
        sys.exit(f"크롬을 찾지 못했습니다: {cfg['chrome']} — gate_config.json 의 chrome 을 고칩니다.")
    src = a.html.resolve()
    outdir = src.parent / "_gate"
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        res = check(src, cfg, td)
        rounds = 0
        while a.fix_toc and rounds < 3 and any(g == "G6 목차" for g, _ in res["fails"]):
            n = fix_toc(src, res["toc_actual"])
            print(f"목차 쪽 번호 {n}곳을 고쳤습니다. 다시 검사합니다.")
            res = check(src, cfg, td)
            rounds += 1
        report(res, src, outdir)
        if res["fails"]:
            if a.out:
                print(f"\n검사를 통과하지 못해 {a.out} 를 쓰지 않았습니다.")
            sys.exit(1)
        if a.out:
            shutil.copyfile(res["clean_pdf"], a.out)
            print(f"\nPDF: {a.out}")


if __name__ == "__main__":
    main()
