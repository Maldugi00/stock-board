#!/usr/bin/env python3
"""D 실험 비교용: 종가매매 가상 장부. 기존 D(d_engine.py)와 계좌·규칙·기록을 전혀 나누지 않는다.

왜 가상 장부인가: D 엔진은 Alpaca 계좌에 있는 모든 보유를 자기 것으로 보고 시간대 끝에 판다.
같은 계좌에 종가매매 주문을 넣으면 D가 그 종목을 팔아 버리고 두 수익률이 섞인다. 그래서 주문은 내지 않고,
Alpaca 시세(D 키로 시세만 읽음)로 "종가에 사서 다음 날 시가에 판다"를 장부에 계산한다.

규칙 (CLOSE_RULES 에 그대로 적혀 화면에도 나온다)
- 보는 종목: D 고정 목록(레버리지 ETF 12개 + 큰 기술주 10개).
- 고르는 때: 정규장 끝나기 10분 전(보통 15:50 동부) 1분봉까지만 본다 (그 뒤 값은 안 봄).
- 고르는 기준: 전일 종가보다 +1% 이상 · 오늘 VWAP 위 · 오늘 고가-저가 범위의 위쪽 30% 안(고가 근처 마감) · 3달러 이상.
  기준을 넘은 종목을 오른 폭 순으로 최대 3개.
- 사는 값: 그날 공식 종가 +0.1%(불리하게). 종목당 자산의 25% (D와 같은 크기), 정수 주.
- 파는 값: 다음 거래일 공식 시가 -0.1%. 그 밖의 손절·익절 없음.
- 기간: 2026-12-15 종가에 $10,000로 시작(D와 같은 날) → 첫 매수 12-16 종가 → 2027-01-15 시가에 마지막 매도.

이미 계산한 날은 바꾸지 않고, 아직 안 한 거래일만 차례로 더한다(예약 실행이 늦거나 빠져도 다음 실행이 따라잡음).
  D_CLOSE_DIR  기록 폴더(기본 c_out)    D_FAKE=1  가짜 시세로 돌려 보기
"""
import json
import math
import os
import random
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

ET = ZoneInfo("America/New_York")
KST = ZoneInfo("Asia/Seoul")
PAPER = "https://paper-api.alpaca.markets"   # 장 달력 조회(읽기)만. 주문은 이 파일 어디에도 없다.
DATA = "https://data.alpaca.markets"
KEY = os.environ.get("D_ALPACA_KEY_ID", "").strip()
SEC = os.environ.get("D_ALPACA_SECRET_KEY", "").strip()
FAKE = os.environ.get("D_FAKE") == "1"
OUT = os.environ.get("D_CLOSE_DIR", "c_out")

LEV = ["TQQQ", "SQQQ", "SOXL", "SOXS", "UPRO", "SPXU", "TNA", "TZA", "TECL", "LABU", "NVDL", "TSLL"]
BIG = ["NVDA", "TSLA", "AMD", "PLTR", "MSTR", "COIN", "SMCI", "MARA", "META", "AAPL"]
BENCH = "QQQ"
UNIVERSE = LEV + BIG

START_DATE = "2026-12-15"     # 이날 종가에 $10,000 (D 시작일)
END_DATE = "2027-01-15"       # 이날 시가에 마지막으로 팔고 더 사지 않음
START_CASH = 10000.0
CLOSE_RULES = {"min_chg": 1.0, "range_top": 0.7, "min_price": 3.0, "picks": 3, "position_pct": 25,
               "pick_before_close_min": 10, "slip_pct": 0.1}
SETTLE_MIN = 20               # 장 마감 몇 분 뒤부터 그날을 계산할지 (SIP 시세는 15분 지나야 무료로 읽힘)

ERRORS = []


def err(m):
    m = str(m)
    for s in (KEY, SEC):
        if s:
            m = m.replace(s, "***")
    print("오류:", m)
    ERRORS.append(m[:200])


def num(v):
    try:
        x = float(v)
        return x if math.isfinite(x) else None
    except (TypeError, ValueError):
        return None


def iso(t):
    return t.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_t(s):
    s = s.strip().replace("Z", "+00:00")
    if "." in s:
        head, rest = s.split(".", 1)
        i = next((k for k, c in enumerate(rest) if c in "+-"), len(rest))
        s = head + "." + rest[:i][:6].ljust(6, "0") + rest[i:]
    return datetime.fromisoformat(s)


def mk(day, hhmm):
    b = datetime.strptime(day, "%Y-%m-%d")
    hhmm = hhmm.replace(":", "")
    return datetime(b.year, b.month, b.day, int(hhmm[:2]), int(hhmm[2:]), tzinfo=ET)


# ───────────────────────── Alpaca (읽기 전용) ─────────────────────────
class Api:
    def __init__(self):
        self.calls = 0
        self.feed = "sip"

    def _get(self, url):
        h = {"APCA-API-KEY-ID": KEY, "APCA-API-SECRET-KEY": SEC, "accept": "application/json"}
        last = ""
        for i in range(3):
            self.calls += 1
            try:
                with urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=30) as r:
                    return r.status, json.loads(r.read() or b"{}")
            except urllib.error.HTTPError as e:
                try:
                    js = json.loads(e.read() or b"{}")
                except ValueError:
                    js = {}
                if e.code in (429, 500, 502, 503, 504):
                    time.sleep(3 * (i + 1))
                    continue
                return e.code, js
            except Exception as e:  # noqa: BLE001
                time.sleep(3 * (i + 1))
                last = str(e)
        return 0, {"message": last}

    def calendar(self, a, b):
        s, js = self._get(PAPER + "/v2/calendar?" + urllib.parse.urlencode({"start": a, "end": b}))
        return js if s == 200 and isinstance(js, list) else None

    def bars(self, syms, start, end, tf):
        """무료 계정도 15분 지난 SIP(전체 거래소) 시세는 읽을 수 있다. 막히면 IEX 로 바꾼다."""
        for feed in ([self.feed] if self.feed == "iex" else ["sip", "iex"]):
            out, token, ok = {}, None, True
            for _ in range(40):
                p = {"symbols": ",".join(syms), "timeframe": tf, "start": iso(start), "end": iso(end), "feed": feed,
                     "limit": 10000, "adjustment": "split", "sort": "asc"}
                if token:
                    p["page_token"] = token
                s, js = self._get(DATA + "/v2/stocks/bars?" + urllib.parse.urlencode(p))
                if s != 200:
                    ok = False
                    if feed == "sip":
                        err(f"SIP 시세 막힘(HTTP {s} {str(js.get('message', ''))[:80]}), IEX 로 바꿈")
                        self.feed = "iex"
                    else:
                        err(f"시세 조회 실패 HTTP {s}")
                    break
                for k, v in (js.get("bars") or {}).items():
                    out.setdefault(k, []).extend(v)
                token = js.get("next_page_token")
                if not token:
                    break
            if ok:
                return out
        return None


class FakeApi(Api):
    def __init__(self):
        super().__init__()
        random.seed(11)
        self.base = {s: random.uniform(10, 300) for s in UNIVERSE + [BENCH]}

    def calendar(self, a, b):
        out, d = [], datetime.strptime(a, "%Y-%m-%d")
        while d <= datetime.strptime(b, "%Y-%m-%d"):
            if d.weekday() < 5:
                out.append({"date": d.strftime("%Y-%m-%d"), "open": "09:30", "close": "16:00"})
            d += timedelta(days=1)
        return out

    def bars(self, syms, start, end, tf):
        out = {}
        for s in syms:
            rnd = random.Random(hash((s, iso(start), tf)) & 0xffffffff)
            p, rows, t = self.base[s], [], start
            step = timedelta(days=1) if tf == "1Day" else timedelta(minutes=1)
            while t < end:
                if tf == "1Day" and et(t).weekday() >= 5:
                    t += step
                    continue
                o = p
                p *= math.exp(rnd.gauss(0.0003, 0.03 if tf == "1Day" else 0.002))
                rows.append({"t": iso(t), "o": o, "h": max(o, p) * 1.002, "l": min(o, p) * 0.998, "c": p, "v": rnd.randint(100, 9000)})
                t += step
            out[s] = rows
        return out


def et(t):
    return t.astimezone(ET)


# ───────────────────────── 계산 ─────────────────────────
def day_bars(api, days):
    """기간 전체 일봉 {sym: {date: bar}}."""
    a = mk(days[0], "00:00") - timedelta(days=12)
    b = min(datetime.now(timezone.utc) - timedelta(minutes=16), mk(days[-1], "23:59"))
    got = api.bars(UNIVERSE + [BENCH], a, b, "1Day")
    if got is None:
        return None
    out = {}
    for s, rows in got.items():
        for r in rows:
            out.setdefault(s, {})[et(parse_t(r["t"])).strftime("%Y-%m-%d")] = r
    return out


def pick(api, day, cal_row, daily, prev_day):
    """정규장 끝나기 10분 전까지의 1분봉으로 고른다."""
    R = CLOSE_RULES
    op, cl = mk(day, cal_row["open"]), mk(day, cal_row["close"])
    cut = cl - timedelta(minutes=R["pick_before_close_min"])
    mins = api.bars(UNIVERSE, op, cut, "1Min")
    if mins is None:
        return None, []
    cands, seen = [], []
    for s in UNIVERSE:
        bs = [b for b in mins.get(s, []) if parse_t(b["t"]) < cut]
        prev = ((daily.get(s) or {}).get(prev_day) or {}).get("c")
        if len(bs) < 30 or not prev:
            continue
        px = bs[-1]["c"]
        hi, lo = max(b["h"] for b in bs), min(b["l"] for b in bs)
        v = sum(b["v"] for b in bs)
        vw = sum((b["h"] + b["l"] + b["c"]) / 3 * b["v"] for b in bs) / v if v else None
        chg = (px / prev - 1) * 100
        pos = (px - lo) / (hi - lo) if hi > lo else 0
        ok = chg >= R["min_chg"] and vw and px >= vw and pos >= R["range_top"] and px >= R["min_price"]
        row = {"sym": s, "chg": round(chg, 2), "pos": round(pos, 2), "vwap": round(vw, 4) if vw else None, "px": round(px, 4)}
        seen.append(row)
        if ok:
            cands.append(row)
    cands.sort(key=lambda r: -r["chg"])
    return cands[:R["picks"]], seen


def run(api, led):
    today_et = et(datetime.now(timezone.utc)).strftime("%Y-%m-%d")
    cal = api.calendar(START_DATE, min(END_DATE, today_et))
    if cal is None:
        err("장 달력 조회 실패")
        return led
    cal = [c for c in cal if START_DATE <= c["date"] <= END_DATE]
    now = datetime.now(timezone.utc)
    ready = [c for c in cal if mk(c["date"], c["close"]) + timedelta(minutes=SETTLE_MIN) <= now]
    done = {d["d"] for d in led["days"]}
    todo = [c for c in ready if c["date"] not in done]
    nxt = [c for c in cal if c not in ready]
    led["next_due"] = iso(mk(nxt[0]["date"], nxt[0]["close"]) + timedelta(minutes=SETTLE_MIN)) if nxt else None
    if not todo:
        print("새로 계산할 날이 없어요.")
        return led
    daily = day_bars(api, [c["date"] for c in cal])
    if daily is None:
        err("일봉 조회 실패")
        return led
    dates = [c["date"] for c in cal]
    R, slip = CLOSE_RULES, CLOSE_RULES["slip_pct"] / 100
    for c in todo:
        d = c["date"]
        i = dates.index(d)
        if any(d not in (daily.get(s) or {}) for s in [BENCH]):
            err(f"{d} 일봉이 아직 없음, 다음에 다시")
            break
        day = {"d": d, "sold": [], "bought": [], "picks_seen": 0}
        if i == 0:                                         # 시작일: 종가에 $10,000, 사지 않음
            led["cash"] = START_CASH
        else:
            for p in led["pos"]:                           # 1) 어제 산 것을 오늘 시가에 판다
                o = (daily.get(p["sym"]) or {}).get(d, {}).get("o")
                if o is None:
                    err(f"{d} {p['sym']} 시가 없음, 전일 종가로 정리")
                    o = p["buy_close"]
                px = o * (1 - slip)
                led["cash"] += px * p["qty"]
                day["sold"].append({"sym": p["sym"], "qty": p["qty"], "buy": p["buy"], "sell": round(px, 4),
                                    "pl": round((px - p["buy"]) * p["qty"], 2), "pl_pct": round((px / p["buy"] - 1) * 100, 2)})
            led["pos"] = []
            if d < END_DATE:                               # 2) 오늘 종가 무렵에 고르고 종가에 산다
                picks, seen = pick(api, d, c, daily, dates[i - 1])
                if picks is None:
                    err(f"{d} 1분봉 조회 실패, 다음에 다시")
                    led["cash"] = led["days"][-1]["cash_after"] if led["days"] else START_CASH
                    led["pos"] = led["days"][-1]["pos_after"] if led["days"] else []
                    break
                day["picks_seen"] = len(seen)
                eq0 = led["cash"]
                for r in picks:
                    close = (daily.get(r["sym"]) or {}).get(d, {}).get("c")
                    if not close:
                        continue
                    px = close * (1 + slip)
                    qty = math.floor(min(eq0 * R["position_pct"] / 100, led["cash"]) / px)
                    if qty < 1:
                        continue
                    led["cash"] -= qty * px
                    led["pos"].append({"sym": r["sym"], "qty": qty, "buy": round(px, 4), "buy_close": close, "d": d})
                    day["bought"].append({"sym": r["sym"], "qty": qty, "buy": round(px, 4), "chg_at_pick": r["chg"],
                                          "pos_at_pick": r["pos"]})
        eq = led["cash"] + sum(p["qty"] * (daily[p["sym"]][d]["c"]) for p in led["pos"])
        day.update(eq=round(eq, 2), qqq=round(daily[BENCH][d]["c"], 4), cash_after=round(led["cash"], 4),
                   pos_after=[dict(p) for p in led["pos"]])
        led["days"].append(day)
        print(f"{d}: 판 {len(day['sold'])} 산 {[b['sym'] for b in day['bought']]} 자산 {eq:.2f}")
    return led


def summarize(led):
    ds = led["days"]
    if not ds:
        return {}
    q0 = ds[0]["qqq"]
    sells = [s for d in ds for s in d["sold"]]
    return {"days": len(ds), "eq": ds[-1]["eq"], "ret": round((ds[-1]["eq"] / START_CASH - 1) * 100, 2),
            "qqq_ret": round((ds[-1]["qqq"] / q0 - 1) * 100, 2) if q0 else None, "trades": len(sells),
            "win": round(sum(1 for s in sells if s["pl"] > 0) / len(sells) * 100) if sells else None,
            "series": [{"d": d["d"], "eq": d["eq"], "qqq": d["qqq"]} for d in ds]}


def main():
    os.makedirs(OUT, exist_ok=True)
    path = os.path.join(OUT, "close.json")
    try:
        led = json.load(open(path, encoding="utf-8"))
    except (OSError, ValueError):
        led = {}
    if led.get("start") != START_DATE:
        led = {"start": START_DATE, "end": END_DATE, "start_cash": START_CASH, "cash": START_CASH, "pos": [], "days": []}
    if not FAKE and not (KEY and SEC):
        err("D 키가 없어 계산하지 않음")
    else:
        api = FakeApi() if FAKE else Api()
        led = run(api, led)
        led["feed"] = api.feed
        led["calls"] = api.calls
    led["rules"] = CLOSE_RULES
    led["universe"] = UNIVERSE
    led["kind"] = "가상 장부 (주문 없음): 공식 종가에 사고 다음 거래일 공식 시가에 판 것으로 계산"
    led["updated"] = datetime.now(timezone.utc).astimezone(KST).strftime("%Y-%m-%d %H:%M")
    led["summary"] = summarize(led)
    led["errors"] = ERRORS[-10:]
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(led, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, path)
    print(json.dumps(led.get("summary"), ensure_ascii=False)[:600])


if __name__ == "__main__":
    sys.exit(main())
