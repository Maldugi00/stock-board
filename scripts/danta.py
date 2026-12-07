#!/usr/bin/env python3
"""단타 실험 — 실제 시세로 판단하고, 돈만 가상(시작 1,000만원)으로 매매한다.

하루 흐름 (한국 시각)
  09:52  후보 고르기: 내 종목·관심 종목 + 시가총액 상위 200개 중 오늘 거래대금 상위 6개
  10:00  09:00~09:59 1분봉으로 '오전 박스'(고가·저가)를 잡는다
  10:00~11:30  15초 남짓마다 현재가를 보고 아래 규칙으로 가상 매매
  11:30  남은 보유는 전부 판다 → 하루 결과를 기록한다

매매 규칙 (한 번 정하면 실험 기간 동안 바꾸지 않는다)
  사기:  현재가가 오전 박스 고가를 넘고(돌파), 그 위 1.5% 안쪽이며, 오늘 평균 체결가(VWAP) 위,
         직전 확인 때보다 올랐을 때. 11:15 이후 새로 사지 않는다. 동시에 최대 3종목, 한 종목에 하루 2번까지.
  팔기:  산 값 대비 -1% (손절) / +1.5% (익절) / +1% 넘었다가 +0.2%로 되돌아오면 (본전 지키기) /
         VWAP 아래로 내려가면 / 11:30
  하루 목표: 오늘 시작 자산 대비 +2% 되면 전부 팔고 그날 매매 끝. -2% 되면 마찬가지로 끝.
  비용: 수수료 사고팔 때 각 0.015%, 팔 때 거래세 0.20%(ETF 면제), 체결은 불리하게 1호가 밀린 값.

- 조회 API만 쓴다. 주문·계좌 API는 부르지 않는다. 키·토큰은 출력하지 않는다.
- DANTA_FAKE=1 이면 가짜 시세와 빠른 시계로 하루를 돌려 본다(시험용).
"""
import json
import math
import os
import random
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

KST = timezone(timedelta(hours=9))
OUT = os.environ.get("DANTA_DIR", "danta_out")
FAKE = os.environ.get("DANTA_FAKE") == "1"
CONFIG = os.environ.get("CONFIG", "config/stocks.json")
BRANCH = os.environ.get("DANTA_BRANCH", "danta-test" if FAKE else "danta")

START_CASH = 10_000_000
PLANNED_DAYS = 21
FEE = 0.00015
TAX = 0.0020
MAX_POS = 3
MAX_ENTRY_PER_CODE = 2
TOP_N = 6
SCAN_N = 200
STOP = 0.010
TAKE = 0.015
TRAIL_ON = 0.010
TRAIL_KEEP = 0.002
CHASE = 0.015
DAY_TARGET = 0.02
DAY_LIMIT = -0.02
COOLDOWN = 600            # 손절한 종목은 10분 쉬었다 본다(초)
T_SCAN, T_OPEN, T_LAST_BUY, T_CLOSE, T_END = "0952", "1000", "1115", "1129", "1130"
TICK_SEC = 15
PUSH_SEC = 60


# ───────────────────────── 시계 ─────────────────────────
class Clock:
    """진짜 시계. 가짜 모드에서는 sleep 할 때 시각만 앞으로 민다."""

    def __init__(self):
        self.fake_now = datetime.now(KST).replace(hour=9, minute=55, second=0, microsecond=0) if FAKE else None

    def now(self):
        return self.fake_now if FAKE else datetime.now(KST)

    def hm(self):
        return self.now().strftime("%H%M")

    def sleep(self, sec):
        if FAKE:
            self.fake_now += timedelta(seconds=sec)
        else:
            time.sleep(max(0, sec))

    def until(self, hhmm):
        t = self.now()
        target = t.replace(hour=int(hhmm[:2]), minute=int(hhmm[2:]), second=0, microsecond=0)
        if target > t:
            self.sleep((target - t).total_seconds())


CLOCK = Clock()


def ts():
    return CLOCK.now().strftime("%H:%M:%S")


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


def push(force=False):
    """danta 가지에 최신 한 벌을 올린다. (GitHub Actions 안에서만)"""
    tok, repo = os.environ.get("GH_TOKEN"), os.environ.get("GITHUB_REPOSITORY")
    if not tok or not repo:
        return
    if not force and time.time() - _last_push[0] < PUSH_SEC:
        return
    _last_push[0] = time.time()
    cmd = ('cd "$D" && rm -rf .git && git init -q -b "$B" && git config user.name "github-actions[bot]" && '
           'git config user.email "41898282+github-actions[bot]@users.noreply.github.com" && git add -A && '
           'git commit -q -m "단타 실험 $(TZ=Asia/Seoul date \'+%Y-%m-%d %H:%M\')" && '
           'git push -q -f "https://x-access-token:${GH_TOKEN}@github.com/${GITHUB_REPOSITORY}.git" "$B"')
    r = subprocess.run(["bash", "-c", cmd], env=dict(os.environ, D=OUT, B=BRANCH), capture_output=True, text=True)
    if r.returncode != 0:
        print("저장 실패:", (r.stderr or "")[-200:].replace(tok, "***"))


# ───────────────────────── 시세 ─────────────────────────
def tick_size(price, etf=False):
    if etf:
        return 1 if price < 2000 else 5
    for lim, t in ((2000, 1), (5000, 5), (20000, 10), (50000, 50), (200000, 100), (500000, 500)):
        if price < lim:
            return t
    return 1000


class RealFeed:
    def __init__(self):
        import collect as c
        self.c = c
        t = c.read_token() or c.issue_token()
        if not t:
            raise SystemExit("토큰을 받지 못했어요.")
        self.k = c.Kis(t)
        self.today = CLOCK.now().strftime("%Y%m%d")

    def quote(self, code):
        c = self.c
        js = self.k.get(c.Q + "inquire-price", "FHKST01010100", {"FID_COND_MRKT_DIV_CODE": "J", "FID_INPUT_ISCD": code}, f"현재가 {code}")
        o = (js or {}).get("output") or {}
        if not o or not c.num(o.get("stck_prpr"), int):
            return None
        vol, val = c.num(o.get("acml_vol"), int), c.num(o.get("acml_tr_pbmn"), int)
        price = c.num(o.get("stck_prpr"), int)
        return {"price": price, "pct": c.num(o.get("prdy_ctrt")), "open": c.num(o.get("stck_oprc"), int),
                "high": c.num(o.get("stck_hgpr"), int), "low": c.num(o.get("stck_lwpr"), int), "vol": vol, "value": val,
                "vwap": round(val / vol, 1) if vol else price, "upper": c.num(o.get("stck_mxpr"), int),
                "vi": str(o.get("vi_cls_code") or "N") not in ("N", "", "0"), "halt": str(o.get("temp_stop_yn") or "N") == "Y",
                "name": o.get("hts_kor_isnm") or ""}

    def opening_bars(self, code):
        """오늘 09:00~09:59 1분봉 [hhmm, 시, 고, 저, 종, 량]"""
        c, have = self.c, {}
        for hour in ("095900", "092900"):
            js = self.k.get(c.Q + "inquire-time-itemchartprice", "FHKST03010200",
                            {"FID_COND_MRKT_DIV_CODE": "J", "FID_INPUT_ISCD": code, "FID_INPUT_HOUR_1": hour,
                             "FID_PW_DATA_INCU_YN": "N", "FID_ETC_CLS_CODE": ""}, f"분봉 {code}")
            for r in (js or {}).get("output2") or []:
                if r.get("stck_bsop_date") == self.today:
                    b = c.bar(r)
                    if 900 <= b[0] <= 959:
                        have[b[0]] = b
        return [have[h] for h in sorted(have)]

    def scan_pool(self):
        """시가총액 상위 보통주 (관리·정지·스팩·우선주 제외)"""
        try:
            import screen
            keep, _, _ = screen.universe()
        except Exception as e:
            print("전체 종목 파일 실패:", type(e).__name__)
            return []
        keep.sort(key=lambda r: -r["cap"])
        return [{"code": r["code"], "name": r["name"], "etf": False} for r in keep[:SCAN_N]]

    def errors(self):
        return self.k.errors[-5:]


class FakeFeed:
    """시험용: 종목마다 그럴듯하게 움직이는 가짜 가격."""

    def __init__(self):
        random.seed(int(os.environ.get("DANTA_SEED", "7")))
        self.st = {}

    def _s(self, code):
        if code not in self.st:
            base = random.choice([4200, 18500, 61000, 132000, 245000])
            drift = random.gauss(0.00004, 0.00012)
            self.st[code] = {"p": base, "prev": base, "drift": drift, "vol": 0, "val": 0, "hi": base, "lo": base, "last_t": None}
            self._advance(code, 900)
        return self.st[code]

    def _advance(self, code, hhmm_now):
        s = self.st[code]
        t0 = s["last_t"] or 900
        mins = max(0, (hhmm_now // 100 * 60 + hhmm_now % 100) - (t0 // 100 * 60 + t0 % 100))
        for _ in range(mins * 4):
            s["p"] = max(100, s["p"] * (1 + s["drift"] + random.gauss(0, 0.0012)))
            q = random.randint(50, 600)
            s["vol"] += q
            s["val"] += q * s["p"]
            s["hi"], s["lo"] = max(s["hi"], s["p"]), min(s["lo"], s["p"])
        s["last_t"] = hhmm_now

    def quote(self, code):
        s = self._s(code)
        self._advance(code, int(CLOCK.hm()))
        s["p"] *= 1 + random.gauss(s["drift"] / 4, 0.0006)
        p = int(s["p"])
        return {"price": p, "pct": round((p / s["prev"] - 1) * 100, 2), "open": s["prev"], "high": int(max(s["hi"], p)),
                "low": int(min(s["lo"], p)), "vol": s["vol"], "value": int(s["val"]), "vwap": round(s["val"] / max(1, s["vol"]), 1),
                "upper": int(s["prev"] * 1.3), "vi": False, "halt": False, "name": ""}

    def opening_bars(self, code):
        s = self._s(code)
        base = s["prev"]
        out, p = [], base
        for m in range(60):
            o = p
            p = p * (1 + s["drift"] * 4 + random.gauss(0, 0.002))
            out.append([900 + m, int(o), int(max(o, p) * 1.001), int(min(o, p) * 0.999), int(p), random.randint(1000, 9000)])
        s["p"] = p
        return out

    def scan_pool(self):
        return [{"code": f"9{i:05d}", "name": f"가짜종목{i}", "etf": False} for i in range(30)]

    def errors(self):
        return []


# ───────────────────────── 장부 ─────────────────────────
def buy_fill(price, etf):
    return price + tick_size(price, etf)


def sell_fill(price, etf):
    return max(1, price - tick_size(price, etf))


def sell_net(px, qty, etf):
    gross = px * qty
    return gross - gross * FEE - (0 if etf else gross * TAX)


class Day:
    def __init__(self, feed, state):
        self.feed = feed
        self.state = state
        self.date = CLOCK.now().strftime("%Y-%m-%d")
        self.start_equity = state["equity"]
        self.cash = state["equity"]
        self.pos = {}           # code → {qty, entry, cost, peak, t, name, etf}
        self.trades = []        # 끝난 매매
        self.events = []        # 판단 기록 (최신이 뒤)
        self.curve = []         # [hh:mm, 자산]
        self.cands = {}         # code → 후보 정보
        self.entries = {}       # code → 오늘 산 횟수
        self.cool = {}          # code → 다시 볼 수 있는 시각(epoch)
        self.last_px = {}
        self.status = "준비"
        self.stage = "scan"
        self.reason_end = ""
        self.ticks = 0

    # 기록
    def log(self, kind, code, text):
        name = self.cands.get(code, {}).get("name", code) if code else ""
        self.events.append({"t": ts(), "k": kind, "code": code, "name": name, "msg": text})
        self.events = self.events[-300:]
        print(f"[{ts()}] {kind} {name} {text}")

    def equity(self):
        """현금 + 보유 종목을 지금 팔았을 때 받을 돈"""
        e = self.cash
        for code, p in self.pos.items():
            px = self.cands[code].get("price") or p["entry"]
            e += sell_net(sell_fill(px, p["etf"]), p["qty"], p["etf"])
        return e

    def day_ret(self):
        return self.equity() / self.start_equity - 1

    # 후보
    def pick(self):
        cfg = json.load(open(CONFIG, encoding="utf-8"))
        base = [{"code": s["code"], "name": s["name"], "etf": s.get("type") == "etf", "src": "내 종목" if s["group"] == "mine" else "관심"}
                for s in cfg.get("stocks", []) if s.get("group") in ("mine", "watch")]
        mine = {b["code"] for b in base}
        self.stage = "scan"
        self.status = "후보 고르는 중"
        self.write()
        pool = [p for p in self.feed.scan_pool() if p["code"] not in mine]
        scored = []
        for p in pool:
            q = self.feed.quote(p["code"])
            if not q or q["halt"]:
                continue
            if q["price"] < 2000 or not (0.5 <= q["pct"] <= 15):
                continue
            scored.append((q["value"], p, q))
        scored.sort(key=lambda x: -x[0])
        top = [dict(p, src="거래대금 상위", value=v) for v, p, q in scored[:TOP_N]]
        for c in base + top:
            self.cands[c["code"]] = dict(c, state="대기", note="")
        self.log("후보", None, f"내 종목·관심 {len(base)}개 + 거래대금 상위 {len(top)}개 = {len(self.cands)}개를 지켜봅니다 "
                               f"(시가총액 상위 {len(pool)}개 중 상승률 0.5~15%·2,000원 이상에서 골랐어요)")

    def opening_box(self):
        self.stage = "box"
        live_any = False
        for code, cd in self.cands.items():
            bars = self.feed.opening_bars(code)
            if len(bars) >= 20:
                live_any = True
                cd["orh"] = max(b[2] for b in bars)
                cd["orl"] = min(b[3] for b in bars)
                cd["state"] = "돌파 대기"
            else:
                cd["state"] = "제외"
                cd["note"] = "오전 분봉 부족"
        return live_any

    # 판단
    def refresh(self):
        for code, cd in self.cands.items():
            q = self.feed.quote(code)
            if not q:
                continue
            cd.update(price=q["price"], pct=q["pct"], vwap=q["vwap"], upper=q["upper"], vi=q["vi"], halt=q["halt"])
            if not cd.get("name") and q.get("name"):
                cd["name"] = q["name"]

    def try_exit(self, code, force_reason=None):
        p, cd = self.pos[code], self.cands[code]
        px = cd["price"]
        p["peak"] = max(p["peak"], px)
        r = px / p["entry"] - 1
        why = force_reason
        if not why:
            if r <= -STOP:
                why = f"손절 (산 값 대비 {r*100:+.2f}%)"
            elif r >= TAKE:
                why = f"익절 (산 값 대비 {r*100:+.2f}%)"
            elif p["peak"] / p["entry"] - 1 >= TRAIL_ON and r <= TRAIL_KEEP:
                why = f"본전 지키기 (최고 {(p['peak']/p['entry']-1)*100:+.2f}%까지 갔다가 되돌림)"
            elif px < cd["vwap"] * 0.998:
                why = f"VWAP {cd['vwap']:,.0f}원 아래로 내려감"
        if not why:
            return
        fill = sell_fill(px, p["etf"])
        got = sell_net(fill, p["qty"], p["etf"])
        pnl = got - p["cost"]
        self.cash += got
        self.trades.append({"code": code, "name": cd["name"], "qty": p["qty"], "buy_t": p["t"], "buy": p["entry"], "sell_t": ts(),
                            "sell": fill, "pnl": round(pnl), "ret": round(pnl / p["cost"] * 100, 2), "why": why, "buy_why": p["why"]})
        del self.pos[code]
        cd["state"] = "매도 완료"
        if "손절" in why or "VWAP" in why:
            self.cool[code] = CLOCK.now().timestamp() + COOLDOWN
        self.log("매도", code, f"{p['qty']}주 {fill:,}원 · {why} · 손익 {pnl:+,.0f}원")

    def try_entry(self, code):
        cd = self.cands[code]
        if cd.get("state") == "제외" or "orh" not in cd or code in self.pos:
            return
        px, orh = cd.get("price"), cd["orh"]
        prev = self.last_px.get(code)
        if not px:
            return
        if self.entries.get(code, 0) >= MAX_ENTRY_PER_CODE:
            cd["state"], cd["note"] = "오늘 끝", "하루 2번 매매함"
            return
        if CLOCK.now().timestamp() < self.cool.get(code, 0):
            cd["state"], cd["note"] = "쉬는 중", "손절 뒤 10분 대기"
            return
        if cd.get("vi") or cd.get("halt"):
            cd["state"], cd["note"] = "보류", "변동성 완화장치·정지"
            return
        if px <= orh:
            cd["state"], cd["note"] = "돌파 대기", f"박스 고가까지 {(orh/px-1)*100:.2f}%"
            return
        if px > orh * (1 + CHASE):
            cd["state"], cd["note"] = "너무 오름", f"박스 고가보다 {(px/orh-1)*100:.1f}% 위"
            return
        if px <= cd["vwap"]:
            cd["state"], cd["note"] = "보류", "VWAP 아래"
            return
        if cd.get("upper") and px >= cd["upper"] * 0.95:
            cd["state"], cd["note"] = "보류", "상한가 근처"
            return
        if prev is None or px <= prev:
            cd["state"], cd["note"] = "조건 충족", "오름세 확인 기다림"
            return
        if len(self.pos) >= MAX_POS or CLOCK.hm() >= T_LAST_BUY:
            cd["state"], cd["note"] = "조건 충족", "자리 없음" if len(self.pos) >= MAX_POS else "11:15 이후 신규 매수 안 함"
            return
        fill = buy_fill(px, cd["etf"])
        budget = min(self.cash, self.start_equity / MAX_POS)
        qty = int(budget // (fill * (1 + FEE)))
        if qty < 1:
            cd["note"] = "현금 부족"
            return
        cost = fill * qty * (1 + FEE)
        self.cash -= cost
        why = f"박스 고가 {orh:,}원 돌파 · VWAP {cd['vwap']:,.0f}원 위 · 직전 {prev:,}→{px:,}원 상승"
        self.pos[code] = {"qty": qty, "entry": fill, "cost": cost, "peak": fill, "t": ts(), "name": cd["name"], "etf": cd["etf"], "why": why}
        self.entries[code] = self.entries.get(code, 0) + 1
        cd["state"], cd["note"] = "보유", ""
        self.log("매수", code, f"{qty}주 {fill:,}원 ({cost:,.0f}원) · {why}")

    def close_all(self, why):
        for code in list(self.pos):
            self.try_exit(code, force_reason=why)

    def step(self):
        self.ticks += 1
        self.refresh()
        self.stage = "manage"
        for code in list(self.pos):
            self.try_exit(code)
        r = self.day_ret()
        if r >= DAY_TARGET:
            self.close_all("하루 목표 +2% 도달")
            self.finish("목표 달성", f"{ts()} 하루 목표 +2%에 도달해 매매를 끝냈어요")
            return False
        if r <= DAY_LIMIT:
            self.close_all("하루 손실 한도 -2% 도달")
            self.finish("손실 한도", f"{ts()} 하루 손실 한도 -2%에 닿아 매매를 끝냈어요")
            return False
        self.stage = "entry"
        for code in self.cands:
            self.try_entry(code)
        for code, cd in self.cands.items():
            if cd.get("price"):
                self.last_px[code] = cd["price"]
        hm = CLOCK.now().strftime("%H:%M")
        if not self.curve or self.curve[-1][0] != hm:
            self.curve.append([hm, round(self.equity())])
        else:
            self.curve[-1][1] = round(self.equity())
        return True

    # 마감
    def finish(self, status, why):
        self.status = status
        self.stage = "done"
        self.reason_end = why
        hm = CLOCK.now().strftime("%H:%M")
        eq = round(self.equity())
        if not self.curve or self.curve[-1][0] != hm:
            self.curve.append([hm, eq])
        else:
            self.curve[-1][1] = eq
        self.log("마감", None, why)

    def report(self):
        end = round(self.equity())
        wins = [t for t in self.trades if t["pnl"] > 0]
        cost = sum(t["buy"] * t["qty"] * FEE + t["sell"] * t["qty"] * FEE + (0 if self.cands.get(t["code"], {}).get("etf") else t["sell"] * t["qty"] * TAX)
                   for t in self.trades)
        return {"date": self.date, "n": len(self.state["days"]) + 1, "start": round(self.start_equity), "end": end,
                "pnl": end - round(self.start_equity), "pct": round((end / self.start_equity - 1) * 100, 2),
                "trades": len(self.trades), "wins": len(wins), "cost": round(cost), "status": self.status, "why": self.reason_end,
                "best": max(self.trades, key=lambda t: t["pnl"], default=None), "worst": min(self.trades, key=lambda t: t["pnl"], default=None)}

    def write(self):
        pos = []
        for code, p in self.pos.items():
            px = self.cands[code].get("price") or p["entry"]
            pos.append({"code": code, "name": p["name"], "qty": p["qty"], "entry": p["entry"], "price": px, "t": p["t"],
                        "ret": round((px / p["entry"] - 1) * 100, 2), "stop": round(p["entry"] * (1 - STOP)),
                        "take": round(p["entry"] * (1 + TAKE)), "peak": p["peak"], "why": p["why"]})
        save("live.json", {"date": self.date, "updated": CLOCK.now().strftime("%Y-%m-%d %H:%M:%S"), "fake": FAKE,
                           "status": self.status, "stage": self.stage, "ticks": self.ticks,
                           "start": round(self.start_equity), "equity": round(self.equity()), "cash": round(self.cash),
                           "ret": round(self.day_ret() * 100, 3), "positions": pos, "curve": self.curve,
                           "cands": [dict(code=k, **{x: v.get(x) for x in ("name", "src", "etf", "price", "pct", "vwap", "orh", "orl", "state", "note")})
                                     for k, v in self.cands.items()],
                           "trades": self.trades, "events": self.events[-120:], "day_n": len(self.state["days"]) + 1,
                           "planned": PLANNED_DAYS, "errors": self.feed.errors()})


# ───────────────────────── 실행 ─────────────────────────
def new_state():
    return {"start_cash": START_CASH, "equity": START_CASH, "planned": PLANNED_DAYS, "began": None, "days": [],
            "rules": {"stop": STOP, "take": TAKE, "trail_on": TRAIL_ON, "trail_keep": TRAIL_KEEP, "chase": CHASE,
                      "day_target": DAY_TARGET, "day_limit": DAY_LIMIT, "max_pos": MAX_POS, "fee": FEE, "tax": TAX,
                      "top_n": TOP_N, "hours": "10:00~11:30"}}


def check():
    """실제 연결 점검만 한다 (기록·매매 없음)."""
    f = RealFeed()
    q = f.quote("005930")
    print("현재가 005930:", "OK" if q else "실패", (q or {}).get("price"), "VWAP", (q or {}).get("vwap"))
    bars = f.opening_bars("005930")
    print("오늘 09시대 1분봉:", len(bars), "개", bars[:1], bars[-1:])
    pool = f.scan_pool()
    print("시가총액 상위 후보 풀:", len(pool), "개", [p["name"] for p in pool[:5]])
    if pool:
        t0 = time.time()
        got = [f.quote(p["code"]) for p in pool[:10]]
        print("후보 10개 현재가:", sum(1 for g in got if g), "개 성공,", round(time.time() - t0, 1), "초")
    print("조회 오류:", f.errors())


def main():
    if os.environ.get("DANTA_CHECK") == "1":
        return check()
    os.makedirs(OUT, exist_ok=True)
    state = load("state.json", None) or new_state()
    today = CLOCK.now().strftime("%Y-%m-%d")
    if any(d["date"] == today for d in state["days"]):
        print("오늘은 이미 끝났어요.")
        return
    if len(state["days"]) >= state.get("planned", PLANNED_DAYS):
        print(f"실험 기간({PLANNED_DAYS}거래일)이 끝났어요.")
        return
    if not FAKE and CLOCK.now().weekday() >= 5:
        print("주말이에요.")
        return
    if not FAKE and CLOCK.hm() >= T_END:
        print("오늘 운영 시간이 지났어요.")
        return

    feed = FakeFeed() if FAKE else RealFeed()
    day = Day(feed, state)
    day.status = "대기"
    day.stage = "wait"
    day.write()
    push(force=True)

    CLOCK.until(T_SCAN)
    day.pick()
    day.write()
    push(force=True)

    CLOCK.until(T_OPEN)
    day.status = "오전 박스 계산"
    if not day.opening_box():
        day.status = "휴장"
        day.stage = "done"
        day.log("휴장", None, "오늘 분봉이 없어 휴장일로 보고 쉬었어요")
        day.write()
        push(force=True)
        return
    for code, cd in day.cands.items():
        if "orh" in cd:
            day.log("박스", code, f"09:00~09:59 고가 {cd['orh']:,}원 · 저가 {cd['orl']:,}원")
    day.status = "운영 중"

    while True:
        loop_start = time.time()
        if CLOCK.hm() >= T_CLOSE:
            day.refresh()
            day.close_all("11:30 운영 시간 끝")
            r = day.day_ret() * 100
            day.finish("마감", f"11:30 운영 시간이 끝나 남은 보유를 정리했어요 (오늘 {r:+.2f}%)")
            break
        if not day.step():
            break
        day.write()
        push()
        spent = time.time() - loop_start
        CLOCK.sleep(TICK_SEC if FAKE else max(2, TICK_SEC - spent))

    rep = day.report()
    if state["began"] is None:
        state["began"] = today
    state["days"].append({k: rep[k] for k in ("date", "n", "start", "end", "pnl", "pct", "trades", "wins", "cost", "status")})
    state["equity"] = rep["end"]
    save(f"days/{today}.json", dict(rep, trades_list=day.trades, curve=day.curve, events=day.events,
                                     cands=[dict(code=k, name=v.get("name"), src=v.get("src"), orh=v.get("orh")) for k, v in day.cands.items()]))
    save("state.json", state)
    day.write()
    push(force=True)
    print(f"오늘 결과: {rep['pct']:+.2f}% ({rep['pnl']:+,}원), 매매 {rep['trades']}번, 이긴 매매 {rep['wins']}번")


if __name__ == "__main__":
    main()
