/* D 실험 화면 전용 그래프 (빛그래프 3번 '급등락 표시'를 매매 기록에 맞게 고친 것). glow-core.js 다음에 부른다.
   그리기만 한다. 숫자는 danta-d 갈래 days/날짜.json 의 fills(실제 체결 기록)에서 온다.
   - dpl    { trades: [{ day, sym, m, pl, pct, t }], times: 2 }      판 거래마다 쌓인 손익과 유난히 큰 거래
   - dtrips { sym, fills: [{ day, t, side, px, pct, pl, m }] }       한 종목을 사고판 자리 */
(function () {
  'use strict'; const { theme: T, u: U, add } = Glow;
  const usd = (v, d) => (v < 0 ? '-$' : '$') + U.fmt(Math.abs(v), d == null ? 2 : d), sg = (v, d) => (v > 0 ? '+' : '') + usd(v, d);
  const days = (g, list, X, p, y) => {   // 미국 날짜가 바뀌는 자리와 날짜 글씨
    let from = 0, right = -99; list.forEach((d, i) => {
      if (i < list.length - 1 && list[i + 1] === d) return;
      if (from) { g.c.fillStyle = T.grid; g.c.fillRect(Math.round(X(from - .5)), p.y, 1, y - 13 - p.y); }
      const s = right < 0 ? +d.slice(5, 7) + '/' + +d.slice(8) : '' + +d.slice(8), w = g.width(s), x = U.clamp(X((from + i) / 2), p.x + w / 2, p.r - w / 2); if (x - w / 2 > right + 4) { g.text(s, x, y, { align: 'center', halo: false }); right = x + w / 2; } from = i + 1;
    });
  };
  add('dpl', {
    name: '판 거래마다 쌓인 손익', height: w => w < 480 ? 400 : 430,
    compute(d) {
      const A = d.trades; U.need(Array.isArray(A) && A.length >= 5, '판 거래가 5건 이상 쌓이면 그려요.'); let c = 0; const cum = [0, ...A.map(a => c += a.pl)], k = d.times || 2, mid = U.quantile(A.map(a => Math.abs(a.pl)), .5);
      return { A, cum, k, mid, big: U.range(A.length).filter(i => Math.abs(A[i].pl) > k * mid), total: c };
    },
    stats: m => [{ label: '판 거래', value: m.A.length + '건' }, { label: '합계', value: sg(m.total) }],
    draw(g, m, w, h) {
      const n = m.A.length, h1 = Math.round(h * .62), sw = Math.round(w * .24), p = g.panel(0, 0, w - sw - 8, h1, '쌓인 손익', sg(m.total)), lo = U.minOf(m.cum), hi = U.maxOf(m.cum), tk = U.ticks(lo, hi, 4), gut = g.gutter(tk.map(t => usd(t, 0))), base = p.b - 16, q0 = { x: p.x + gut, w: p.w - gut, r: p.r, y: p.y };
      const X = U.scale(0, n, q0.x, p.r - 3), Y = U.scale(lo, hi, base - 24, p.y + 26), L = m.cum.map((v, i) => [X(i), Y(v)]);
      days(g, m.A.map(a => a.day), i => X(i + 1), q0, p.b); for (const t of tk) g.tick(q0, Y(t), usd(t, 0)); g.line([[q0.x, Y(0)], [p.r, Y(0)]], T.dim, 1, .7);
      g.area(L, base, T.sky, .26); g.line(L, T.ink, 1.8); for (const i of m.big) g.glow([L[i], L[i + 1]], T.gold, 2.4, 1.4);
      const put = []; for (const i of m.big.slice().sort((a, b) => Math.abs(m.A[b].pl) - Math.abs(m.A[a].pl)).slice(0, w > 480 ? 4 : 3)) { const a = m.A[i], up = a.pl > 0, [x, y0] = L[i + 1]; let y = y0 + (up ? -17 : 17); for (const e of put) if (Math.abs(e[0] - x) < 90 && Math.abs(e[1] - y) < 23) y = e[1] + (up ? -23 : 23); y = U.clamp(y, p.y + 10, base - 11); put.push([x, y]); g.tag(`${a.sym} ${sg(a.pl, 0)}`, x, y, up ? T.up : T.down, q0.x, p.r); }
      const v = g.panel(w - sw, 0, sw, h1, '거래 분포'), mx = U.maxOf(m.A.map(a => Math.abs(a.pl))) * 1.02, B = 21, bins = new Array(B).fill(0), bh = v.h / B, YB = U.scale(-mx, mx, v.b, v.y); m.A.forEach(a => bins[U.clamp(Math.floor((a.pl + mx) / (2 * mx) * B), 0, B - 1)]++); const top = U.maxOf(bins);
      bins.forEach((c, i) => { if (c) { const a = (i + .5) / B * 2 * mx - mx; g.rect(v.x, YB(a) - bh / 2 + .75, c / top * v.w * .94, bh - 1.5, Math.abs(a) < mx / B ? T.dim : a > 0 ? T.up : T.down, .75, [0, 2, 2, 0]); } }); g.line([[v.x, YB(0)], [v.r, YB(0)]], T.dim, 1, .7);
      const D = U.range(61).map(i => { const a = -mx + 2 * mx * i / 60, s = mx / 9; return [v.x + U.sum(m.A.map(q => Math.exp(-(((a - q.pl) / s) ** 2) / 2))) / s / 2.5066 * 2 * mx / B / top * v.w * .94, YB(a)]; }); g.glow(D, T.gold, 1.5);
      const q = g.panel(0, h1 + 8, w, h - h1 - 8, '거래 하나하나', `점선: 보통 거래의 ${m.k}배`), XX = U.scale(-.5, n - .5, q.x, q.r), YY = U.scale(-mx, mx, q.b, q.y), bw = Math.max(1.5, Math.min(18, q.w / n - 2)); g.line([[q.x, YY(0)], [q.r, YY(0)]], T.dim, 1, .6);
      m.A.forEach((a, i) => g.rect(XX(i) - bw / 2, YY(0), bw, YY(a.pl) - YY(0), a.pl > 0 ? T.up : T.down, m.big.includes(i) ? 1 : .6)); for (const s of [1, -1]) g.limitY(q, YY(s * m.k * m.mid));
      return { flows: [{ pts: L, color: T.sky, speed: .1, size: 13 }, { pts: D, color: T.gold, speed: .16, size: 9 }], pulses: [{ x: L[n][0], y: L[n][1], color: T.gold }],
        probe(x, y) { const low = y > h1; if (!low && x > p.r + 6) return null; const i = U.clamp(Math.round(low ? (x - q.x) / q.w * n - .5 : (x - q0.x) / (p.r - 3 - q0.x) * n - 1), 0, n - 1), a = m.A[i]; return { x: low ? XX(i) : X(i + 1), line: low ? [q.y, q.b] : [p.y, base], dots: low ? [] : [L[i + 1]], title: `${i + 1}번째 · ${a.sym} · ${a.m}`, rows: [['이 거래', sg(a.pl), a.pl > 0 ? T.up : T.down], ['수익률', U.signed(a.pct) + '%', T.dim], ['여기까지', sg(m.cum[i + 1]), T.white]] }; } };
    }
  });
  add('dtrips', {
    name: '사고판 자리', height: w => w < 480 ? 250 : 280,
    compute(d) { U.need(Array.isArray(d.fills) && d.fills.length, '이 종목은 체결 기록이 없어요.'); return { sym: d.sym, F: d.fills, last: d.last || null }; },
    stats: m => [{ label: '체결', value: m.F.length + '건' }],
    draw(g, m, w, h) {
      const n = m.F.length, sells = m.F.filter(f => f.side === 'sell'), p = g.panel(0, 0, w, h, `${m.sym} 체결 가격`, `삼 ${n - sells.length} · 팜 ${sells.length}`), P = m.F.map(f => f.px), a = U.minOf(P), b = U.maxOf(P), room = (b - a || a * .02) * .02, tk = U.ticks(a - room, b + room, 4), dg = b < 20 ? 2 : b < 200 ? 1 : 0, gut = g.gutter(tk.map(t => usd(t, dg))), q0 = { x: p.x + gut, w: p.w - gut, r: p.r, y: p.y }, base = p.b - 16, X = n > 1 ? U.scale(-.35, n - .65, q0.x, p.r) : () => (q0.x + p.r) / 2, Y = U.scale(a - room, b + room, base - 26, p.y + 28), flows = [];
      days(g, m.F.map(f => f.day), X, q0, p.b); for (const t of tk) g.tick(q0, Y(t), usd(t, dg));
      let open = [], edge = [-99, 0]; m.F.forEach((f, i) => { if (f.side === 'buy') return open.push(i); const c = f.pl > 0 ? T.up : T.down; for (const o of open) { const l = [[X(o), Y(m.F[o].px)], [X(i), Y(f.px)]]; g.glow(l, c, 2.2, 1.1); flows.push({ pts: l, color: c, speed: .3, size: 11 }); } const more = m.F[i + 1]; if (!(more && more.side === 'sell' && more.day === f.day)) open = []; });
      m.F.forEach((f, i) => { const x = X(i), y = Y(f.px), up = f.side === 'buy', s = 5.5, c = g.c; g.dot(x, y, 3.4, up ? T.gold : f.pl > 0 ? T.up : T.down); g.path(up ? [[x - s, y + 17], [x + s, y + 17], [x, y + 8]] : [[x - s, y - 17], [x + s, y - 17], [x, y - 8]], true); c.fillStyle = up ? T.gold : T.ink; c.fill(); if (!up) { const t = U.signed(f.pct, 1) + '%', tw = g.width(t), tx = U.clamp(x, q0.x + tw / 2, p.r - tw / 2); let ty = y - 21; if (tx - tw / 2 < edge[0] && Math.abs(ty - edge[1]) < 14) ty = edge[1] - 15; edge = [tx + tw / 2, ty]; g.text(t, tx, ty, { align: 'center', color: T.ink, weight: 600 }); } });
      return { flows, pulses: [], probe(x) { let i = 0; m.F.forEach((_, k) => { if (Math.abs(X(k) - x) < Math.abs(X(i) - x)) i = k; }); const f = m.F[i], buy = f.side === 'buy'; return { x: X(i), dots: [[X(i), Y(f.px)]], title: `${f.t.slice(0, 11)} · ${f.m}`, rows: [[buy ? '산 값' : '판 값', usd(f.px), buy ? T.gold : T.ink], ...(buy ? [] : [['결과', `${sg(f.pl)} (${U.signed(f.pct)}%)`, f.pl > 0 ? T.up : T.down]]), ['수량', f.qty + '주', T.dim]] }; } };
    }
  });
})();
