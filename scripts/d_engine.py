#!/usr/bin/env python3
"""D 실험: 미국장 공격형. Alpaca 모의계좌(paper) 전용 매매 엔진.

- 주문은 Alpaca 모의 주소(PAPER)로만 보낸다. 실전 주소는 코드에 없다.
- 규칙은 config/d_rules.json 에서 읽는다. 엔진은 규칙을 바꾸지 않는다(매일 아침 점검이 바꾼다).
- 다섯 방법(GAP·ORB·PULL·BOUNCE·HOLD)의 모든 신호를 다섯 파는 방법으로 가상 추적해 lab.json 에 쌓는다.
  실제 모의 주문은 규칙에서 켜진 방법·시간대만 낸다.
- 시간대(미국 동부): 프리 04:00~09:30, 정규 09:30~16:00, 애프터 16:00~20:00. 한국 시각은 겨울 기준 +14시간.
- 기록은 danta-d 가지에 최신 한 벌만 둔다. 옵션·공매도는 쓰지 않는다(사기만 하고 판다).

  D_CHECK=1  연결만 점검(주문 없음)   D_FAKE=1  가짜 시세·가짜 계좌로 하루를 빨리 돌려 보는 시험
"""
import json
import math
import os
import random
import re
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

ET = ZoneInfo("America/New_York")
KST = ZoneInfo("Asia/Seoul")
PAPER = "https://paper-api.alpaca.markets"       # 모의계좌 주소. 이 주소 말고는 주문하지 않는다.
DATA = "https://data.alpaca.markets"
KEY = os.environ.get("D_ALPACA_KEY_ID", "").strip()
SEC = os.environ.get("D_ALPACA_SECRET_KEY", "").strip()
FAKE = os.environ.get("D_FAKE") == "1"
CHECK = os.environ.get("D_CHECK") == "1"
OUT = os.environ.get("D_DIR", "d_out")
BRANCH = os.environ.get("D_BRANCH", "danta-d")
RULES_FILE = os.environ.get("D_RULES", "config/d_rules.json")
RUN_SEC = float(os.environ.get("D_RUN_MIN", "345")) * 60      # 한 작업이 도는 최대 시간. 넘으면 다음 작업에 넘긴다.
TICK = 30                     # 판단 간격(초)
PUSH_SEC = 120                # 기록 올리는 간격(초)
SLIP = 0.1                    # 가상 추적의 체결 불리함(%, 사고팔 때 각각)
START_CASH = 10000.0
END_KST = os.environ.get("D_END", "2027-01-15")   # 실험 마지막 날(한국 날짜). 이날 애프터장이 끝나면 더 이어 가지 않는다.
WAIT_BEFORE = 10              # 프리장 시작 몇 분 전에 깨어날지
BEAT_SEC = 1800               # 기다리는 동안 상태를 올리는 간격(초)
ORDER_WAIT = 90               # 지정가 주문이 안 채워지면 취소하는 시간(초)
DEDUPE_MIN = 20               # 같은 방법·종목 신호를 다시 받지 않는 시간(분)

LEV = ["TQQQ", "SQQQ", "SOXL", "SOXS", "UPRO", "SPXU", "TNA", "TZA", "TECL", "LABU", "NVDL", "TSLL"]
BIG = ["NVDA", "TSLA", "AMD", "PLTR", "MSTR", "COIN", "SMCI", "MARA", "META", "AAPL"]
BENCH = "QQQ"
METHODS = ["GAP", "ORB", "PULL", "BOUNCE", "HOLD"]
EXITS = ["짧게", "기본", "길게", "추적", "끝까지"]
SESS_KO = {"pre": "프리", "regular": "정규", "after": "애프터"}
NH = {"User-Agent": "Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 Chrome/124 Mobile Safari/537.36",
      "Accept": "application/json, text/plain, */*", "Accept-Language": "en-US,en;q=0.9",
      "Origin": "https://www.nasdaq.com", "Referer": "https://www.nasdaq.com/"}

ERRORS = []


def err(msg):
    msg = str(msg)
    for s in (KEY, SEC):
        if s:
            msg = msg.replace(s, "***")
    print("오류:", msg)
    ERRORS.append({"t": kst_str(now()), "m": msg[:160]})
    del ERRORS[:-30]


# ───────────────────────── 시간 ─────────────────────────
_fake_clock = [None]


def now():
    return _fake_clock[0] if FAKE and _fake_clock[0] else datetime.now(timezone.utc)


def kst_str(t, fmt="%Y-%m-%d %H:%M:%S"):
    return t.astimezone(KST).strftime(fmt)


def et(t):
    return t.astimezone(ET)


def hm(s):
    return int(s[:2]) * 60 + int(s[-2:])


def iso(t):
    return t.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_t(s):
    """Alpaca 시각 문자열(나노초 소수, Z 또는 +hh:mm)을 시간대가 있는 datetime 으로."""
    m = re.match(r"^(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)(?:\.(\d+))?(Z|[+-]\d\d:?\d\d)?$", s.strip())
    if not m:
        return datetime.fromisoformat(s)
    zone = m.group(3) or "Z"
    zone = "+00:00" if zone == "Z" else (zone if ":" in zone else zone[:3] + ":" + zone[3:])
    frac = "." + (m.group(2) or "0")[:6].ljust(6, "0")
    return datetime.fromisoformat(m.group(1) + frac + zone)


# ───────────────────────── 파일 ─────────────────────────
def load(path, default):
    try:
        with open(os.path.join(OUT, path), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def save(path, obj):
    full = os.path.join(OUT, path)
    os.makedirs(os.path.dirname(full) or ".", exist_ok=True)
    tmp = full + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, full)


_last_push = [0.0]
_push_lock = threading.Lock()


def push(force=False):
    """danta-d 가지에 최신 한 벌을 올린다 (GitHub Actions 안에서만)."""
    tok, repo = os.environ.get("GH_TOKEN"), os.environ.get("GITHUB_REPOSITORY")
    if not tok or not repo or FAKE:
        return
    if force:
        with _push_lock:
            _last_push[0] = time.time()
            _push_now(tok)
        return
    if time.time() - _last_push[0] < PUSH_SEC or _push_lock.locked():
        return
    _last_push[0] = time.time()

    def bg():
        with _push_lock:
            _push_now(tok)
    threading.Thread(target=bg, daemon=True).start()


def _push_now(tok):
    cmd = ('cd "$D" && rm -rf .git && git init -q -b "$B" && git config user.name "github-actions[bot]" && '
           'git config user.email "41898282+github-actions[bot]@users.noreply.github.com" && git add -A && '
           'git commit -q -m "D 실험 $(TZ=Asia/Seoul date \'+%Y-%m-%d %H:%M\')" && '
           'git push -q -f "https://x-access-token:${GH_TOKEN}@github.com/${GITHUB_REPOSITORY}.git" "$B"')
    r = subprocess.run(["bash", "-c", cmd], env=dict(os.environ, D=OUT, B=BRANCH), capture_output=True, text=True)
    if r.returncode != 0:
        print("저장 실패:", (r.stderr or "")[-200:].replace(tok, "***"))


# ───────────────────────── Alpaca ─────────────────────────
class Api:
    def __init__(self):
        self.calls = 0
        self.asset = {}

    def _req(self, method, url, body=None, tries=3, headers=None):
        h = headers or {"APCA-API-KEY-ID": KEY, "APCA-API-SECRET-KEY": SEC, "accept": "application/json"}
        data = None
        if body is not None:
            data = json.dumps(body).encode()
            h = dict(h, **{"content-type": "application/json"})
        for i in range(tries if method == "GET" else 1):    # 주문은 다시 보내지 않는다 (중복 위험)
            self.calls += 1
            try:
                req = urllib.request.Request(url, data=data, headers=h, method=method)
                with urllib.request.urlopen(req, timeout=20) as r:
                    raw = r.read()
                    return r.status, (json.loads(raw) if raw else {})
            except urllib.error.HTTPError as e:
                try:
                    js = json.loads(e.read() or b"{}")
                except ValueError:
                    js = {}
                if e.code in (429, 500, 502, 503, 504) and method == "GET":
                    time.sleep(2 * (i + 1))
                    continue
                return e.code, js
            except Exception as e:  # noqa: BLE001
                if method == "GET":
                    time.sleep(2 * (i + 1))
                    continue
                return 0, {"message": str(e)[:120]}
        return 0, {}

    def t(self, method, path, body=None):
        return self._req(method, PAPER + path, body)

    def d(self, path, params):
        return self._req("GET", DATA + path + "?" + urllib.parse.urlencode(params))

    # 계좌·시계
    def account(self):
        s, js = self.t("GET", "/v2/account")
        return js if s == 200 else None

    def positions(self):
        s, js = self.t("GET", "/v2/positions")
        return js if s == 200 else None

    def calendar(self, day, end=None):
        s, js = self.t("GET", "/v2/calendar?" + urllib.parse.urlencode({"start": day, "end": end or day}))
        return js if s == 200 else None

    def submit(self, sym, side, qty, limit, ext, cid):
        body = {"symbol": sym, "qty": str(qty), "side": side, "type": "limit", "time_in_force": "day",
                "limit_price": fmt_px(limit), "extended_hours": bool(ext), "client_order_id": cid}
        s, js = self.t("POST", "/v2/orders", body)
        return js if s in (200, 201) else {"error": f"HTTP {s} {str(js.get('message', ''))[:100]}"}

    def order(self, oid):
        s, js = self.t("GET", "/v2/orders/" + oid)
        return js if s == 200 else None

    def cancel(self, oid):
        self.t("DELETE", "/v2/orders/" + oid)

    # 시세 (무료 IEX)
    def snapshots(self, syms):
        out = {}
        for i in range(0, len(syms), 50):
            s, js = self.d("/v2/stocks/snapshots", {"symbols": ",".join(syms[i:i + 50]), "feed": "iex"})
            if s == 200 and isinstance(js, dict):
                out.update(js)
        return out

    def bars(self, syms, start, tf="1Min"):
        out, token = {}, None
        for _ in range(20):
            p = {"symbols": ",".join(syms), "timeframe": tf, "start": iso(start), "feed": "iex", "limit": 10000,
                 "adjustment": "raw", "sort": "asc"}
            if token:
                p["page_token"] = token
            s, js = self.d("/v2/stocks/bars", p)
            if s != 200:
                break
            for k, v in (js.get("bars") or {}).items():
                out.setdefault(k, []).extend(v)
            token = js.get("next_page_token")
            if not token:
                break
        return out

    def movers(self):
        s, js = self.d("/v1beta1/screener/stocks/movers", {"top": 20})
        return (js.get("gainers") or []) if s == 200 else None

    def nasdaq(self, sym):
        """IEX 시세가 끊긴 시간(주로 이른 프리장·늦은 애프터장)의 보조 시세."""
        for cls in ([self.asset[sym]] if sym in self.asset else ["stocks", "etf"]):
            s, js = self._req("GET", f"https://api.nasdaq.com/api/quote/{sym}/info?assetclass={cls}", tries=1, headers=NH)
            pd = ((js or {}).get("data") or {}).get("primaryData") or {}
            p = num(str(pd.get("lastSalePrice", "")).replace("$", ""))
            if p:
                self.asset[sym] = cls
                return p
        return None


def num(v):
    try:
        x = float(str(v).replace(",", ""))
        return x if math.isfinite(x) else None
    except (TypeError, ValueError):
        return None


def fmt_px(p):
    return f"{p:.2f}" if p >= 1 else f"{p:.4f}"


# ───────────────────────── 가짜 시험용 ─────────────────────────
class FakeApi(Api):
    """가짜 시세·가짜 계좌. 하루(04:00~20:00 동부)를 1분씩 빨리 돌린다."""

    def __init__(self, day):
        super().__init__()
        self.day = day
        self.px = {}
        self.hist = {}
        self.cash = START_CASH
        self.pos = {}
        self.orders = {}
        self.n = 0
        random.seed(7)

    def _p(self, sym):
        if sym not in self.px:
            self.px[sym] = random.uniform(10, 200)
            self.hist[sym] = []
        return self.px[sym]

    def step(self, t):
        for sym in list(self.px):
            vol = 0.004 if sym in LEV else 0.003
            self.px[sym] *= math.exp(random.gauss(0.0001, vol))
            p = self.px[sym]
            self.hist[sym].append({"t": iso(t), "o": p, "h": p * 1.001, "l": p * 0.999, "c": p, "v": random.randint(500, 5000)})

    def account(self):
        eq = self.cash + sum(q * self._p(s) for s, (q, _) in self.pos.items())
        return {"equity": str(eq), "cash": str(self.cash), "last_equity": str(START_CASH), "status": "ACTIVE"}

    def positions(self):
        return [{"symbol": s, "qty": str(q), "avg_entry_price": str(a), "current_price": str(self._p(s))} for s, (q, a) in self.pos.items()]

    def calendar(self, day, end=None):
        out, d = [], datetime.strptime(day, "%Y-%m-%d")
        last = datetime.strptime(end or day, "%Y-%m-%d")
        while d <= last:
            if d.weekday() < 5:
                out.append({"date": d.strftime("%Y-%m-%d"), "open": "09:30", "close": "16:00", "session_open": "0400", "session_close": "2000"})
            d += timedelta(days=1)
        return out

    def submit(self, sym, side, qty, limit, ext, cid):
        self.n += 1
        oid = f"o{self.n}"
        p = self._p(sym)
        ok = (side == "buy" and limit >= p) or (side == "sell" and limit <= p)
        o = {"id": oid, "symbol": sym, "side": side, "qty": str(qty), "status": "new", "filled_qty": "0", "filled_avg_price": None}
        if ok:
            o.update(status="filled", filled_qty=str(qty), filled_avg_price=str(p))
            if side == "buy":
                self.cash -= qty * p
                q0, a0 = self.pos.get(sym, (0, 0))
                self.pos[sym] = (q0 + qty, (q0 * a0 + qty * p) / (q0 + qty))
            else:
                self.cash += qty * p
                q0, a0 = self.pos[sym]
                if q0 - qty <= 0:
                    del self.pos[sym]
                else:
                    self.pos[sym] = (q0 - qty, a0)
        self.orders[oid] = o
        return o

    def order(self, oid):
        return self.orders.get(oid)

    def cancel(self, oid):
        if oid in self.orders and self.orders[oid]["status"] == "new":
            self.orders[oid]["status"] = "canceled"

    def snapshots(self, syms):
        t = iso(now())
        return {s: {"latestTrade": {"t": t, "p": self._p(s)}, "latestQuote": {"t": t, "ap": self._p(s) * 1.0005, "bp": self._p(s) * 0.9995}} for s in syms}

    def bars(self, syms, start, tf="1Min"):
        if tf == "1Day":
            return {s: [{"t": iso(start), "o": self._p(s), "h": self._p(s), "l": self._p(s), "c": self._p(s) * random.uniform(0.94, 1.06), "v": 1}] for s in syms}
        out = {}
        for s in syms:
            self._p(s)
            out[s] = [b for b in self.hist[s] if parse_t(b["t"]) >= start]
        return out

    def movers(self):
        return [{"symbol": s, "percent_change": 12.0, "price": 20.0} for s in ("FAKE1", "FAKE2")]

    def nasdaq(self, sym):
        return None


# ───────────────────────── 지표 ─────────────────────────
def vwap(bars):
    pv = sum((b["h"] + b["l"] + b["c"]) / 3 * b["v"] for b in bars)
    v = sum(b["v"] for b in bars)
    return pv / v if v else None


def rsi(closes, n=14):
    if len(closes) < n + 1:
        return None
    gains = losses = 0.0
    for a, b in zip(closes[-n - 1:-1], closes[-n:]):
        d = b - a
        gains += max(d, 0)
        losses += max(-d, 0)
    if losses == 0:
        return 100.0
    rs = gains / losses
    return 100 - 100 / (1 + rs)


# ───────────────────────── 엔진 ─────────────────────────
class Engine:
    def __init__(self, api):
        self.api = api
        self.rules = json.load(open(RULES_FILE, encoding="utf-8"))
        self.state = load("state.json", {})
        st = self.state
        st.setdefault("meta", {})          # 보유 종목별 산 이유 {sym: {m, exit, entry, peak, t, d, sess, hold}}
        st.setdefault("orders", {})        # 대기 주문 {id: {...}}
        st.setdefault("trackers", [])      # 가상 추적 중인 신호
        st.setdefault("seen", {})          # 신호 중복 막기 {m|sym: epoch}
        st.setdefault("eqd", {})           # 날짜별 마지막 자산 {date: {eq, qqq}}
        st.setdefault("first", None)       # 시작점 {date, eq, qqq}
        st.setdefault("day", {})
        self.lab = load("lab.json", {"rows": []})
        self.bars = {}                     # 오늘 1분봉
        self.prev = {}                     # 전일 종가
        self.snap = {}
        self.last = {}                     # 최신 가격 {sym: (price, fresh)}
        self.nq_at = {}
        self.movers = []
        self.movers_at = 0
        self.today = None
        self.cal = None
        self.daylog = None
        self.acct = None
        self.broker_pos = {}
        self.last_bar_min = None
        self.hold_done = None

    # ── 하루 준비 ──
    def setup_day(self, t):
        d = et(t).strftime("%Y-%m-%d")
        if d == self.today:
            return True
        cal = self.api.calendar(d)
        if cal is None:
            err("장 달력 조회 실패")
            return False
        self.today = d
        self.cal = None
        for c in cal:
            if c.get("date") == d:
                base = datetime.strptime(d, "%Y-%m-%d")
                mk = lambda s: datetime(base.year, base.month, base.day, hm(s) // 60, hm(s) % 60, tzinfo=ET)   # noqa: E731
                so, sc = c.get("session_open", "0400"), c.get("session_close", "2000")
                self.cal = {"so": mk(so[:2] + ":" + so[2:]), "open": mk(c["open"]), "close": mk(c["close"]),
                            "sc": mk(sc[:2] + ":" + sc[2:])}
        self.bars, self.prev = {}, {}
        self.daylog = load(f"days/{d}.json", {"date": d, "orders": [], "fills": [], "signals": [], "cov": {}})
        if self.state["day"].get("date") != d:
            self.state["day"] = {"date": d, "start_eq": None, "stop": False}
        return True

    def sess(self, t):
        c = self.cal
        if not c:
            return None
        x = et(t)
        if c["so"] <= x < c["open"]:
            return "pre"
        if c["open"] <= x < c["close"]:
            return "regular"
        if c["close"] <= x < c["sc"]:
            return "after"
        return None

    def flatten_at(self):
        """켜진 시간대 중 오늘 마지막 시간대가 끝나기 3분 전."""
        c, s = self.cal, self.rules["sessions"]
        end = c["sc"] if s.get("after") else c["close"] if s.get("regular") else c["open"]
        return end - timedelta(minutes=3)

    # ── 시세 ──
    def watch(self):
        r = self.rules
        syms = list(LEV) + list(BIG) + [BENCH] + list(r.get("extra", []))
        if r.get("movers", True):
            syms += [m["symbol"] for m in self.movers]
        syms += list(self.state["meta"]) + [k["sym"] for k in self.state["trackers"]]
        ban = set(r.get("ban", []))
        out = []
        for s in syms:
            if s not in out and s not in ban:
                out.append(s)
        return out[:45]

    def refresh_movers(self, t):
        if time.time() - self.movers_at < 1800 and not FAKE:
            return
        self.movers_at = time.time()
        g = self.api.movers()
        if g is None:
            err("급등주 목록 조회 실패 (고정 종목만 봄)")
            return
        mp = self.rules.get("min_price", 3)
        def plain(sym):   # 워런트(…W·…WS)·권리(…R, .RT)·유닛(…U) 같은 파생 기호는 뺀다
            return sym.isalpha() and not (len(sym) == 5 and sym[-1] in "WRUZ")
        self.movers = [m for m in g if (num(m.get("price")) or 0) >= mp and plain(m.get("symbol", ""))][:8]

    def refresh_prices(self, t, syms, sess):
        self.snap = self.api.snapshots(syms)
        cov = self.daylog["cov"].setdefault(sess or "닫힘", {"ticks": 0, "fresh": 0, "nasdaq": 0})
        for s in syms:
            sn = self.snap.get(s) or {}
            tr, q = sn.get("latestTrade") or {}, sn.get("latestQuote") or {}
            p, fresh = num(tr.get("p")), False
            if p and tr.get("t"):
                fresh = (t - parse_t(tr["t"])).total_seconds() < 300
            if not fresh and q.get("t") and num(q.get("ap")) and num(q.get("bp")) and (t - parse_t(q["t"])).total_seconds() < 120:
                mid = (num(q["ap"]) + num(q["bp"])) / 2
                if mid > 0 and num(q["ap"]) / num(q["bp"]) < 1.02:
                    p, fresh = mid, True
            src = "iex"
            if not fresh and sess and (s in self.state["meta"] or any(k["sym"] == s for k in self.state["trackers"])):
                if time.time() - self.nq_at.get(s, 0) > 55:
                    self.nq_at[s] = time.time()
                    np_ = self.api.nasdaq(s)
                    if np_:
                        p, fresh, src = np_, True, "nasdaq"
                        cov["nasdaq"] += 1
            cov["ticks"] += 1
            cov["fresh"] += 1 if fresh else 0
            self.last[s] = (p, fresh, src)

    def quote(self, s):
        q = (self.snap.get(s) or {}).get("latestQuote") or {}
        return num(q.get("ap")), num(q.get("bp"))

    def refresh_bars(self, t, syms):
        if not self.cal:
            return False
        minute = et(t).strftime("%H:%M")
        if minute == self.last_bar_min:
            return False
        self.last_bar_min = minute
        need = [s for s in syms if s not in self.bars]
        if need:
            got = self.api.bars(need, self.cal["so"])
            for s in need:
                self.bars[s] = got.get(s, [])
            daily = self.api.bars(need, self.cal["so"] - timedelta(days=12), "1Day")
            for s in need:
                prev = [b for b in daily.get(s, []) if et(parse_t(b["t"])).strftime("%Y-%m-%d") < self.today]
                if prev:
                    self.prev[s] = prev[-1]["c"]
        have = [s for s in syms if s in self.bars and s not in need]
        if have:
            since = min((parse_t(self.bars[s][-1]["t"]) for s in have if self.bars[s]), default=self.cal["so"])
            got = self.api.bars(have, since + timedelta(seconds=1))
            for s in have:
                known = {b["t"] for b in self.bars[s]}
                self.bars[s].extend(b for b in got.get(s, []) if b["t"] not in known)
        return True

    def price(self, s):
        p, fresh, _ = self.last.get(s, (None, False, ""))
        return p if fresh else None

    # ── 신호 ──
    def signals(self, t, sess):
        if not sess:
            return []
        P, out = self.rules["params"], []
        x = et(t)
        xm = x.hour * 60 + x.minute
        lev = set(LEV)
        for s, bs in self.bars.items():
            if s == BENCH or len(bs) < 3:
                continue
            last = bs[-1]
            px = self.price(s) or last["c"]
            prev = self.prev.get(s)
            chg = (px / prev - 1) * 100 if prev else None
            if px < self.rules.get("min_price", 3):
                continue
            closes = [b["c"] for b in bs]
            hod_before = max(b["h"] for b in bs[:-1])
            vw = vwap(bs)
            # GAP: 전일 대비 크게 오른 종목이 오늘 고가를 새로 쓰며 거래량이 붙을 때
            g = P["GAP"]
            if chg is not None and chg >= g["min_chg"] and xm < hm(g["until"]) and sess in ("pre", "regular"):
                v10 = [b["v"] for b in bs[-11:-1]]
                if last["c"] > hod_before and v10 and last["v"] >= g["vol_mult"] * (sum(v10) / len(v10)):
                    out.append(("GAP", s, f"전일 대비 {chg:+.1f}% 새 고가"))
            # ORB: 정규장 첫 30분 범위를 위로 뚫을 때 (레버리지 ETF·대형주만)
            o = P["ORB"]
            if sess == "regular" and hm(o["range_end"]) <= xm < hm(o["until"]) and (s in lev or s in BIG):
                rng = [b for b in bs if hm(o["range_end"]) - 30 <= _bm(b) < hm(o["range_end"])]
                if rng and len(bs) >= 2:
                    hi = max(b["h"] for b in rng)
                    if bs[-2]["c"] <= hi < last["c"]:
                        out.append(("ORB", s, f"개장 30분 고가 {hi:.2f} 돌파"))
            # PULL: 크게 오른 종목이 VWAP 근처로 눌렸다가 다시 오를 때
            p_ = P["PULL"]
            if chg is not None and chg >= p_["min_chg"] and vw:
                above = [b["h"] for b in bs[-31:-1]]
                if above and max(above) >= vw * (1 + p_["was_above"] / 100) and \
                        vw <= last["l"] <= vw * (1 + p_["near_vwap"] / 100) and last["c"] > last["o"]:
                    out.append(("PULL", s, f"오른 뒤 VWAP {vw:.2f} 눌림"))
            # BOUNCE: 많이 빠진 종목의 RSI 가 바닥에서 올라올 때
            b_ = P["BOUNCE"]
            if chg is not None and chg <= b_["max_chg"] and len(closes) >= 16:
                r0, r1 = rsi(closes[:-1]), rsi(closes)
                if r0 is not None and r1 is not None and r0 < b_["rsi_low"] <= r1:
                    out.append(("BOUNCE", s, f"전일 대비 {chg:+.1f}% RSI {r0:.0f}→{r1:.0f}"))
        # HOLD: 정규장 끝나기 전 오늘 가장 힘 있는 레버리지 ETF 하나를 하루 넘겨 들고 간다
        h = P["HOLD"]
        if sess == "regular" and hm(h["at"]) <= xm < hm(h["at"]) + 10 and self.hold_done != self.today:
            self.hold_done = self.today
            best = None
            for s in LEV:
                bs = self.bars.get(s) or []
                reg = [b for b in bs if _bm(b) >= 570]
                if len(reg) < 30:
                    continue
                px = self.price(s) or reg[-1]["c"]
                day = (px / reg[0]["o"] - 1) * 100
                vw = vwap(reg)
                if day >= h["min_day"] and vw and px > vw and (best is None or day > best[1]):
                    best = (s, day)
            if best:
                out.append(("HOLD", best[0], f"정규장 {best[1]:+.1f}% · VWAP 위"))
        res = []
        for m, s, why in out:
            k = f"{m}|{s}"
            if time.time() - self.state["seen"].get(k, 0) < DEDUPE_MIN * 60 and not FAKE:
                continue
            if FAKE and self.state["seen"].get(k, 0) > t.timestamp() - DEDUPE_MIN * 60:
                continue
            self.state["seen"][k] = t.timestamp() if FAKE else time.time()
            res.append((m, s, why))
        return res

    # ── 가상 추적 ──
    def track_new(self, t, sess, m, s, why):
        p = self.price(s) or (self.bars.get(s) or [{}])[-1].get("c")
        if not p:
            return
        a, _ = self.quote(s)
        entry = a if a and a <= p * 1.02 else p
        end = (self.cal["close"] if sess != "after" else self.cal["sc"]) - timedelta(minutes=2)
        if m == "HOLD":
            end = None              # 다음 거래일 정규장 끝에 닫는다
        self.state["trackers"].append({"m": m, "sym": s, "sess": sess, "d": self.today, "t": et(t).strftime("%H:%M"),
                                       "entry": entry, "peak": entry, "end": iso(end) if end else None,
                                       "v": {}, "why": why})
        self.daylog["signals"].append({"t": kst_str(t, "%H:%M:%S"), "m": m, "sym": s, "sess": sess, "why": why, "px": round(entry, 4)})

    def exit_hit(self, ex, pct, peak_pct):
        e = self.rules["exits"][ex]
        if pct <= e.get("sl", -99):
            return True
        if "tp" in e and pct >= e["tp"]:
            return True
        if "trail" in e and peak_pct >= e["arm"] and pct <= peak_pct - e["trail"]:
            return True
        return False

    def track_update(self, t):
        keep = []
        for k in self.state["trackers"]:
            p = self.price(k["sym"])
            if p:
                k["peak"] = max(k["peak"], p)
                pct = (p / k["entry"] - 1) * 100
                peak_pct = (k["peak"] / k["entry"] - 1) * 100
                for ex in EXITS:
                    if ex not in k["v"] and ex != "끝까지" and self.exit_hit(ex, pct, peak_pct):
                        k["v"][ex] = round(pct - 2 * SLIP, 2)
                k["last"] = p
            end = parse_t(k["end"]) if k.get("end") else None
            if k["m"] == "HOLD" and end is None and k["d"] != self.today and self.cal:
                k["end"] = iso(self.cal["close"] - timedelta(minutes=2))
                end = parse_t(k["end"])
            if end and t >= end and k.get("last"):
                pct = round((k["last"] / k["entry"] - 1) * 100 - 2 * SLIP, 2)
                for ex in EXITS:
                    k["v"].setdefault(ex, pct)
            stale = k["d"] < (et(t) - timedelta(days=6)).strftime("%Y-%m-%d")
            if len(k["v"]) == len(EXITS) or stale:
                if not stale:
                    self.lab["rows"].append({"d": k["d"], "s": k["sess"], "t": k["t"], "m": k["m"], "sym": k["sym"],
                                             "v": k["v"], "why": k.get("why", "")})
            else:
                keep.append(k)
        self.state["trackers"] = keep
        self.lab["rows"] = self.lab["rows"][-4000:]

    # ── 실제 모의 주문 ──
    def sync_account(self):
        a = self.api.account()
        if a is None:
            err("계좌 조회 실패")
            return False
        self.acct = a
        ps = self.api.positions()
        if ps is None:
            err("보유 조회 실패")
            return False
        self.broker_pos = {p["symbol"]: p for p in ps}
        meta = self.state["meta"]
        pending = {o["sym"] for o in self.state["orders"].values()}
        for s, p in self.broker_pos.items():
            if s not in meta:
                e = num(p.get("avg_entry_price")) or 0
                meta[s] = {"m": "?", "exit": "기본", "entry": e, "peak": e, "t": "", "d": self.today, "sess": "", "hold": False}
        for s in list(meta):
            if s not in self.broker_pos and s not in pending:
                del meta[s]
        return True

    def equity(self):
        return num((self.acct or {}).get("equity")) or 0

    def check_orders(self, t):
        for oid, o in list(self.state["orders"].items()):
            od = self.api.order(oid)
            if od is None:
                if t.timestamp() - o["at"] > 600:
                    del self.state["orders"][oid]
                continue
            st = od.get("status")
            filled = num(od.get("filled_qty")) or 0
            age = t.timestamp() - o["at"]
            if st in ("new", "accepted", "pending_new", "partially_filled") and age > ORDER_WAIT:
                self.api.cancel(oid)
                o["cancel"] = True
                continue
            if st in ("filled", "canceled", "expired", "rejected", "done_for_day") or (st == "partially_filled" and o.get("cancel")):
                if filled > 0:
                    self.apply_fill(t, o, filled, num(od.get("filled_avg_price")) or o["limit"])
                elif st == "rejected":
                    err(f"주문 거절 {o['sym']} {o['side']}")
                self.daylog["orders"].append(dict(o, status=st, filled=filled))
                del self.state["orders"][oid]

    def apply_fill(self, t, o, qty, px):
        s, meta = o["sym"], self.state["meta"]
        f = {"t": kst_str(t, "%m-%d %H:%M:%S"), "sym": s, "side": o["side"], "qty": qty, "px": round(px, 4),
             "m": o["m"], "sess": o["sess"], "why": o.get("why", "")}
        if o["side"] == "buy":
            old = meta.get(s)
            meta[s] = {"m": o["m"], "exit": o["exit"], "entry": px, "peak": px, "t": kst_str(t, "%H:%M"),
                       "d": self.today, "sess": o["sess"], "hold": o["m"] == "HOLD", "qty": qty}
            if old and old.get("entry"):
                meta[s]["entry"] = old["entry"]
        else:
            m0 = meta.get(s, {})
            e = m0.get("entry") or px
            f["pl_pct"] = round((px / e - 1) * 100, 2)
            f["pl"] = round((px - e) * qty, 2)
            f["m"] = m0.get("m", o["m"])
            f["buy_sess"] = m0.get("sess", "")
            f["exit"] = m0.get("exit", "")
            left = (num((self.broker_pos.get(s) or {}).get("qty")) or qty) - qty
            if left <= 0:
                meta.pop(s, None)
        self.daylog["fills"].append(f)
        print("체결:", f)

    def place(self, t, sess, side, s, qty, why, m, ex):
        p = self.price(s)
        if side == "sell":   # 공매도 방지: 가진 수량보다 많이 팔지 않는다
            qty = min(qty, num((self.broker_pos.get(s) or {}).get("qty")) or 0)
        if not p or qty <= 0:
            return
        a, b = self.quote(s)
        if side == "buy":
            lim = a * 1.002 if a and a <= p * 1.02 else p * 1.004
        else:
            lim = b * 0.998 if b and b >= p * 0.98 else p * 0.996
        cid = f"d-{self.today}-{side[0]}-{s}-{int(t.timestamp())}"
        od = self.api.submit(s, side, int(qty), lim, sess != "regular", cid)
        if not od or od.get("error") or not od.get("id"):
            err(f"주문 실패 {s} {side}: {(od or {}).get('error', '')}")
            return
        self.state["orders"][od["id"]] = {"sym": s, "side": side, "qty": int(qty), "limit": round(lim, 4), "m": m, "exit": ex,
                                          "sess": sess, "at": t.timestamp(), "why": why, "t": kst_str(t, "%H:%M:%S")}
        if od.get("status") == "filled":
            self.check_orders(t)

    def manage(self, t, sess):
        if not sess:
            return
        meta = self.state["meta"]
        selling = {o["sym"] for o in self.state["orders"].values() if o["side"] == "sell"}
        flat = t >= self.flatten_at()
        for s, mt in list(meta.items()):
            if s in selling or s not in self.broker_pos:
                continue
            p = self.price(s)
            qty = num(self.broker_pos[s].get("qty")) or 0
            if not p or qty <= 0:
                continue
            mt["peak"] = max(mt.get("peak") or p, p)
            e = mt.get("entry") or p
            pct, peak_pct = (p / e - 1) * 100, (mt["peak"] / e - 1) * 100
            reason = None
            if self.exit_hit(mt.get("exit", "기본"), pct, peak_pct):
                reason = f"{mt.get('exit')} 조건 {pct:+.1f}%"
            elif mt.get("hold"):
                if mt.get("d") != self.today and flat and mt.get("exit") == "끝까지":
                    reason = "하루 넘긴 뒤 정리"
            elif flat:
                reason = "켜진 시간대 끝 정리"
            if reason:
                self.place(t, sess, "sell", s, qty, reason, mt.get("m", "?"), mt.get("exit", ""))

    def buy(self, t, sess, m, s, why):
        r = self.rules
        sr = r["strategies"].get(m) or {}
        if not sr.get("on") or not r["sessions"].get(sess) or sess not in sr.get("sessions", []):
            return
        if self.state["day"].get("stop"):
            return
        if m != "HOLD" and t >= self.flatten_at() - timedelta(minutes=10):
            return
        meta = self.state["meta"]
        pend = [o for o in self.state["orders"].values() if o["side"] == "buy"]
        if s in meta or any(o["sym"] == s for o in pend):
            return
        if len(meta) + len(pend) >= r["max_positions"]:
            return
        p = self.price(s)
        if not p:
            return
        cash = num((self.acct or {}).get("cash")) or 0
        budget = min(self.equity() * r["position_pct"] / 100 * sr.get("weight", 1.0), cash * 0.98)
        qty = math.floor(budget / (p * 1.005))
        if qty >= 1:
            self.place(t, sess, "buy", s, qty, why, m, sr.get("exit", "기본"))

    def daily_stop(self):
        d = self.state["day"]
        eq = self.equity()
        if not eq:
            return
        if not d.get("start_eq"):
            d["start_eq"] = eq
        if (eq / d["start_eq"] - 1) * 100 <= self.rules["daily_stop_pct"] and not d.get("stop"):
            d["stop"] = True
            err(f"하루 손실 한도 {self.rules['daily_stop_pct']}% 도달, 오늘은 새로 사지 않음")

    # ── 기록 ──
    def write(self, t, sess, running=True):
        eq = self.equity()
        qqq = self.price(BENCH) or (self.last.get(BENCH) or (None,))[0]
        if eq and self.today:
            self.state["eqd"][self.today] = {"eq": round(eq, 2), "qqq": round(qqq, 4) if qqq else None}
            if not self.state["first"] and qqq:
                self.state["first"] = {"date": self.today, "eq": round(eq, 2), "qqq": round(qqq, 4)}
        pos = []
        for s, p in self.broker_pos.items():
            mt = self.state["meta"].get(s, {})
            pos.append({"sym": s, "qty": num(p.get("qty")), "avg": num(p.get("avg_entry_price")), "last": self.price(s) or num(p.get("current_price")),
                        "pl": num(p.get("unrealized_pl")), "plpc": round((num(p.get("unrealized_plpc")) or 0) * 100, 2),
                        "m": mt.get("m"), "exit": mt.get("exit"), "hold": mt.get("hold"), "since": mt.get("t")})
        live = {"updated": kst_str(t), "ny": et(t).strftime("%Y-%m-%d %H:%M"), "sess": sess, "running": running,
                "rules_v": self.rules.get("version"), "equity": round(eq, 2) if eq else None,
                "cash": num((self.acct or {}).get("cash")), "start": START_CASH, "first": self.state["first"],
                "qqq": qqq, "pos": pos, "orders": list(self.state["orders"].values()), "stop": self.state["day"].get("stop"),
                "trackers": len(self.state["trackers"]), "movers": [m.get("symbol") for m in self.movers],
                "calls": self.api.calls, "errors": ERRORS[-10:]}
        save("live.json", live)
        save("state.json", self.state)
        save("lab.json", self.lab)
        if self.daylog:
            self.daylog["end_eq"] = round(eq, 2) if eq else None
            self.daylog["start_eq"] = self.state["day"].get("start_eq")
            save(f"days/{self.daylog['date']}.json", self.daylog)
        save("summary.json", summarize(self.lab["rows"], self.state, OUT))

    # ── 한 번 돌기 ──
    def tick(self, t):
        if not self.setup_day(t):
            return None
        sess = self.sess(t)
        if not self.sync_account():
            return sess
        self.daily_stop()
        self.check_orders(t)
        if sess:
            self.refresh_movers(t)
        syms = self.watch()
        self.refresh_prices(t, syms, sess)
        new_min = self.refresh_bars(t, syms) if sess else False
        self.track_update(t)
        self.manage(t, sess)
        if new_min and sess:
            for m, s, why in self.signals(t, sess):
                self.track_new(t, sess, m, s, why)
                self.buy(t, sess, m, s, why)
        return sess


def _bm(b):
    x = et(parse_t(b["t"]))
    return x.hour * 60 + x.minute


def summarize(rows, state, out_dir):
    """아침 점검과 D 화면이 읽는 요약. 방법×파는 방법, 시간대별, 날짜별 실제 결과."""
    grid = {}
    for r in rows:
        g = grid.setdefault(r["m"], {"n": 0, "days": set(), "v": {e: [] for e in EXITS}, "sess": {}})
        g["n"] += 1
        g["days"].add(r["d"])
        for e in EXITS:
            if e in r["v"]:
                g["v"][e].append(r["v"][e])
        ss = g["sess"].setdefault(r["s"], {e: [] for e in EXITS})
        for e in EXITS:
            if e in r["v"]:
                ss[e].append(r["v"][e])

    def st(a):
        return {"n": len(a), "avg": round(sum(a) / len(a), 2) if a else None,
                "win": round(sum(1 for x in a if x > 0) / len(a) * 100) if a else None}
    lab = {m: {"n": g["n"], "days": len(g["days"]), "exits": {e: st(g["v"][e]) for e in EXITS},
               "sess": {s: {e: st(v[e]) for e in EXITS} for s, v in g["sess"].items()}} for m, g in grid.items()}
    real, by_day = {}, []
    days_dir = os.path.join(out_dir, "days")
    names = sorted(os.listdir(days_dir)) if os.path.isdir(days_dir) else []
    for name in names:
        try:
            dl = json.load(open(os.path.join(days_dir, name), encoding="utf-8"))
        except (OSError, ValueError):
            continue
        sells = [f for f in dl.get("fills", []) if f.get("side") == "sell" and "pl" in f]
        for f in sells:
            for key in (f"방법:{f.get('m')}", f"시간대:{SESS_KO.get(f.get('buy_sess'), f.get('buy_sess') or '?')}"):
                x = real.setdefault(key, {"n": 0, "pl": 0.0, "pcts": []})
                x["n"] += 1
                x["pl"] += f["pl"]
                x["pcts"].append(f["pl_pct"])
        eqd = state.get("eqd", {}).get(dl["date"], {})
        cov = {k: round(v["fresh"] / v["ticks"] * 100) for k, v in dl.get("cov", {}).items() if v.get("ticks")}
        by_day.append({"d": dl["date"], "eq": eqd.get("eq"), "qqq": eqd.get("qqq"), "trades": len(sells),
                       "pl": round(sum(f["pl"] for f in sells), 2), "signals": len(dl.get("signals", [])), "cov": cov})
    real = {k: {"n": v["n"], "pl": round(v["pl"], 2), "avg_pct": round(sum(v["pcts"]) / len(v["pcts"]), 2),
                "win": round(sum(1 for x in v["pcts"] if x > 0) / len(v["pcts"]) * 100)} for k, v in real.items()}
    return {"updated": kst_str(now()), "first": state.get("first"), "lab": lab, "real": real, "days": by_day[-40:],
            "rows": len(rows)}


# ───────────────────────── 실행 ─────────────────────────
def gh_output(k, v):
    p = os.environ.get("GITHUB_OUTPUT")
    if p:
        with open(p, "a") as f:
            f.write(f"{k}={v}\n")


def check():
    """연결만 점검한다. 주문은 내지 않는다. 결과는 check.json (키 값은 남기지 않는다)."""
    res = {"t": kst_str(now()), "keys": {"D_ALPACA_KEY_ID": bool(KEY), "D_ALPACA_SECRET_KEY": bool(SEC)}}
    if KEY and SEC:
        api = Api()
        a = api.account()
        res["account"] = None if a is None else {"status": a.get("status"), "equity": a.get("equity"), "cash": a.get("cash"),
                                                 "currency": a.get("currency"), "shorting": a.get("shorting_enabled")}
        s, clk = api.t("GET", "/v2/clock")
        res["clock"] = clk if s == 200 else f"HTTP {s}"
        d = et(now()).strftime("%Y-%m-%d")
        res["calendar"] = api.calendar(d)
        sn = api.snapshots(["QQQ", "TQQQ"])
        res["snapshot"] = {k: {"trade": (v.get("latestTrade") or {}), "quote": (v.get("latestQuote") or {})} for k, v in sn.items()}
        mv = api.movers()
        res["movers"] = None if mv is None else [m.get("symbol") for m in mv[:10]]
        b = api.bars(["QQQ"], now() - timedelta(hours=8))
        res["bars_8h"] = len(b.get("QQQ", []))
        res["nasdaq_QQQ"] = api.nasdaq("QQQ")
        res["ok"] = a is not None
        res["dry"] = dry_run()
    else:
        res["ok"] = False
    save("check.json", res)
    print(json.dumps(res, ensure_ascii=False, indent=1)[:3000])
    push(force=True)


class DryApi(Api):
    """점검용: 실제 시세·계좌를 읽되 주문은 절대 내지 않는다."""

    def submit(self, *a, **k):
        return {"error": "점검이라 주문 안 함"}

    def cancel(self, oid):
        pass


def dry_run():
    """실제 시세로 엔진의 한 바퀴(계좌·시세·1분봉·신호·기록)를 주문 없이 돌려 본다."""
    import traceback
    try:
        eng = Engine(DryApi())
        t = now()
        eng.tick(t)
        syms = eng.watch()
        eng.refresh_movers(t)
        syms = eng.watch()
        eng.refresh_prices(t, syms, "regular")
        eng.refresh_bars(t, syms)
        sig = eng.signals(t, "regular")
        for m, s_, why in sig[:5]:
            eng.track_new(t, "regular", m, s_, why)
        eng.track_update(t)
        eng.write(t, None, running=False)
        fresh = sum(1 for s_ in syms if (eng.last.get(s_) or (0, False))[1])
        return {"ok": True, "day": eng.today, "cal": bool(eng.cal), "syms": len(syms), "fresh": fresh,
                "bars": sum(len(v) for v in eng.bars.values()), "prev": len(eng.prev),
                "signals": [f"{m} {s_}" for m, s_, _ in sig][:10], "movers": [m.get("symbol") for m in eng.movers]}
    except Exception:  # noqa: BLE001
        return {"ok": False, "error": traceback.format_exc()[-1500:]}


def main():
    os.makedirs(OUT, exist_ok=True)
    if CHECK:
        return check()
    if not FAKE and not (KEY and SEC):
        save("live.json", {"updated": kst_str(now()), "running": False, "status": "Alpaca 키가 아직 등록되지 않았어요"})
        push(force=True)
        print("D_ALPACA_KEY_ID / D_ALPACA_SECRET_KEY 가 없어 시작하지 않습니다.")
        return
    t0 = time.time()
    if FAKE:
        day = et(datetime.now(timezone.utc)).strftime("%Y-%m-%d")
        base = datetime.strptime(day, "%Y-%m-%d")
        _fake_clock[0] = datetime(base.year, base.month, base.day, 4, 0, tzinfo=ET).astimezone(timezone.utc)
        api = FakeApi(day)
    else:
        api = Api()
    eng = Engine(api)
    last_write = 0
    while True:
        t = now()
        if FAKE:
            api.step(t)
        sess = eng.tick(t)
        if not FAKE or eng.api.n % 20 == 0:
            if time.time() - last_write > 20 or FAKE:
                eng.write(t, sess)
                last_write = time.time()
                push()
        c = eng.cal
        idle = (c is None and eng.today) or (c and (t >= c["sc"] + timedelta(minutes=2) or t < c["so"] - timedelta(minutes=WAIT_BEFORE + 5)))
        if idle:
            if FAKE:
                print("오늘 거래 시간 끝.")
                break
            if not wait_next(eng, t0):
                break
            continue
        if time.time() - t0 > RUN_SEC:
            print("작업 시간 한도. 다음 작업에 넘깁니다.")
            gh_output("chain", "1")
            break
        if FAKE:
            _fake_clock[0] = t + timedelta(minutes=1)
        else:
            time.sleep(max(1, TICK - (time.time() % TICK)))
    eng.write(now(), eng.sess(now()) if eng.cal else None, running=False)
    push(force=True)


def next_open(api, t):
    """t 뒤에 오는 가장 가까운 프리장 시작 시각(동부 시각). 휴장일은 달력에 없어서 저절로 건너뛴다."""
    d0 = et(t).strftime("%Y-%m-%d")
    d1 = (et(t) + timedelta(days=10)).strftime("%Y-%m-%d")
    cal = api.calendar(d0, d1)
    if cal is None:
        return None
    for c in cal:
        so = c.get("session_open", "0400")
        base = datetime.strptime(c["date"], "%Y-%m-%d")
        x = datetime(base.year, base.month, base.day, int(so[:2]), int(so[2:]), tzinfo=ET)
        if x > t:
            return x
    return None


def wait_next(eng, t0):
    """장이 없는 시간에는 끝내지 않고 다음 장까지 기다린다. GitHub 예약 실행이 자주 늦거나 빠져서,
    작업이 스스로 이어 가며 다음 장을 놓치지 않게 한다. 기다릴 시간이 이 작업에 남은 시간보다 길면
    남은 시간만큼 기다린 뒤 다음 작업을 불러 이어 받게 한다. 돌려주는 값: 이 작업에서 계속 돌면 True."""
    t = now()
    nxt = next_open(eng.api, t)
    if nxt is None:
        err("다음 장 시각을 못 읽음, 30분 뒤 다시 봄")
        nxt = t + timedelta(minutes=30 + WAIT_BEFORE)
    wake = nxt - timedelta(minutes=WAIT_BEFORE)
    if kst_str(wake, "%Y-%m-%d") > END_KST:
        print(f"실험 기간({END_KST})이 끝나 더 이어 가지 않습니다.")
        save("live.json", dict(load("live.json", {}), running=False, updated=kst_str(t), status=f"실험 기간 끝 ({END_KST})"))
        return False
    left = RUN_SEC - (time.time() - t0)
    print(f"다음 장 {kst_str(nxt, '%m-%d %H:%M')} KST, {kst_str(wake, '%H:%M')}에 깨어남 (이 작업 남은 시간 {left / 60:.0f}분)")
    until = min(wake.timestamp(), time.time() + max(0, left))
    while time.time() < until:
        live = load("live.json", {})
        live.update(updated=kst_str(now()), running=True, sess=None, next_open=kst_str(nxt, "%Y-%m-%d %H:%M"),
                    run=os.environ.get("GITHUB_RUN_ID"), errors=ERRORS[-10:])
        save("live.json", live)
        push(force=True)
        time.sleep(max(1, min(BEAT_SEC, until - time.time())))
    if time.time() >= wake.timestamp() - 5:
        return True
    print("기다리는 중 작업 시간 한도. 다음 작업에 넘깁니다.")
    gh_output("chain", "1")
    return False


if __name__ == "__main__":
    main()
