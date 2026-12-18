#!/usr/bin/env python3
"""한국장 종가매매 가상 장부: 그록 '한국장 종가매매 10분전 알림' 메일의 후보를 참고로 쓴다. 주문은 내지 않는다.

왜 가상 장부인가: 지금 한국장에서 종가에 사는 프로그램이 없고(C는 15:00에 끝, 4종목은 다음 날 시가 주문),
그록 메일은 아직 믿을 만한지 모른다. 그래서 돈은 쓰지 않고 KIS 시세로 "종가에 사서 다음 날 시가에 판다"를
장부에만 적어, 그록 후보를 그대로 따랐을 때와 프로그램 조건으로 한 번 더 거른 때를 나란히 비교한다.

입력: grok_close.json (매일 16:21 예약 작업이 그록 메일 본문만 읽고 brief 가지에 적음. 메일 속 링크는 열지 않음)
  {"date": "YYYY-MM-DD", "received": "HH:MM", "cands": [{"name": "HD현대중공업", "why": "..."}], "market": "..."}
  - received 가 15:30 이후면 그날은 쓰지 않는다 (종가에 살 수 없었던 정보라서).
  - 이름은 data 가지의 symbols_kr.json 으로 종목 코드로 바꾼다. 못 찾은 이름은 기록만 하고 건너뛴다.
  - brief 가지는 다음 날 08:17 예약이 통째로 덮어쓰므로, 받은 파일은 k-close 가지 grok/날짜.json 에 따로 보관한다.

장부 두 개 (각 1,000만 원에서 시작, START_DATE 종가부터)
  그록 그대로 : 그록 후보를 적힌 순서대로 최대 3개.
  그록+조건   : 그록 후보 가운데 15:19 1분봉까지 보고 아래 조건을 모두 넘은 것만.
                전일 종가보다 +1% 이상 · 15:19 가격이 오늘 VWAP 위 · 오늘 고가-저가 범위의 위쪽 30% 안.
  공통: 사는 값 = 그날 공식 종가 +0.1%(불리하게), 종목당 장부 자산의 1/3, 정수 주.
        파는 값 = 다음 거래일 공식 시가 -0.1%. 손절·익절 없음.
        수수료 0.015%(사고팔 때 각각), 거래세 0.20%(팔 때, ETF 제외) — danta.py 와 같은 값.
후보별 성적도 따로 적는다: 다음 날 시가 수익, 다음 날 고가 기준 +2% 닿았는지(그록이 말한 목표).

이미 계산한 날은 바꾸지 않고, 아직 안 한 거래일만 차례로 더한다(예약이 빠져도 다음 실행이 따라잡음).
  K_CLOSE_DIR 기록 폴더(기본 k_out)   GROK_FILE 그록 입력(기본 grok_close.json)   K_FAKE=1 가짜 시세로 돌려 보기
"""
import json
import os
import random
import sys
from datetime import datetime, timedelta, timezone

KST = timezone(timedelta(hours=9))
OUT = os.environ.get("K_CLOSE_DIR", "k_out")
GROK_FILE = os.environ.get("GROK_FILE", "grok_close.json")
DATA_DIR = os.environ.get("DATA_DIR", "data")
FAKE = os.environ.get("K_FAKE") == "1"

START_DATE = "2026-12-17"     # 그록 메일을 처음 넣은 날(12/17 메일부터 장부에 적음)
START_CASH = 10_000_000
FEE = 0.00015
TAX = 0.0020
SLIP = 0.001
PICKS = 3
RULES = {"min_chg": 1.0, "range_top": 0.7, "pick_at": 1519, "late_after": "15:30"}
BOOKS = ("그록 그대로", "그록+조건")
REF = "005930"                # 거래일 달력은 삼성전자 일봉으로 본다
ETF_HEADS = ("KODEX", "TIGER", "KBSTAR", "RISE", "ACE", "SOL", "HANARO", "ARIRANG", "KOSEF", "PLUS", "TIMEFOLIO",
             "1Q", "WON", "BNK", "KIWOOM", "TRUSTON", "UNICORN", "마이티", "에셋플러스", "히어로즈", "파워")
NOW = datetime.now(KST)
ERRORS = []


def load(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def save(path, obj):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)


def ymd(d):                       # "2026-12-18" ↔ "20261218"
    return d.replace("-", "") if "-" in d else f"{d[:4]}-{d[4:6]}-{d[6:]}"


# ── 시세: 진짜(KIS, 읽기만) 또는 가짜 ──
class Market:
    def __init__(self):
        self.cache_daily, self.cache_min = {}, {}
        if FAKE:
            self.k = None
            return
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import collect as c
        self.c = c
        orig = c.http

        def http_note(*a, **kw):                   # 연결 오류(HTTP 0)일 때 이유(예외 이름)를 기록에 남긴다
            st, js = orig(*a, **kw)
            if st == 0 and len(ERRORS) < 10:
                ERRORS.append(f"연결 오류 {js.get('msg1', '')} ({str(a[1]).split('?')[0].rsplit('/', 1)[-1]})")
            return st, js
        c.http = http_note
        t = c.read_token() or c.issue_token()
        print("토큰:", t.get("label") if t else None)
        if not t:
            raise SystemExit("KIS 토큰을 받지 못했어요.")
        self.k = c.Kis(t)

    def daily(self, code):
        """최근 약 40일 일봉 {"YYYYMMDD": [open, high, low, close]}"""
        if code in self.cache_daily:
            return self.cache_daily[code]
        out = {}
        if FAKE:
            rnd = random.Random(code)
            p = rnd.randint(20, 300) * 1000
            d = NOW - timedelta(days=40)
            while d.date() <= NOW.date():
                if d.weekday() < 5 and not (d.date() == NOW.date() and NOW.hour * 100 + NOW.minute < 1540):
                    o = int(p * (1 + rnd.gauss(0, 0.01)))
                    c = int(o * (1 + rnd.gauss(0.002, 0.02)))
                    out[d.strftime("%Y%m%d")] = [o, max(o, c) * 1.01, min(o, c) * 0.99, c]
                    p = c
                d += timedelta(days=1)
        else:
            for r in self.c.daily(self.k, code, windows=((40, 0),)):
                out[str(r[0])] = [r[1], r[2], r[3], r[4]]
        self.cache_daily[code] = out
        return out

    def minutes(self, code, date):
        """그날 1분봉 [hhmm, open, high, low, close, vol] (15:19 까지만 쓴다)"""
        key = (code, date)
        if key in self.cache_min:
            return self.cache_min[key]
        bars = []
        if FAKE:
            day = self.daily(code).get(date)
            if day:
                rnd = random.Random(code + date)
                o, h, lo, c = day
                p = o
                for i in range(380):
                    hhmm = (9 + (i // 60)) * 100 + i % 60
                    p = p * (1 + rnd.gauss((c / o - 1) / 380, 0.001))
                    bars.append([hhmm, p, p * 1.001, p * 0.999, p, rnd.randint(100, 5000)])
        else:
            have, hour = {}, "152000"
            for _ in range(6):
                js = self.k.get(self.c.Q + "inquire-time-dailychartprice", "FHKST03010230",
                                {"FID_COND_MRKT_DIV_CODE": "J", "FID_INPUT_ISCD": code, "FID_INPUT_HOUR_1": hour,
                                 "FID_INPUT_DATE_1": date, "FID_PW_DATA_INCU_YN": "N", "FID_FAKE_TICK_INCU_YN": "N"},
                                f"분봉 {code} {date}")
                rows = [r for r in (js or {}).get("output2") or [] if r.get("stck_bsop_date") == date]
                if not rows:
                    break
                for r in rows:
                    b = self.c.bar(r)
                    have[b[0]] = b
                oldest = min(r["stck_cntg_hour"] for r in rows)
                if oldest <= "090000":
                    break
                hour = self.c.prev_minute(oldest)
            bars = [have[h] for h in sorted(have)]
        self.cache_min[key] = bars
        return bars

    def errors(self):
        return [] if FAKE else list(self.k.errors)


# ── 그록 입력 ──
def symbols():
    js = load(os.path.join(DATA_DIR, "symbols_kr.json"), {})
    if FAKE and not js.get("items"):
        return {"SK하이닉스": ("000660", False), "HD현대중공업": ("329180", False), "삼성전자": ("005930", False)}
    out = {}
    for code, name, *_ in js.get("items", []):
        out[name] = (code, name.upper().startswith(ETF_HEADS))
    return out


def norm(s):
    return "".join(str(s).split()).upper()


def find_code(name, table, by_norm):
    if name in table:
        return name, table[name]
    n = norm(name)
    if n in by_norm:
        return by_norm[n], table[by_norm[n]]
    hits = [k for k in by_norm if k.startswith(n) or n.startswith(k)]
    if len(hits) == 1:
        return by_norm[hits[0]], table[by_norm[hits[0]]]
    return None, None


def take_grok():
    """새로 온 grok_close.json 을 검사해서 grok/날짜.json 으로 보관한다."""
    js = load(GROK_FILE, None)
    if not isinstance(js, dict) or not js.get("date"):
        print("새 그록 입력 없음")
        return
    date = str(js["date"])[:10]
    try:
        datetime.strptime(date, "%Y-%m-%d")
    except ValueError:
        ERRORS.append(f"그록 입력 날짜를 못 읽음: {date[:20]}")
        return
    if date < START_DATE or date > NOW.strftime("%Y-%m-%d"):
        print("그록 입력 날짜가 기간 밖:", date)
        return
    path = os.path.join(OUT, "grok", date + ".json")
    if os.path.exists(path):
        print("그록 입력 이미 보관됨:", date)
        return
    cands = []
    for c in (js.get("cands") or [])[:5]:
        if isinstance(c, dict) and c.get("name"):
            cands.append({"name": str(c["name"])[:30], "why": str(c.get("why", ""))[:80]})
    rec = {"date": date, "received": str(js.get("received", ""))[:5], "cands": cands,
           "market": str(js.get("market", ""))[:120], "saved": NOW.strftime("%Y-%m-%d %H:%M")}
    save(path, rec)
    print("그록 입력 보관:", date, [c["name"] for c in cands])


# ── 장부 ──
def buy_cost(px, qty):
    return px * qty * (1 + FEE)


def sell_net(px, qty, etf):
    g = px * qty
    return g - g * FEE - (0 if etf else g * TAX)


def condition(m, code, date, prev_close):
    """15:19 까지의 1분봉으로 조건을 본다. (통과 여부, 설명)"""
    bars = [b for b in m.minutes(code, date) if b[0] <= RULES["pick_at"]]
    if len(bars) < 30 or not prev_close:
        return None, "분봉을 못 받음"
    last = bars[-1][4]
    hi = max(b[2] for b in bars)
    lo = min(b[3] for b in bars)
    vol = sum(b[5] for b in bars)
    vwap = sum(b[4] * b[5] for b in bars) / vol if vol else last
    chg = (last / prev_close - 1) * 100
    pos = (last - lo) / (hi - lo) if hi > lo else 1.0
    ok = chg >= RULES["min_chg"] and last >= vwap and pos >= RULES["range_top"]
    why = f"15:19 {chg:+.1f}% · VWAP {'위' if last >= vwap else '아래'} · 범위 위치 {pos * 100:.0f}%"
    return ok, why


def main():
    os.makedirs(OUT, exist_ok=True)
    take_grok()
    led = load(os.path.join(OUT, "close.json"), None) or {
        "start": START_DATE, "start_cash": START_CASH, "done": "",
        "books": {b: {"cash": START_CASH, "pos": [], "trades": []} for b in BOOKS}, "days": [], "signals": []}
    m = Market()
    cal = sorted(d for d in m.daily(REF) if d >= ymd(START_DATE))
    today = NOW.strftime("%Y%m%d")
    if today in cal and NOW.hour * 100 + NOW.minute < 1540:
        cal.remove(today)                          # 오늘 장이 끝나기 전에는 오늘을 계산하지 않는다
    todo = [d for d in cal if d > led["done"]]
    table = symbols()
    by_norm = {norm(k): k for k in table}
    print("계산할 거래일:", todo or "없음")

    for d in todo:
        day = {"date": ymd(d), "grok": None, "books": {}}
        # 1) 어제 산 것 오늘 시가에 판다
        for b in BOOKS:
            bk = led["books"][b]
            sold = []
            for p in bk["pos"]:
                row = m.daily(p["code"]).get(d)
                if not row:
                    ERRORS.append(f"{p['name']} {ymd(d)} 시가 없음 → 다음 실행에서 다시")
                    continue
                px = row[0] * (1 - SLIP)
                net = sell_net(px, p["qty"], p["etf"])
                ret = net / buy_cost(p["buy"], p["qty"]) - 1
                bk["cash"] += net
                t = {"name": p["name"], "code": p["code"], "buy_date": p["date"], "sell_date": ymd(d),
                     "buy": round(p["buy"]), "sell": round(px), "qty": p["qty"], "ret": round(ret * 100, 2)}
                bk["trades"].append(t)
                sold.append(t)
            bk["pos"] = [p for p in bk["pos"] if not any(s["code"] == p["code"] for s in sold)]
            day["books"][b] = {"sold": sold}
        # 어제 후보 성적 채우기
        for s in led["signals"]:
            if s.get("next") is None and s["date"] < ymd(d) and s.get("close"):
                row = m.daily(s["code"]).get(d)
                if row:
                    s["next"] = {"open_ret": round((row[0] / s["close"] - 1) * 100, 2),
                                 "high_ret": round((row[1] / s["close"] - 1) * 100, 2)}
                    s["hit2"] = row[1] >= s["close"] * 1.02
        # 2) 그록 후보를 종가에 산다
        g = load(os.path.join(OUT, "grok", ymd(d) + ".json"), None)
        picks = {b: [] for b in BOOKS}
        if not g:
            day["grok"] = {"note": "그록 메일 없음"}
        elif g.get("received", "") >= RULES["late_after"]:
            day["grok"] = {"received": g.get("received"), "note": "15:30 뒤에 받아서 안 씀"}
        else:
            rows = []
            for c in g["cands"]:
                name, hit = find_code(c["name"], table, by_norm)
                if not hit:
                    rows.append({"name": c["name"], "code": None, "note": "종목 이름을 못 찾음"})
                    continue
                code, etf = hit
                dd = m.daily(code)
                prevs = [k for k in dd if k < d]
                prev_close = dd[max(prevs)][3] if prevs else None
                close = dd.get(d, [None] * 4)[3]
                ok, why = condition(m, code, d, prev_close)
                rows.append({"name": name, "code": code, "etf": etf, "close": close, "cond": ok, "cond_why": why})
                led["signals"].append({"date": ymd(d), "name": name, "code": code, "close": close, "cond": ok,
                                       "next": None, "hit2": None})
            day["grok"] = {"received": g.get("received"), "cands": rows, "market": g.get("market", "")}
            usable = [r for r in rows if r.get("code") and r.get("close")]
            picks["그록 그대로"] = usable[:PICKS]
            picks["그록+조건"] = [r for r in usable if r["cond"]][:PICKS]
        for b in BOOKS:
            bk = led["books"][b]
            equity = bk["cash"]                    # 판 뒤라 보유가 없으면 현금이 곧 자산
            bought = []
            for r in picks[b]:
                px = r["close"] * (1 + SLIP)
                qty = int(min(bk["cash"], equity / PICKS) // (px * (1 + FEE)))
                if qty <= 0:
                    continue
                bk["cash"] -= buy_cost(px, qty)
                p = {"name": r["name"], "code": r["code"], "etf": r["etf"], "qty": qty, "buy": px, "date": ymd(d)}
                bk["pos"].append(p)
                bought.append({"name": r["name"], "qty": qty, "buy": round(px)})
            value = bk["cash"] + sum(p["qty"] * (m.daily(p["code"]).get(d, [0, 0, 0, p["buy"]])[3]) for p in bk["pos"])
            day["books"][b].update({"bought": bought, "equity": round(value)})
        led["days"].append(day)
        led["done"] = d
        print(ymd(d), {b: day["books"][b]["equity"] for b in BOOKS}, "그록:", day["grok"].get("note") or
              [c["name"] for c in day["grok"]["cands"]])

    # 요약
    summ = {}
    for b in BOOKS:
        bk = led["books"][b]
        tr = bk["trades"]
        eq = led["days"][-1]["books"][b]["equity"] if led["days"] else START_CASH
        summ[b] = {"equity": eq, "ret": round((eq / START_CASH - 1) * 100, 2), "trades": len(tr),
                   "win": round(sum(1 for t in tr if t["ret"] > 0) / len(tr) * 100) if tr else None,
                   "avg": round(sum(t["ret"] for t in tr) / len(tr), 2) if tr else None,
                   "holding": [p["name"] for p in bk["pos"]]}
    sig = [s for s in led["signals"] if s.get("next")]
    summ["후보 성적"] = {"count": len(sig),
                       "avg_open": round(sum(s["next"]["open_ret"] for s in sig) / len(sig), 2) if sig else None,
                       "hit2_pct": round(sum(1 for s in sig if s["hit2"]) / len(sig) * 100) if sig else None}
    led["summary"] = summ
    led["rules"] = dict(RULES, picks=PICKS, slip_pct=SLIP * 100, fee_pct=FEE * 100, tax_pct=TAX * 100,
                        books=list(BOOKS), start=START_DATE, start_cash=START_CASH)
    led["updated"] = NOW.strftime("%Y-%m-%d %H:%M")
    led["errors"] = (ERRORS + m.errors())[-20:]
    led["fake"] = FAKE
    save(os.path.join(OUT, "close.json"), led)
    print(json.dumps(summ, ensure_ascii=False))
    for e in led["errors"]:
        print("확인 필요:", e)


if __name__ == "__main__":
    main()
