/* 빛그래프 공통 부품 (glow-core.js)
   모든 그래프가 함께 쓰는 파일이다. 이 파일을 먼저 부르고, 쓰고 싶은 그래프 파일만 이어서 부른다.
     <div id="g1"></div>
     <script src="glow-core.js"></script>
     <script src="graphs/01-fan.js"></script>
     <script>Glow.draw('fan', '#g1', { values: [101, 103, 102, 106] })</script>
   바깥 라이브러리와 인터넷이 필요 없다. (6번 3D 곡면만 three.js를 쓸 수 있고, 없으면 평면 그림으로 바뀐다) */
(function (root) {
  'use strict';

  /* ---------- 색과 글꼴: 여기만 바꾸면 모든 그래프가 함께 바뀐다 ---------- */
  const theme = {
    bg: '#080b10', panel: '#0d1219', ink: '#eaf0f6', dim: '#9aa8b8', grid: '#1d2631',
    sky: '#35c3ff', mint: '#1fd8a0', gold: '#ffc52e', red: '#ff4a5f', blue: '#4a8dff', white: '#ffffff',
    groups: ['#1ea7e6', '#12b886', '#cc9000', '#d95fb8', '#8b7bf0', '#e0663f'],
    up: '#1fd8a0', down: '#ff4a5f',
    font: '"IBM Plex Sans KR","Noto Sans KR","Apple SD Gothic Neo",sans-serif',
    size: 12
  };

  /* ---------- 작은 도구 ---------- */
  const clamp = (v, a, b) => v < a ? a : v > b ? b : v;
  const lerp = (a, b, t) => a + (b - a) * t;
  const scale = (a, b, c, d) => { const k = (d - c) / ((b - a) || 1); return v => c + (v - a) * k; };
  const range = n => Array.from({ length: n }, (_, i) => i);
  const sum = a => { let s = 0; for (const v of a) s += v; return s; };
  const mean = a => sum(a) / (a.length || 1);
  const sd = a => { const m = mean(a); return Math.sqrt(sum(a.map(v => (v - m) ** 2)) / (a.length || 1)); };
  const minOf = a => { let m = Infinity; for (const v of a) if (v < m) m = v; return m; };
  const maxOf = a => { let m = -Infinity; for (const v of a) if (v > m) m = v; return m; };
  const quantile = (a, q) => { const s = Array.from(a).sort((x, y) => x - y), p = (s.length - 1) * q, i = Math.floor(p); return lerp(s[i], s[Math.min(i + 1, s.length - 1)], p - i); };
  const rgb = h => [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16));
  const rgba = (h, a) => { const c = rgb(h); return `rgba(${c[0]},${c[1]},${c[2]},${a})`; };
  const mix = (stops, t) => {            // 색 띠: stops = [색, 색, ...], t = 0~1
    t = clamp(t, 0, 1) * (stops.length - 1);
    const i = Math.min(Math.floor(t), stops.length - 2), a = rgb(stops[i]), b = rgb(stops[i + 1]), f = t - i;
    return a.map((v, k) => Math.round(lerp(v, b[k], f)));
  };
  const css = c => `rgb(${c[0]},${c[1]},${c[2]})`;
  const fmt = (v, d) => {
    if (v == null || !isFinite(v)) return '-';
    if (d == null) { const a = Math.abs(v); d = a >= 1000 ? 0 : a >= 10 ? 1 : 2; }
    return v.toLocaleString('ko-KR', { minimumFractionDigits: d, maximumFractionDigits: d });
  };
  const pct = (v, d) => fmt(v * 100, d == null ? (Math.abs(v) < .1 ? 1 : 0) : d) + '%';
  const signed = (v, d) => (v > 0 ? '+' : '') + fmt(v, d);
  const ticks = (a, b, n) => {
    const raw = (b - a) / n || 1, p = 10 ** Math.floor(Math.log10(raw)), m = raw / p;
    const s = (m < 1.5 ? 1 : m < 3.5 ? 2 : m < 7.5 ? 5 : 10) * p, out = [];
    for (let v = Math.ceil(a / s) * s; v <= b + s * 1e-9; v += s) out.push(+v.toFixed(10));
    return out;
  };
  const rng = seed => () => { seed = seed + 0x6D2B79F5 | 0; let t = Math.imul(seed ^ seed >>> 15, 1 | seed); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; };
  const gauss = r => { let u = 0; while (!u) u = r(); return Math.sqrt(-2 * Math.log(u)) * Math.cos(2 * Math.PI * r()); };

  /* ---------- 계산 도구 ---------- */
  const chol = A => {
    const n = A.length, L = A.map(() => new Float64Array(n));
    for (let i = 0; i < n; i++) for (let j = 0; j <= i; j++) {
      let s = A[i][j]; const a = L[i], b = L[j];
      for (let k = 0; k < j; k++) s -= a[k] * b[k];
      if (i === j) { if (s <= 0) return null; a[i] = Math.sqrt(s); } else a[j] = s / b[j];
    }
    return L;
  };
  const solveL = (L, b) => { const n = L.length, x = new Float64Array(n); for (let i = 0; i < n; i++) { let s = b[i]; for (let k = 0; k < i; k++) s -= L[i][k] * x[k]; x[i] = s / L[i][i]; } return x; };
  const solveLT = (L, b) => { const n = L.length, x = new Float64Array(n); for (let i = n - 1; i >= 0; i--) { let s = b[i]; for (let k = i + 1; k < n; k++) s -= L[k][i] * x[k]; x[i] = s / L[i][i]; } return x; };
  const cov = series => {
    const z = series.map(s => { const m = mean(s); return Float64Array.from(s, v => v - m); }), T = z[0].length;
    return z.map(a => z.map(b => { let s = 0; for (let t = 0; t < T; t++) s += a[t] * b[t]; return s / T; }));
  };
  const corr = series => { const C = cov(series), d = C.map((r, i) => Math.sqrt(r[i]) || 1); return C.map((r, i) => r.map((v, j) => v / d[i] / d[j])); };
  const eig = M => {                     // 대칭 행렬의 고유값과 고유벡터 (야코비 방법)
    const n = M.length, A = M.map(r => Float64Array.from(r)), V = range(n).map(i => { const r = new Float64Array(n); r[i] = 1; return r; });
    for (let sweep = 0; sweep < 40; sweep++) {
      let off = 0; for (let i = 0; i < n; i++) for (let j = i + 1; j < n; j++) off += A[i][j] ** 2;
      if (off < 1e-14) break;
      for (let p = 0; p < n; p++) for (let q = p + 1; q < n; q++) {
        if (Math.abs(A[p][q]) < 1e-15) continue;
        const th = (A[q][q] - A[p][p]) / (2 * A[p][q]), t = (th >= 0 ? 1 : -1) / (Math.abs(th) + Math.sqrt(th * th + 1)), c = 1 / Math.sqrt(t * t + 1), s = t * c;
        for (let k = 0; k < n; k++) { const a = A[k][p], b = A[k][q]; A[k][p] = c * a - s * b; A[k][q] = s * a + c * b; }
        for (let k = 0; k < n; k++) { const a = A[p][k], b = A[q][k]; A[p][k] = c * a - s * b; A[q][k] = s * a + c * b; }
        for (let k = 0; k < n; k++) { const a = V[k][p], b = V[k][q]; V[k][p] = c * a - s * b; V[k][q] = s * a + c * b; }
      }
    }
    return range(n).map(i => ({ value: A[i][i], vector: V.map(r => r[i]) })).sort((a, b) => b.value - a.value);
  };
  /* 비슷한 것끼리 묶는 나무 (평균 연결). series가 닮을수록 먼저 묶인다 */
  const cluster = C => {
    const n = C.length, dist = C.map(r => r.map(v => Math.sqrt(Math.max(0, (1 - v) / 2))));
    let nodes = range(n).map(i => ({ leaf: i, items: [i], h: 0 }));
    if (n === 1) return nodes[0];
    while (nodes.length > 1) {
      let best = Infinity, a = 0, b = 1;
      for (let i = 0; i < nodes.length; i++) for (let j = i + 1; j < nodes.length; j++) {
        let s = 0; for (const p of nodes[i].items) for (const q of nodes[j].items) s += dist[p][q];
        s /= nodes[i].items.length * nodes[j].items.length;
        if (s < best) { best = s; a = i; b = j; }
      }
      const l = nodes[a], r = nodes[b];
      nodes = nodes.filter((_, i) => i !== a && i !== b);
      nodes.push({ l, r, items: l.items.concat(r.items), h: Math.max(best, l.h, r.h) });
    }
    return nodes[0];
  };
  const lgamma = x => { const g = [76.18009172947146, -86.50532032941677, 24.01409824083091, -1.231739572450155, .001208650973866179, -.000005395239384953]; let y = x, t = x + 5.5; t -= (x + .5) * Math.log(t); let s = 1.000000000190015; for (const c of g) s += c / ++y; return -t + Math.log(2.5066282746310005 * s / x); };
  const contour = (Z, level) => {        // 등고선 조각들. 좌표는 칸 번호
    const out = [], H = Z.length, W = Z[0].length;
    for (let y = 0; y < H - 1; y++) for (let x = 0; x < W - 1; x++) {
      const a = Z[y][x], b = Z[y][x + 1], c = Z[y + 1][x + 1], d = Z[y + 1][x], p = [];
      const cut = (u, v, x0, y0, x1, y1) => { if ((u > level) !== (v > level)) { const t = (level - u) / (v - u); p.push([lerp(x0, x1, t), lerp(y0, y1, t)]); } };
      cut(a, b, x, y, x + 1, y); cut(b, c, x + 1, y, x + 1, y + 1); cut(d, c, x, y + 1, x + 1, y + 1); cut(a, d, x, y, x, y + 1);
      for (let i = 0; i + 1 < p.length; i += 2) out.push([p[i], p[i + 1]]);
    }
    return out;
  };

  /* ---------- 그리는 도구 ---------- */
  class Pen {
    constructor(ctx, mini) { this.c = ctx; this.mini = mini; }
    path(pts, close) { const c = this.c; c.beginPath(); pts.forEach((p, i) => i ? c.lineTo(p[0], p[1]) : c.moveTo(p[0], p[1])); if (close) c.closePath(); }
    line(pts, color, w = 2, alpha = 1, dash) { const c = this.c; c.save(); this.path(pts); c.strokeStyle = rgba(color, alpha); c.lineWidth = w; c.lineJoin = c.lineCap = 'round'; if (dash) { c.lineCap = 'butt'; c.setLineDash(dash); } c.stroke(); c.restore(); }
    glow(pts, color, w = 2, k = 1) {     // 빛나는 선: 넓고 옅은 선 위에 가늘고 밝은 선
      const c = this.c; c.save(); c.globalCompositeOperation = 'lighter'; c.lineJoin = c.lineCap = 'round'; this.path(pts);
      for (const [m, a] of [[7, .06], [4, .1], [2.2, .2]]) { c.lineWidth = w * m; c.strokeStyle = rgba(color, a * k); c.stroke(); }
      c.globalCompositeOperation = 'source-over'; c.lineWidth = w; c.strokeStyle = color; c.stroke(); c.restore();
    }
    area(pts, y0, color, a = .3) {
      const c = this.c, top = minOf(pts.map(p => p[1])), g = c.createLinearGradient(0, top, 0, y0); g.addColorStop(0, rgba(color, a)); g.addColorStop(1, rgba(color, 0));
      this.path([[pts[0][0], y0], ...pts, [pts[pts.length - 1][0], y0]], true); c.fillStyle = g; c.fill();
    }
    band(hi, lo, color, a) { this.path([...hi, ...lo.slice().reverse()], true); this.c.fillStyle = rgba(color, a); this.c.fill(); }
    rect(x, y, w, h, color, a = 1, r = 0) { const c = this.c; c.fillStyle = rgba(color, a); if (h < 0) { y += h; h = -h; } if (!r) return c.fillRect(x, y, w, h); c.beginPath(); c.roundRect(x, y, w, h, typeof r === 'number' ? Math.min(r, w / 2, h / 2) : r.map(v => Math.min(v, w / 2, h))); c.fill(); }
    dot(x, y, r, color, ring = true) { const c = this.c; c.beginPath(); c.arc(x, y, r + (ring ? 1.5 : 0), 0, 7); c.fillStyle = theme.panel; if (ring) c.fill(); c.beginPath(); c.arc(x, y, r, 0, 7); c.fillStyle = color; c.fill(); }
    halo(x, y, r, color, a = .5) { const c = this.c, g = c.createRadialGradient(x, y, 0, x, y, r); g.addColorStop(0, rgba(color, a)); g.addColorStop(1, rgba(color, 0)); c.save(); c.globalCompositeOperation = 'lighter'; c.fillStyle = g; c.fillRect(x - r, y - r, r * 2, r * 2); c.restore(); }
    text(s, x, y, o = {}) {
      if (this.mini) return 0; const c = this.c; c.save();
      c.font = `${o.weight || 500} ${o.size || theme.size}px ${theme.font}`; c.textAlign = o.align || 'left'; c.textBaseline = o.base || 'alphabetic';
      if (o.halo !== false) { c.lineJoin = 'round'; c.lineWidth = 4; c.strokeStyle = rgba(o.back || theme.panel, .85); c.strokeText(s, x, y); }
      c.fillStyle = o.color || theme.dim; c.fillText(s, x, y); const w = c.measureText(s).width; c.restore(); return w;
    }
    width(s, size, weight) { this.c.font = `${weight || 500} ${size || theme.size}px ${theme.font}`; return this.c.measureText(s).width; }
    tag(s, x, y, color, minX, maxX) {    // 색 바탕 꼬리표. 화면 밖으로 나가지 않게 밀어 넣는다
      if (this.mini) return; const w = this.width(s, 12, 600) + 12; x = clamp(x - w / 2, minX, maxX - w); this.rect(x, y - 10, w, 20, color, 1, 4); this.text(s, x + w / 2, y + 4.5, { color: '#07090d', align: 'center', weight: 600, halo: false });
    }
    panel(x, y, w, h, title, right) {    // 칸 하나. 돌려주는 값은 그림을 그릴 안쪽 자리
      if (this.mini) return { x: x, y: y, w: w, h: h, r: x + w, b: y + h };
      this.rect(x, y, w, h, theme.panel, 1, 8); const head = title ? 26 : 10;
      if (title) this.text(title, x + 10, y + 18, { halo: false });
      if (right) this.text(right, x + w - 10, y + 18, { align: 'right', color: theme.ink, weight: 600, halo: false });
      return { x: x + 10, y: y + head, w: w - 20, h: h - head - 10, r: x + w - 10, b: y + h - 10 };
    }
    clip(p, f) { const c = this.c; c.save(); c.beginPath(); c.rect(p.x - 4, p.y - 2, p.w + 8, p.h + 4); c.clip(); f(); c.restore(); }
    gutter(labels) { return this.mini ? 0 : Math.max(...labels.map(s => this.width(s))) + 8; }   // 왼쪽 눈금 글씨 자리
    tick(p, y, label) { if (this.mini) return; this.c.fillStyle = theme.grid; this.c.fillRect(p.x, Math.round(y), p.w, 1); this.text(label, p.x - 8, y + 4, { align: 'right', halo: false }); }
    ruleY(p, y, label, right) { if (this.mini) return; this.c.fillStyle = theme.grid; this.c.fillRect(p.x, Math.round(y), p.w, 1); if (label != null) this.text(label, right ? p.r : p.x, y - 4, { align: right ? 'right' : 'left' }); }
    limitY(p, y, label) { this.line([[p.x, y], [p.r, y]], theme.dim, 1.5, .9, [6, 4]); if (label) this.text(label, p.r, y - 5, { align: 'right', color: theme.ink }); }
    image(Z, x, y, w, h, color, smooth) {// 열지도. color(값) => [r,g,b] 또는 [r,g,b,a]
      const H = Z.length, W = Z[0].length, cv = document.createElement('canvas'); cv.width = W; cv.height = H; const q = cv.getContext('2d'), im = q.createImageData(W, H);
      for (let i = 0; i < H; i++) for (let j = 0; j < W; j++) { const c = color(Z[i][j]), k = (i * W + j) * 4; im.data[k] = c[0]; im.data[k + 1] = c[1]; im.data[k + 2] = c[2]; im.data[k + 3] = c[3] == null ? 255 : c[3]; }
      q.putImageData(im, 0, 0); this.c.save(); this.c.imageSmoothingEnabled = !!smooth; this.c.imageSmoothingQuality = 'high'; this.c.drawImage(cv, x, y, w, h); this.c.restore();
    }
  }

  /* ---------- 움직이는 빛: 바탕 그림은 한 번만 그리고, 위에 작은 빛 점만 다시 그린다 ---------- */
  const sprites = {};
  const sprite = color => sprites[color] || (sprites[color] = (() => {
    const s = document.createElement('canvas'); s.width = s.height = 32; const c = s.getContext('2d'), g = c.createRadialGradient(16, 16, 0, 16, 16, 16);
    g.addColorStop(0, '#fff'); g.addColorStop(.18, rgba(color, .95)); g.addColorStop(.45, rgba(color, .28)); g.addColorStop(1, rgba(color, 0)); c.fillStyle = g; c.fillRect(0, 0, 32, 32); return s;
  })());
  const measure = pts => { const d = [0]; for (let i = 1; i < pts.length; i++) d.push(d[i - 1] + Math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1])); return d; };
  const along = (f, t) => { const d = f.len, L = d[d.length - 1], s = t * L; let a = 0, b = d.length - 1; while (b - a > 1) { const m = a + b >> 1; d[m] <= s ? a = m : b = m; } const k = (s - d[a]) / ((d[b] - d[a]) || 1); return [lerp(f.pts[a][0], f.pts[b][0], k), lerp(f.pts[a][1], f.pts[b][1], k)]; };

  const live = new Set(); let motion = true, last = 0, running = false;
  const calm = root.matchMedia && root.matchMedia('(prefers-reduced-motion: reduce)');
  const moving = () => motion && !(calm && calm.matches) && !document.hidden;
  const loop = now => {
    if (!moving() || !live.size) { running = false; return; }
    root.requestAnimationFrame(loop); if (now - last < 32) return; last = now;     // 1초에 30장까지만
    for (const g of live) g.frame(now / 1000);
  };
  const wake = () => { if (!running && moving() && live.size) { running = true; root.requestAnimationFrame(loop); } };
  document.addEventListener('visibilitychange', wake);

  /* ---------- 그래프 하나 ---------- */
  const kinds = {};
  class Graph {
    constructor(kind, el, data, opts) {
      el = typeof el === 'string' ? document.querySelector(el) : el;
      if (!kinds[kind]) throw new Error(`"${kind}" 그래프 파일을 먼저 불러 주세요.`);
      if (!el) throw new Error('그래프를 넣을 자리를 찾지 못했어요.');
      this.kind = kinds[kind]; this.el = el; this.opts = opts || {}; this.mini = !!this.opts.mini; this.scene = {};
      el.textContent = ''; el.style.position = 'relative';
      this.base = document.createElement('canvas'); this.top = document.createElement('canvas');
      this.base.style.cssText = 'display:block;width:100%'; this.top.style.cssText = 'position:absolute;left:0;top:0;width:100%;touch-action:pan-y';
      this.base.setAttribute('role', 'img'); this.top.setAttribute('aria-hidden', 'true');
      if (this.mini) this.top.style.pointerEvents = 'none';
      el.append(this.base, this.top);
      if (!this.mini) {
        this.tip = document.createElement('div'); this.tip.style.cssText = `position:absolute;pointer-events:none;opacity:0;left:0;top:0;background:#151d28f2;color:${theme.ink};border-radius:8px;padding:7px 10px;font:500 13px/1.45 ${theme.font};white-space:nowrap;z-index:2`; el.append(this.tip);
        const at = e => { const r = this.top.getBoundingClientRect(); this.point(e.clientX - r.left, e.clientY - r.top); };
        this.top.addEventListener('pointermove', at); this.top.addEventListener('pointerdown', at);
        for (const n of ['pointerleave', 'pointercancel']) this.top.addEventListener(n, () => this.point());
      }
      this.data = data; this.model = this.opts.model || this.kind.compute(data, this.opts);
      this.sizer = new ResizeObserver(() => { if (Math.abs(el.clientWidth - this.w) > .5) this.paint(); }); this.sizer.observe(el);
      this.seen = new IntersectionObserver(es => { es[es.length - 1].isIntersecting ? live.add(this) : live.delete(this); wake(); }, { rootMargin: '40px' }); this.seen.observe(el);
      if (this.mini || !el.clientWidth) this.paint(); else {     // 큰 그래프는 화면 가까이 왔을 때 처음 그린다
        this.waiting = true; this.base.style.height = this.size(el.clientWidth) + 'px'; this.w = el.clientWidth;
        this.near = new IntersectionObserver(es => { if (es.some(e => e.isIntersecting)) { this.near.disconnect(); this.waiting = false; this.paint(); } }, { rootMargin: '700px' }); this.near.observe(el);
      }
    }
    size(w) { return this.opts.height || (this.mini ? Math.round(w * .5) : this.kind.height ? this.kind.height(w) : Math.round(clamp(w * .85, 330, 460))); }
    get stats() { return this.kind.stats ? this.kind.stats(this.model) : []; }
    update(data) { const m = this.kind.compute(data, this.opts); this.data = data; this.model = m; this.paint(); return this; }
    paint() {
      const w = this.el.clientWidth; if (!w) { this.w = 0; return; }
      const h = this.size(w); if (this.waiting) { this.w = w; this.base.style.height = h + 'px'; return; }
      this.w = w; this.h = h; const d = Math.min(root.devicePixelRatio || 1, 2.5), dt = Math.min(d, 1.75);
      this.base.width = Math.round(w * d); this.base.height = Math.round(h * d); this.base.style.height = this.top.style.height = h + 'px'; this.top.width = Math.round(w * dt); this.top.height = Math.round(h * dt);
      const c = this.base.getContext('2d'); c.scale(d, d); c.clearRect(0, 0, w, h); this.over = this.top.getContext('2d'); this.over.scale(dt, dt);
      this.scene = this.kind.draw(new Pen(c, this.mini), this.model, w, h, this) || {};
      for (const f of this.scene.flows || []) f.len = measure(f.pts);
      this.base.setAttribute('aria-label', `${this.kind.name} 그래프. ` + this.stats.map(s => `${s.label} ${s.value}`).join(', ')); this.frame(last / 1000);
    }
    frame(t) {
      const c = this.over, s = this.scene; if (!c) return; c.clearRect(0, 0, this.w, this.h);
      if (moving()) {
        c.globalCompositeOperation = 'lighter';
        (s.flows || []).forEach((f, i) => { const sp = sprite(f.color), n = f.n || 1; for (let k = 0; k < n; k++) for (let j = 0; j < 4; j++) { const u = ((t * (f.speed || .12) + k / n + i * .37) % 1) - j * .012; if (u < 0) continue; const p = along(f, u), z = (f.size || 11) * (1 - j * .2); c.globalAlpha = (1 - j * .26) * Math.min(1, (1 - u) * 12, (u + .02) * 12); c.drawImage(sp, p[0] - z / 2, p[1] - z / 2, z, z); } });
        (s.pulses || []).forEach((p, i) => { const u = (t * .7 + i * .31) % 1; c.globalAlpha = (1 - u) * .8; c.beginPath(); c.arc(p.x, p.y, 3 + u * (p.r || 11), 0, 7); c.strokeStyle = p.color; c.lineWidth = 1.5; c.stroke(); });
        c.globalAlpha = 1; c.globalCompositeOperation = 'source-over';
      }
      if (s.frame) s.frame(c, moving() ? t : 0);
      const q = this.probe; if (q) {
        c.strokeStyle = rgba(theme.ink, .55); c.lineWidth = 1;
        if (q.line) { c.beginPath(); c.moveTo(q.x, q.line[0]); c.lineTo(q.x, q.line[1]); c.stroke(); }
        if (q.box) { c.strokeStyle = theme.white; c.lineWidth = 1.5; c.strokeRect(...q.box); }
        for (const m of q.dots || []) { c.beginPath(); c.arc(m[0], m[1], 4.5, 0, 7); c.fillStyle = m[2] || theme.white; c.fill(); c.strokeStyle = theme.panel; c.lineWidth = 2; c.stroke(); }
      }
    }
    point(x, y) {
      const q = x == null || !this.scene.probe ? null : this.scene.probe(x, y); this.probe = q; const t = this.tip;
      if (!q) t.style.opacity = 0; else {
        t.textContent = ''; const add = (s, k) => { const e = document.createElement('div'); e.textContent = s; if (k) e.style.cssText = k; t.append(e); return e; };
        if (q.title) add(q.title, `color:${theme.dim}`);
        for (const r of q.rows) { const e = add('', 'display:flex;gap:8px;align-items:center'); const k = document.createElement('i'); k.style.cssText = `width:12px;height:3px;border-radius:2px;background:${r[2] || theme.ink}`; const b = document.createElement('b'); b.textContent = r[1]; const n = document.createElement('span'); n.textContent = r[0]; n.style.color = theme.dim; e.append(k, b, n); }
        const w = t.offsetWidth, h = t.offsetHeight; t.style.left = clamp(q.x - w / 2, 0, this.w - w) + 'px'; t.style.top = (y - h - 18 < 0 ? Math.min(y + 24, this.h - h) : y - h - 18) + 'px'; t.style.opacity = 1;
      }
      if (!moving()) this.frame(0);
    }
    destroy() { live.delete(this); this.sizer.disconnect(); this.seen.disconnect(); if (this.near) this.near.disconnect(); if (this.scene.destroy) this.scene.destroy(); this.el.textContent = ''; }
  }

  const need = (ok, msg) => { if (!ok) throw new Error(msg); };
  const nums = (a, name, min) => { need(Array.isArray(a), `${name}에 숫자 목록을 넣어 주세요.`); const v = a.map(Number); need(v.every(isFinite), `${name}에 숫자가 아닌 값이 있어요.`); need(v.length >= (min || 2), `${name}에는 숫자가 ${min || 2}개 이상 필요해요.`); return v; };
  root.Glow = {
    theme, Pen, add(kind, def) { kinds[kind] = def; }, kinds,
    draw: (kind, el, data, opts) => new Graph(kind, el, data, opts),
    motion(on) { if (on == null) return motion; motion = !!on; for (const g of live) g.frame(0); wake(); return motion; },
    wake,
    u: { clamp, lerp, scale, range, sum, mean, sd, minOf, maxOf, quantile, rgb, rgba, mix, css, fmt, pct, signed, ticks, rng, gauss, chol, solveL, solveLT, cov, corr, eig, cluster, lgamma, contour, need, nums }
  };
})(window);
