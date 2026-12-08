// 실증 스크린샷 + 화면 요소 좌표를 한 번에 남긴다(2026-12-08, 장면 판면 짝표용).
//
// 쓰는 법(verify-operator): Playwright MCP `browser_run_code_unsafe` 에 filename 으로 이 파일을 준다.
//   filename: "manual/verify/env/shot.js"      ← 저장소 최상위 기준
// 결과: manual/verify/runs/_shot/shot.png (창 크기 그대로, css 배율)
//       manual/verify/runs/_shot/shot.boxes.json (같은 순간의 화면 요소 좌표, 원본 픽셀 = css 픽셀)
// 그다음 바로 `python3 manual/tools/boxes.py keep manual/verify/runs/{run}/{unit}/{nn}-{role}-{이름}` 으로 제 이름을 준다.
//
// 화면을 바꾸지 않는다: 좌표를 재고(읽기만) 찍은 뒤, 좌표 파일은 내려받기로 저장한다.
// 내려받기 링크는 화면 맨 끝에 잠깐 붙였다 떼며, 클릭이 앱으로 번지지 않게 막는다(바깥 클릭으로 닫히는 메뉴 보호).
// 비밀번호 칸의 값은 적지 않는다.
async (page) => {
  const OUT = 'manual/verify/runs/_shot/shot';
  const data = await page.evaluate(() => {
    const W = innerWidth, H = innerHeight, out = [], seen = new Set();
    const SEL = 'button,a[href],input,textarea,select,label,th,h1,h2,h3,h4,h5,h6,' +
      '[role=button],[role=tab],[role=menuitem],[role=checkbox],[role=radio],[role=switch],[role=option],' +
      '[role=columnheader],[role=row],[role=treeitem],[role=dialog],[role=alert],[role=status],[aria-label],[placeholder]';
    const shown = el => { const cs = getComputedStyle(el); return cs.visibility !== 'hidden' && cs.display !== 'none' && +cs.opacity > 0.05; };
    const add = (el, t, k) => {
      const r = el.getBoundingClientRect();
      const x = Math.max(0, r.left), y = Math.max(0, r.top), x2 = Math.min(W, r.right), y2 = Math.min(H, r.bottom);
      if (x2 - x < 2 || y2 - y < 2 || !shown(el)) return;
      const top = document.elementFromPoint((x + x2) / 2, (y + y2) / 2);
      const hid = top && !(el === top || el.contains(top) || top.contains(el));
      const b = {t: (t || '').replace(/\s+/g, ' ').trim().slice(0, 80), k,
                 x: Math.round(x), y: Math.round(y), w: Math.round(x2 - x), h: Math.round(y2 - y)};
      const key = [b.x, b.y, b.w, b.h, b.t].join('|');
      if (seen.has(key)) return;
      seen.add(key);
      if (hid) b.hid = 1;   // 가운데가 다른 것(창·덮개)에 가려진 요소
      out.push(b);
    };
    document.querySelectorAll(SEL).forEach(el => {
      const tag = el.tagName.toLowerCase();
      let t;
      if (tag === 'input' || tag === 'textarea') {
        t = el.type === 'password' ? (el.getAttribute('aria-label') || el.placeholder || '')
                                   : (el.value || el.placeholder || el.getAttribute('aria-label') || '');
      } else if (tag === 'select') {
        t = (el.selectedOptions[0] && el.selectedOptions[0].textContent) || '';
      } else {
        t = el.innerText || el.getAttribute('aria-label') || el.title || '';
      }
      add(el, t, el.getAttribute('role') || (tag === 'input' ? 'input:' + (el.type || 'text') : tag));
    });
    // 글자를 직접 품은 요소(표 칸·안내 문구·알림 등)
    const tw = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    const parents = new Set();
    let n;
    while ((n = tw.nextNode())) if (n.textContent.trim()) parents.add(n.parentElement);
    parents.forEach(el => {
      if (!el || el.closest('script,style,noscript')) return;
      const t = el.innerText;
      if (t && t.length <= 80) add(el, t, 'text');
    });
    return {v: 1, viewport: {w: W, h: H}, boxes: out};
  });
  await page.screenshot({path: OUT + '.png', scale: 'css'});
  const json = JSON.stringify(data);
  const [dl] = await Promise.all([
    page.waitForEvent('download'),
    page.evaluate(j => {
      const a = document.createElement('a');
      a.href = URL.createObjectURL(new Blob([j], {type: 'application/json'}));
      a.download = 'shot.boxes.json';
      a.style.display = 'none';
      a.addEventListener('click', e => e.stopPropagation());
      document.documentElement.appendChild(a);
      a.click();
      setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 0);
    }, json),
  ]);
  await dl.saveAs(OUT + '.boxes.json');
  return `찍음 ${OUT}.png (${data.viewport.w}×${data.viewport.h}) · 좌표 ${data.boxes.length}개 → 이제 boxes.py keep 으로 이름을 준다`;
}
