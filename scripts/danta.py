#!/usr/bin/env python3
"""단타 실험 — 실제 시세로 판단하고, 돈만 가상(시작 1,000만원)으로 매매한다.

하루 흐름 (한국 시각)
  09:45  후보 고르기: 내 종목·관심 종목 + 후보 풀(어제 미리 줄여 둔 60개, 없으면 시가총액 상위 200개) 중 거래대금 상위 6개
  10:00  09:00~09:59 1분봉으로 '오전 박스'(고가·저가)를 잡는다
  10:00~11:30  실시간 시세(웹소켓, 몇 초 간격)로 A·B 두 계좌가 각자 규칙대로 가상 매매
  11:30  남은 보유는 전부 판다 → 하루 결과 기록 → 내일 후보 풀 60개를 미리 골라 둔다

A 계좌 규칙 (12/10부터 약한 하락 규칙만 더함)
  사기:  현재가가 오전 박스 고가를 넘고(돌파), 그 위 1.5% 안쪽이며, 오늘 평균 체결가(VWAP) 위,
         직전 확인 때보다 올랐을 때. 11:15 이후 새로 사지 않는다. 동시에 최대 5종목(한 종목에 자산의 1/5, 12/8 하루만 3종목·1/3), 한 종목에 하루 2번까지.
  팔기:  -1% 손절 / +1.5% 익절 / +1% 넘었다가 +0.2%로 되돌면 본전 지키기 / VWAP 아래 / 11:30
  하루:  시작 자산 대비 +2% 또는 -2%면 전부 팔고 끝.
B 계좌 = A 규칙 + 아래 4가지 (2026-12-09부터, 같은 시세로 나란히)
  시간 손절(산 뒤 25분 안에 +0.5%를 못 넘기면 매도) / 신규 매수 11:00까지 /
  하루 수익 지키기(+1.2%를 찍은 뒤 +0.6%까지 밀리면 마감) / 레버리지 ETF는 한 번에 1개 /
  여러 종목이 같은 순간 조건을 채우면 거래대금이 큰 종목부터
  장세 판단(2026-12-09부터, 10:00 매매 직전 코스피·코스닥 기준):
    강한 상승 = 두 지수 모두 전일 대비 +1.0% 이상이고 시가 위 → 하루 목표 +3%(+1.0%~) / +4%(+1.5%~) / +5%(+2.0%~)
    강한 하락 = 둘 중 하나라도 -1.0% 이하이고 그 지수가 시가 아래 → 그날 B는 매매하지 않는다(신호는 놓친 신호로만 기록)
약한 하락(2026-12-10부터, A·B 공통): 10:00에 코스피·코스닥이 둘 다 전일 대비 마이너스면
    그날은 동시 보유 5 → 3종목(한 종목 크기는 1/5 그대로), 박스 고가 위 추격 한도 1.5% → 0.8%.
B 추가(2026-12-10부터):
    다시 사기 = 그날 이미 산 종목은 처음 산 값보다 높을 때만 다시 산다.
    지켜보기 조건(기록만, 매매·결과에 영향 없음) = 오전 박스 폭 8% 넘음 또는 VWAP보다 2.5% 넘게 위에서 산 매수에 표시만 하고
    '이 조건이었다면 피했을 손익'을 따로 모은다.
C 계좌 = 탐색 계좌(2026-12-11부터. 12/10 하루는 주도주 돌파 규칙이었음). 규칙을 미리 정하지 않고 기록으로 만들어 간다.
    사는 방법 4가지(돌파·눌림·급등·반등)를 함께 시험, 동시 10종목(1/10씩), 11:20까지.
    후보는 아침 뉴스·당일 급등·거래량 급증·거래대금 상위에서 장중에도 계속 보충하고, 어느 출처가 나은지 견준다.
    미국장 반영 방식은 9가지(US_TESTS, 12/18에 그록 메일의 국내 영향 판단 '그록' 추가)를 같은 신호로 동시에 견주고, 8일·60건이 넘게 쌓인 뒤 처음 방식('종합')보다
    평균이 0.1%p 이상 나은 것이 있으면 그 방식으로 바꾼다.
    처음 방식: 아침 브리핑이 남긴 간밤 미국 지수(필라델피아 반도체 50%·나스닥 30%·S&P500 20%로 섞음)에 따라
    한 종목에 넣는 돈을 강세(+1% 이상) 100% / 보통 80% / 약세(-1% 이하) 50% 로 조절하고, 강세 테마 종목을 먼저 산다.
    오후(13:30~15:00, 새로 사기 14:40까지)에 한 번 더 매매하고, 규칙은 오전·오후 따로 만든다.
    나온 신호는 자리와 상관없이 모두 다섯 가지 파는 방법으로 가상 추적해 lab.json 에 쌓는다.
    한 방법의 기록이 3일·20건을 넘으면 파는 방법을 평균이 가장 좋은 것으로 바꾸고, 그래도 평균이 손실이면 그 방법을 쉰다(최소 1개는 유지).
    안전장치는 하루 -4% 마감과 11:30 정리뿐이다.
놓친 신호: 모든 계좌, 조건은 채웠지만 자리(또는 레버리지 제한) 때문에 못 산 매수를
  '샀다면'으로 가상 추적해서 같은 팔기 규칙으로 결과를 남긴다(장부에는 넣지 않는다).
비용: 수수료 사고팔 때 각 0.015%, 팔 때 거래세 0.20%(ETF 면제), 체결은 불리하게 1호가 밀린 값.

개장 지연일(LATE_OPEN): 새해 첫 거래일처럼 장이 늦게 열리는 날은 오전 시각만 그만큼 통째로 늦춘다. 오후(13:20~)와 매매 규칙은 그대로.
  2027-01-04 = 10:00 개장 → 10:45 후보, 10:00~10:59 박스, 11:00~12:30 매매. 그날 기록에는 day_type "개장 지연일" 이 붙는다.

- 조회 API와 실시간 시세만 쓴다. 주문·계좌 API는 부르지 않는다. 키·토큰은 출력하지 않는다.
- DANTA_FAKE=1 이면 가짜 시세와 빠른 시계로 하루를 돌려 본다(시험용, DANTA_FAKE_DATE=2027-01-04 처럼 날짜를 정할 수 있다). DANTA_CHECK=1 은 연결 점검만.
"""
import copy
import json
import os
import queue
import random
import subprocess
import sys
import threading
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
TOP_N = 6
SCAN_N = 200
POOL_N = 60
MAX_ENTRY_PER_CODE = 2
COOLDOWN = 600            # 손절·VWAP 이탈한 종목은 10분 쉬었다 본다(초)

# 장이 늦게 열리는 날 {날짜: 늦어지는 분}. 없는 날은 SHIFT 가 0 이라 모든 시각이 원래 그대로다.
LATE_OPEN = {"2027-01-04": 60}   # 새해 첫 거래일 10:00 개장(마감 15:30 그대로)
RUN_DATE = (os.environ.get("DANTA_FAKE_DATE") if FAKE else None) or datetime.now(KST).strftime("%Y-%m-%d")
SHIFT = LATE_OPEN.get(RUN_DATE, 0)
MARK = {"day_type": "개장 지연일"} if SHIFT else {}   # 그날 기록(live·days·state)에 붙는 표시


def late(hhmm, mins=None):
    """오전 시각 "HHMM" 을 개장이 늦은 만큼 미룬다."""
    m = int(hhmm[:2]) * 60 + int(hhmm[2:]) + (SHIFT if mins is None else mins)
    return f"{m // 60:02d}{m % 60:02d}"


def colon(hhmm):
    return f"{hhmm[:2]}:{hhmm[2:]}"


T_MKT, T_BOX = late("0900"), late("0959")   # 장 시작, 오전 박스의 마지막 1분봉
T_SCAN, T_OPEN, T_CLOSE, T_END = late("0945"), late("1000"), late("1129"), late("1130")
TICK_WS, TICK_REST = 0.5, 15   # 실시간이면 0.5초마다 판단 (조회·저장은 옆 실(thread)에서 해서 판단을 막지 않는다)
TICK_MIN = 0.05           # 한 번 판단한 뒤 최소로 쉬는 시간(초)
STALE_SEC = 30            # 실시간 체결이 이만큼 없으면 옆에서 조회로 한 번 더 확인
WRITE_SEC = 1             # live.json 은 1초에 한 번만 쓴다
PUSH_SEC = 60
FLAG_SEC = 300            # 실시간일 때도 상한가·VI·정지 여부는 5분마다 조회로 확인

AB_RESTART = "2026-12-15"   # A·B 2차: 이날부터 새 1,000만원으로 다시 시작 (1차 기록은 state["round1"])
AB2 = {"first_buy": late("1030"),  # 10:00~10:30 매수 안 함 (그 사이 신호는 '놓친 신호'로 기록)
       "vwap_max": 0.025,    # VWAP보다 2.5% 넘게 위면 안 삼
       "confirm": 10}        # 박스 고가 위에서 10초 넘게 버틴 뒤에만 삼
RULES = {
    "A": {"stop": 0.010, "take": 0.015, "trail_on": 0.010, "trail_keep": 0.002, "chase": 0.015,
          "day_target": 0.02, "day_limit": -0.02, "max_pos": 5, "last_buy": late("1100"),
          "time_stop": None, "protect": None, "lev_max": None, "rank": False, "slots": 5,
          "weak": {"max_pos": 3, "chase": 0.008}, **AB2},
    "B": {"stop": 0.010, "take": 0.015, "trail_on": 0.010, "trail_keep": 0.002, "chase": 0.015,
          "day_target": 0.02, "day_limit": -0.02, "max_pos": 5, "last_buy": late("1100"),
          "time_stop": [25, 0.005], "protect": [0.012, 0.006], "lev_max": 1, "rank": True,
          "regime": {"up": [[2.0, 0.05], [1.5, 0.04], [1.0, 0.03]], "down": -1.0}, "slots": 5,
          "weak": {"max_pos": 3, "chase": 0.008}, "reentry_high": True, "watch2": {"box_w": 0.08}, **AB2},
    "C": {"stop": 0.010, "take": None, "chase": 0.015, "day_target": None, "day_limit": -0.04, "max_pos": 10, "slots": 10,
          "last_buy": late("1120"), "time_stop": None, "protect": None, "lev_max": None, "rank": True, "wide": True, "explore": True},
}
EXITS = {                 # C 탐색: 파는 방법 (모두 11:30 정리)
    "짧게": {"stop": 0.007, "take": 0.010, "no_vwap": True},
    "기본": {"stop": 0.010, "take": 0.015, "no_vwap": True},
    "길게": {"stop": 0.015, "take": 0.030, "no_vwap": True},
    "추적": {"stop": 0.010, "trail": [0.015, 0.008], "be": [0.008, 0.003], "no_vwap": True},
    "끝까지": {"stop": 0.030, "no_vwap": True},
}
METHODS = {"돌파": "추적", "눌림": "기본", "급등": "추적", "반등": "기본"}   # 사는 방법 → 처음 쓰는 파는 방법
LAB_DAYS, LAB_N = 3, 20   # 이만큼 쌓여야 규칙을 바꾼다
MAX_CANDS = 40            # 실시간 구독 한도
NEWS = os.environ.get("DANTA_NEWS", "danta_news.json")
SRC_MAX = {"아침 뉴스": 3, "강세 테마": 4, "당일 급등": 5, "거래량 급증": 4, "장중 보충": 5}   # C 후보 출처별 최대 개수
US_MIX = {"sox": 0.5, "nasdaq": 0.3, "sp500": 0.2}
US_NAME = {"sox": "필라델피아 반도체", "nasdaq": "나스닥", "sp500": "S&P500"}
SCOUT_N = 400             # 시가총액 상위 몇 개까지 훑나
SCOUT_AM, SCOUT_PM = (late("0945"), late("1110")), ("1320", "1430")
T_PM_PREP, T_PM_OPEN, T_PM_LAST, T_PM_CLOSE = "1320", "1330", "1440", "1500"
C_EXTRA = 8


# ───────────────────────── 시계 ─────────────────────────
class Clock:
    """진짜 시계. 가짜 모드에서는 sleep 할 때 시각만 앞으로 민다."""

    def __init__(self):
        self.fake_now = datetime.strptime(RUN_DATE, "%Y-%m-%d").replace(hour=9, minute=44, tzinfo=KST) if FAKE else None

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


def minutes_between(t1, t2):
    a, b = [int(x[:2]) * 60 + int(x[3:5]) + int(x[6:8]) / 60 for x in (t1, t2)]
    return b - a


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
    """기록 가지(danta)에 최신 한 벌을 올린다. (GitHub Actions 안에서만)
    평소에는 옆 실에서 올려 판단을 멈추지 않고, force 이면 앞선 올리기가 끝나길 기다렸다가 바로 올린다."""
    tok, repo = os.environ.get("GH_TOKEN"), os.environ.get("GITHUB_REPOSITORY")
    if not tok or not repo:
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


class Live:
    """한투 실시간 체결가(H0STCNT0)를 웹소켓으로 받아 종목별 최신값을 들고 있는다. 실패하면 조용히 꺼진다."""
    WS = {"모의투자": "ws://ops.koreainvestment.com:31000", "실전": "ws://ops.koreainvestment.com:21000"}

    def __init__(self, c, tok):
        self.c, self.tok = c, tok
        self.data, self.lock = {}, threading.Lock()
        self.state, self.reason, self.msgs = "꺼짐", "", 0
        self.codes = []
        self.loop = self.ws = self.key = None

    def add(self, code):
        """장중에 종목 하나를 더 구독한다."""
        if code in self.codes or len(self.codes) >= 40:
            return
        self.codes.append(code)
        if self.loop and self.ws:
            import asyncio
            asyncio.run_coroutine_threadsafe(self.ws.send(self.sub(code)), self.loop)

    def drop(self, code):
        """구독을 그만둔다."""
        if code not in self.codes:
            return
        self.codes.remove(code)
        if self.loop and self.ws:
            import asyncio
            asyncio.run_coroutine_threadsafe(self.ws.send(self.sub(code, "2")), self.loop)

    def sub(self, code, kind="1"):
        return json.dumps({"header": {"approval_key": self.key, "custtype": "P", "tr_type": kind, "content-type": "utf-8"},
                           "body": {"input": {"tr_id": "H0STCNT0", "tr_key": code}}})

    def approval(self):
        st, js = self.c.http("POST", self.tok["base"] + "/oauth2/Approval", {"content-type": "application/json; charset=utf-8"},
                             {"grant_type": "client_credentials", "appkey": self.c.APP_KEY, "secretkey": self.c.APP_SECRET})
        key = js.get("approval_key") if isinstance(js, dict) else None
        if not key:
            self.reason = f"접속키 발급 실패 HTTP {st}"
        return key

    def start(self, codes):
        self.codes = list(dict.fromkeys(codes))[:40]
        try:
            import websockets  # noqa: F401
        except ImportError:
            self.reason = "websockets 패키지 없음"
            return False
        key = self.approval()
        if not key:
            return False
        print(f"::add-mask::{key}")
        self.state = "연결 중"
        threading.Thread(target=self._run, args=(key,), daemon=True).start()
        for _ in range(30):
            if self.state in ("연결됨", "꺼짐"):
                break
            time.sleep(0.5)
        return self.state == "연결됨"

    def _run(self, key):
        import asyncio
        import websockets

        async def go():
            self.key, self.loop = key, asyncio.get_running_loop()
            url = self.WS.get(self.tok.get("label"), self.WS["모의투자"])
            for attempt in range(20):
                try:
                    async with websockets.connect(url, ping_interval=None, max_size=None, open_timeout=15) as ws:
                        for code in list(self.codes):
                            await ws.send(self.sub(code))
                            await asyncio.sleep(0.2)
                        self.ws = ws
                        self.state = "연결됨"
                        async for raw in ws:
                            if isinstance(raw, bytes):
                                raw = raw.decode("utf-8", "replace")
                            if raw[:1] in "01":
                                self._tick(raw)
                            elif "PINGPONG" in raw:
                                await ws.send(raw)
                            elif '"rt_cd":"1"' in raw.replace(" ", ""):
                                self.reason = raw[:160]
                except Exception as e:
                    self.reason = f"{type(e).__name__}: {str(e)[:120]}"
                    self.state = "재연결"
                    await asyncio.sleep(min(30, 2 + attempt * 3))
            self.state = "꺼짐"

        asyncio.run(go())

    def _tick(self, raw):
        parts = raw.split("|", 3)
        if len(parts) < 4 or parts[1] != "H0STCNT0":
            return
        f = parts[3].split("^")
        try:
            n = max(1, int(parts[2]))
        except ValueError:
            n = 1
        width = len(f) // n if n else len(f)
        for i in range(n):
            r = f[i * width:(i + 1) * width]
            if len(r) < 15:
                continue
            try:
                q = {"price": int(r[2]), "pct": float(r[5]), "vwap": float(r[6]), "open": int(r[7]), "high": int(r[8]),
                     "low": int(r[9]), "vol": int(r[13]), "value": int(r[14]), "at": time.time()}
            except ValueError:
                continue
            with self.lock:
                self.data[r[0]] = q
            self.msgs += 1

    def get(self, code, max_age=30):
        with self.lock:
            q = self.data.get(code)
        return dict(q) if q and time.time() - q["at"] <= max_age else None


class RealFeed:
    def __init__(self):
        import collect as c
        self.c = c
        t = c.read_token() or c.issue_token()
        if not t:
            raise SystemExit("토큰을 받지 못했어요.")
        self.k = c.Kis(t)
        self.tok = t
        self.today = CLOCK.now().strftime("%Y%m%d")
        self.live = None
        self.flags = {}       # code → (조회 시각, 조회 결과)
        self.ws_hits = self.rest_hits = 0
        self.want, self.want_lock, self.bg = set(), threading.Lock(), None

    def rest(self, code, k=None):
        c = self.c
        js = (k or self.k).get(c.Q + "inquire-price", "FHKST01010100", {"FID_COND_MRKT_DIV_CODE": "J", "FID_INPUT_ISCD": code}, f"현재가 {code}")
        o = (js or {}).get("output") or {}
        if not o or not c.num(o.get("stck_prpr"), int):
            return None
        vol, val = c.num(o.get("acml_vol"), int), c.num(o.get("acml_tr_pbmn"), int)
        price = c.num(o.get("stck_prpr"), int)
        q = {"price": price, "pct": c.num(o.get("prdy_ctrt")), "open": c.num(o.get("stck_oprc"), int),
             "high": c.num(o.get("stck_hgpr"), int), "low": c.num(o.get("stck_lwpr"), int), "vol": vol, "value": val,
             "vwap": round(val / vol, 1) if vol else price, "upper": c.num(o.get("stck_mxpr"), int), "volr": c.num(o.get("prdy_vrss_vol_rate")),
             "vi": str(o.get("vi_cls_code") or "N") not in ("N", "", "0"), "halt": str(o.get("temp_stop_yn") or "N") == "Y",
             "name": o.get("hts_kor_isnm") or ""}
        self.flags[code] = (time.time(), q)
        return q

    def start_live(self, codes):
        self.live = Live(self.c, self.tok)
        ok = self.live.start(codes)
        print("실시간 시세:", "연결됨" if ok else f"안 됨 ({self.live.reason})")
        return ok

    def live_ok(self):
        return bool(self.live and self.live.state == "연결됨")

    def _ask(self, code):
        with self.want_lock:
            self.want.add(code)
        if self.bg is None:       # 조회 전용 실: 판단 실은 조회를 기다리지 않는다
            self.bg = threading.Thread(target=self._bg_run, daemon=True)
            self.bg.start()

    def _bg_run(self):
        k = self.c.Kis(self.k.t)
        while True:
            with self.want_lock:
                code = self.want.pop() if self.want else None
            if not code:
                time.sleep(0.1)
                continue
            try:
                self.rest(code, k)
            except Exception as ex:
                print("조회 오류:", type(ex).__name__, str(ex)[:100])
            self.rest_hits += 1
            self.k.calls += 1
            self.k.errors.extend(k.errors)
            k.errors.clear()

    def quote_now(self, code):
        """준비 단계용: 기다려서라도 지금 시세를 받는다."""
        q = self.live.get(code) if self.live_ok() else None
        if not q:
            self.rest_hits += 1
            return self.rest(code)
        at, fl = self.flags.get(code, (0, None))
        if not fl or time.time() - at > FLAG_SEC:
            fl = self.rest(code) or fl or {}
        for k in ("upper", "vi", "halt", "name"):
            q[k] = fl.get(k) if fl else None
        return q

    def quote(self, code):
        """판단에 쓸 시세. 실시간 체결을 먼저 쓰고, 조회는 옆 실에 맡긴다(기다리지 않음)."""
        now = time.time()
        live = self.live_ok()
        w = self.live.get(code, max_age=10 ** 9) if live else None
        at, fl = self.flags.get(code, (0, None))
        if not fl or now - at > (FLAG_SEC if live else TICK_REST):
            self._ask(code)       # 상한가·VI·정지 여부, 또는 실시간이 안 될 때의 시세
        if w and now - w["at"] > STALE_SEC:
            self._ask(code)       # 체결이 한동안 없으면 조회로도 확인
        if w and (not fl or w["at"] >= at):
            q = w
            self.ws_hits += 1
        elif fl:
            q = dict(fl)
        else:
            return None           # 아직 시세가 없다 → 다음 판단 때 본다
        for k in ("upper", "vi", "halt", "name"):
            q[k] = fl.get(k) if fl else None
        return q

    def opening_bars(self, code):
        """오늘 장 시작 뒤 첫 한 시간(보통 09:00~09:59) 1분봉 [hhmm, 시, 고, 저, 종, 량]"""
        c, have = self.c, {}
        for hour in (T_BOX + "00", late("0929") + "00"):
            js = self.k.get(c.Q + "inquire-time-itemchartprice", "FHKST03010200",
                            {"FID_COND_MRKT_DIV_CODE": "J", "FID_INPUT_ISCD": code, "FID_INPUT_HOUR_1": hour,
                             "FID_PW_DATA_INCU_YN": "N", "FID_ETC_CLS_CODE": ""}, f"분봉 {code}")
            for r in (js or {}).get("output2") or []:
                if r.get("stck_bsop_date") == self.today:
                    b = c.bar(r)
                    if int(T_MKT) <= b[0] <= int(T_BOX):
                        have[b[0]] = b
        return [have[h] for h in sorted(have)]

    def master_pool(self):
        """시가총액 상위 보통주 (관리·정지·스팩·우선주 제외)"""
        try:
            import screen
            keep, _, _ = screen.universe()
        except Exception as e:
            print("전체 종목 파일 실패:", type(e).__name__)
            return []
        keep.sort(key=lambda r: -r["cap"])
        return [{"code": r["code"], "name": r["name"], "etf": False} for r in keep[:SCAN_N]]

    def scan_pool(self):
        pool = load("pool.json", None)
        if pool and pool.get("codes"):
            print(f"후보 풀: {pool['date']}에 골라 둔 {len(pool['codes'])}개")
            return [dict(p, etf=False) for p in pool["codes"]], f"{pool['date']} 거래대금 상위 {len(pool['codes'])}개"
        return self.master_pool(), f"시가총액 상위 {SCAN_N}개"

    def index(self, code, name):
        try:
            x = self.c.index(self.k, code, name)
        except Exception as e:
            print("지수 실패:", name, type(e).__name__)
            return None
        return {"name": name, "pct": x["pct"], "price": x["price"], "open": x["open"]} if x and x.get("price") else None

    def errors(self):
        return self.k.errors[-5:]

    def stats(self):
        lv = self.live
        return {"feed": "실시간" if self.live_ok() else "조회", "ws_state": lv.state if lv else "안 씀", "ws_reason": (lv.reason if lv else "")[:160],
                "ws_msgs": lv.msgs if lv else 0, "ws_hits": self.ws_hits, "rest_hits": self.rest_hits, "api_calls": self.k.calls}


class FakeFeed:
    """시험용: 종목마다 그럴듯하게 움직이는 가짜 가격."""

    def __init__(self):
        random.seed(int(os.environ.get("DANTA_SEED", "7")))
        self.st = {}
        self.calls = 0

    def _s(self, code):
        if code not in self.st:
            base = random.choice([4200, 18500, 61000, 132000, 245000])
            drift = random.gauss(0.00004, 0.00012)
            self.st[code] = {"p": base, "prev": base, "drift": drift, "vol": 0, "val": 0, "hi": base, "lo": base, "last_t": None}
            self._advance(code, int(T_MKT))
        return self.st[code]

    def _advance(self, code, hhmm_now):
        s = self.st[code]
        t0 = s["last_t"] or int(T_MKT)
        mins = max(0, (hhmm_now // 100 * 60 + hhmm_now % 100) - (t0 // 100 * 60 + t0 % 100))
        for _ in range(mins * 4):
            s["p"] = max(100, s["p"] * (1 + s["drift"] + random.gauss(0, 0.0012)))
            q = random.randint(50, 600)
            s["vol"] += q
            s["val"] += q * s["p"]
            s["hi"], s["lo"] = max(s["hi"], s["p"]), min(s["lo"], s["p"])
        s["last_t"] = hhmm_now

    def quote(self, code):
        self.calls += 1
        s = self._s(code)
        self._advance(code, int(CLOCK.hm()))
        s["p"] *= 1 + random.gauss(s["drift"] / 4, 0.0005)
        p = int(s["p"])
        return {"price": p, "pct": round((p / s["prev"] - 1) * 100, 2), "open": s["prev"], "high": int(max(s["hi"], p)),
                "low": int(min(s["lo"], p)), "vol": s["vol"], "value": int(s["val"]), "vwap": round(s["val"] / max(1, s["vol"]), 1),
                "upper": int(s["prev"] * 1.3), "vi": False, "halt": False, "name": ""}

    def quote_now(self, code):
        return self.quote(code)

    def opening_bars(self, code):
        s = self._s(code)
        out, p = [], s["prev"]
        for m in range(60):
            o = p
            p = p * (1 + s["drift"] * 4 + random.gauss(0, 0.002))
            out.append([int(T_MKT) + m, int(o), int(max(o, p) * 1.001), int(min(o, p) * 0.999), int(p), random.randint(1000, 9000)])
        s["p"] = p
        return out

    def master_pool(self):
        return [{"code": f"9{i:05d}", "name": f"가짜종목{i}", "etf": False} for i in range(30)]

    def scan_pool(self):
        return self.master_pool(), "가짜 종목 30개"

    def start_live(self, codes):
        return False

    def live_ok(self):
        return False

    def index(self, code, name):
        m = os.environ.get("DANTA_MARKET", "")
        pct = {"up": 1.6, "up2": 2.3, "down": -1.4}.get(m, random.gauss(0, 0.6))
        return {"name": name, "pct": round(pct, 2), "price": 100 * (1 + pct / 100), "open": 100 * (1 + pct / 200)}

    def errors(self):
        return []

    def stats(self):
        return {"feed": "가짜", "ws_state": "안 씀", "ws_reason": "", "ws_msgs": 0, "ws_hits": 0, "rest_hits": self.calls, "api_calls": self.calls}


# ───────────────────────── 계산 ─────────────────────────
def buy_fill(price, etf):
    return price + tick_size(price, etf)


def sell_fill(price, etf):
    return max(1, price - tick_size(price, etf))


def sell_net(px, qty, etf):
    gross = px * qty
    return gross - gross * FEE - (0 if etf else gross * TAX)


def net_ret(buy, sell, etf):
    """1주 기준, 비용을 모두 뺀 수익률"""
    return sell_net(sell, 1, etf) / (buy * (1 + FEE)) - 1


def is_lev(cd):
    return bool(cd.get("etf")) and "레버리지" in (cd.get("name") or "")


# ───────────────────────── 계좌 ─────────────────────────
class Book:
    """한 계좌(A 또는 B)의 장부와 규칙."""

    def __init__(self, name, rules, start_equity, day):
        self.name, self.r, self.day = name, rules, day
        self.start_equity = start_equity
        self.cash = start_equity
        self.pos, self.trades = {}, []
        self.entries, self.cool = {}, {}
        self.ghosts, self.ghost_done = {}, []
        self.ghost_entries = {}
        self.first_px = {}
        self.above = {}           # 박스 고가 위로 올라선 시각
        self.active = True
        self.status, self.reason_end = "운영 중", ""
        self.peak_ret = 0.0
        self.curve = []
        self.end_hm = colon(T_END)
        self.skip = None          # 쉬는 날이면 그 이유

    def log(self, kind, code, text):
        self.day.log(kind, code, text, self.name)

    def equity(self):
        e = self.cash
        for code, p in self.pos.items():
            px = self.day.cands[code].get("price") or p["entry"]
            e += sell_net(sell_fill(px, p["etf"]), p["qty"], p["etf"])
        return e

    def ret(self):
        return self.equity() / self.start_equity - 1

    # 팔기 규칙 (보유·놓친 신호 공통)
    def exit_reason(self, p, cd):
        r, px = p.get("rules") or self.r, cd["price"]
        p["peak"] = max(p["peak"], px)
        g = px / p["entry"] - 1
        if g <= -r["stop"]:
            return f"손절 (산 값 대비 {g*100:+.2f}%)"
        if r.get("take") and g >= r["take"]:
            return f"익절 (산 값 대비 {g*100:+.2f}%)"
        pk = p["peak"] / p["entry"] - 1
        if r.get("trail_on") and pk >= r["trail_on"] and g <= r["trail_keep"]:
            return f"본전 지키기 (최고 {pk*100:+.2f}%까지 갔다가 되돌림)"
        tr = r.get("trail")
        if tr and pk >= tr[0] and px <= p["peak"] * (1 - tr[1]):
            return f"추적 익절 (최고 {pk*100:+.2f}%에서 {tr[1]*100:.1f}% 밀림 · 산 값 대비 {g*100:+.2f}%)"
        be = r.get("be")
        if be and pk >= be[0] and g <= be[1]:
            return f"본전 보호 (최고 {pk*100:+.2f}%까지 갔다가 되돌림)"
        if not r.get("no_vwap") and cd.get("vwap") and px < cd["vwap"] * 0.998:
            return f"VWAP {cd['vwap']:,.0f}원 아래로 내려감"
        ts_rule = r.get("time_stop")
        if ts_rule and minutes_between(p["t"], ts()) >= ts_rule[0] and p["peak"] / p["entry"] - 1 < ts_rule[1]:
            return f"시간 손절 ({ts_rule[0]}분 동안 +{ts_rule[1]*100:.1f}%를 못 넘김)"
        return None

    def sell(self, code, why):
        p, cd = self.pos[code], self.day.cands[code]
        fill = sell_fill(cd["price"], p["etf"])
        got = sell_net(fill, p["qty"], p["etf"])
        pnl = got - p["cost"]
        self.cash += got
        self.trades.append({"code": code, "name": cd["name"], "qty": p["qty"], "buy_t": p["t"], "buy": p["entry"], "sell_t": ts(),
                            "sell": fill, "pnl": round(pnl), "ret": round(pnl / p["cost"] * 100, 2), "why": why, "buy_why": p["why"]})
        if p.get("w2"):
            self.trades[-1]["w2"] = p["w2"]
        del self.pos[code]
        if self.name == "A":
            cd["state"] = "매도 완료"
        if "손절" in why or "VWAP" in why:
            self.cool[code] = CLOCK.now().timestamp() + COOLDOWN
        self.log("매도", code, f"{p['qty']}주 {fill:,}원 · {why} · 손익 {pnl:+,.0f}원")

    def manage(self):
        for code in list(self.pos):
            why = self.exit_reason(self.pos[code], self.day.cands[code])
            if why:
                self.sell(code, why)
        for code in list(self.ghosts):
            g, cd = self.ghosts[code], self.day.cands[code]
            why = self.exit_reason(g, cd)
            if why:
                self.close_ghost(code, why)

    def close_ghost(self, code, why):
        g, cd = self.ghosts.pop(code), self.day.cands[code]
        fill = sell_fill(cd["price"], g["etf"])
        nr = net_ret(g["entry"], fill, g["etf"])
        size = self.start_equity / self.r["slots"]
        self.ghost_done.append({"code": code, "name": cd["name"], "buy_t": g["t"], "buy": g["entry"], "sell_t": ts(), "sell": fill,
                                "ret": round(nr * 100, 2), "pnl": round(size * nr), "why": why, "blocked": g["blocked"]})
        self.log("놓침", code, f"못 산 매수였다면 {fill:,}원에 {why} → {nr*100:+.2f}% (자산 1/{self.r['slots']} 기준 {size*nr:+,.0f}원)")

    def eligible(self, code):
        """규칙상 지금 사도 되는가. (자리·레버리지 제한은 빼고 본다) → (참/거짓, 상태, 메모)"""
        r, cd = self.r, self.day.cands[code]
        if not self.active or cd.get("state") == "제외" or "orh" not in cd or code in self.pos:
            return False, None, None
        if cd.get("c_only") and not r.get("wide"):
            return False, None, None
        px, orh = cd.get("price"), cd["orh"]
        prev = self.day.last_px.get(code)
        if not px:
            return False, None, None
        if px > orh:              # 박스 고가 위에 머문 시간을 잰다
            self.above.setdefault(code, CLOCK.now().timestamp())
        else:
            self.above.pop(code, None)
        if self.entries.get(code, 0) >= MAX_ENTRY_PER_CODE:
            return False, "오늘 끝", "하루 2번 매매함"
        fp = self.first_px.get(code)
        if r.get("reentry_high") and fp and px <= fp:
            return False, "재매수 대기", f"처음 산 값 {fp:,}원을 넘어야 다시 삼"
        if CLOCK.now().timestamp() < self.cool.get(code, 0):
            return False, "쉬는 중", "손절 뒤 10분 대기"
        if cd.get("vi") or cd.get("halt"):
            return False, "보류", "변동성 완화장치·정지"
        if px <= orh:
            return False, "돌파 대기", f"박스 고가까지 {(orh/px-1)*100:.2f}%"
        if px > orh * (1 + r["chase"]):
            return False, "너무 오름", f"박스 고가보다 {(px/orh-1)*100:.1f}% 위"
        if px <= (cd.get("vwap") or 0):
            return False, "보류", "VWAP 아래"
        if r.get("min_pct") is not None and (cd.get("pct") or 0) < r["min_pct"]:
            return False, "보류", f"상승률 +{r['min_pct']:.0f}% 미만"
        if r.get("box_max") and cd.get("orl") and orh / cd["orl"] - 1 > r["box_max"]:
            return False, "보류", "오전 박스 폭이 너무 넓음"
        if r.get("vwap_max") and cd.get("vwap") and px > cd["vwap"] * (1 + r["vwap_max"]):
            return False, "보류", "VWAP에서 너무 멂"
        if cd.get("upper") and px >= cd["upper"] * 0.95:
            return False, "보류", "상한가 근처"
        held = CLOCK.now().timestamp() - self.above.get(code, CLOCK.now().timestamp())
        if r.get("confirm") and held < r["confirm"]:
            return False, "돌파 확인 중", f"박스 고가 위 {held:.0f}초째 ({r['confirm']}초 버티면 삼)"
        if prev is None or px <= prev:
            return False, "조건 충족", "오름세 확인 기다림"
        if CLOCK.hm() >= r["last_buy"]:
            return False, "조건 충족", f"{r['last_buy'][:2]}:{r['last_buy'][2:]} 이후 신규 매수 안 함"
        return True, "조건 충족", ""

    def blocked_by(self, code):
        r, cd = self.r, self.day.cands[code]
        if r.get("first_buy") and CLOCK.hm() < r["first_buy"]:
            return f"{r['first_buy'][:2]}:{r['first_buy'][2:]} 전"
        if len(self.pos) >= r["max_pos"]:
            return "자리 없음"
        if r.get("lev_max") and is_lev(cd) and sum(1 for c in self.pos if is_lev(self.day.cands[c])) >= r["lev_max"]:
            return "레버리지 ETF 1개 제한"
        return None

    def buy(self, code):
        cd = self.day.cands[code]
        px, orh, prev = cd["price"], cd["orh"], self.day.last_px.get(code)
        fill = buy_fill(px, cd["etf"])
        budget = min(self.cash, self.start_equity / self.r["slots"])
        qty = int(budget // (fill * (1 + FEE)))
        if qty < 1:
            return False
        cost = fill * qty * (1 + FEE)
        self.cash -= cost
        why = f"박스 고가 {orh:,}원 돌파 · VWAP {cd['vwap']:,.0f}원 위 · 직전 {prev:,}→{px:,}원 상승"
        self.pos[code] = {"qty": qty, "entry": fill, "cost": cost, "peak": fill, "t": ts(), "name": cd["name"], "etf": cd["etf"], "why": why}
        w2 = self.r.get("watch2")
        if w2:
            flags = []
            if cd.get("orl") and orh / cd["orl"] - 1 > w2["box_w"]:
                flags.append(f"박스 폭 {(orh/cd['orl']-1)*100:.1f}%")
            if w2.get("vwap_gap") and cd.get("vwap") and px > cd["vwap"] * (1 + w2["vwap_gap"]):
                flags.append(f"VWAP보다 {(px/cd['vwap']-1)*100:.1f}% 위")
            if flags:
                self.pos[code]["w2"] = " · ".join(flags)
        self.first_px.setdefault(code, fill)
        self.above.pop(code, None)
        self.entries[code] = self.entries.get(code, 0) + 1
        self.log("매수", code, f"{qty}주 {fill:,}원 ({cost:,.0f}원) · {why}")
        return True

    def ghost(self, code, blocked):
        cd = self.day.cands[code]
        if code in self.ghosts or self.ghost_entries.get(code, 0) >= MAX_ENTRY_PER_CODE:
            return
        fill = buy_fill(cd["price"], cd["etf"])
        self.ghosts[code] = {"entry": fill, "peak": fill, "t": ts(), "etf": cd["etf"], "blocked": blocked}
        self.ghost_entries[code] = self.ghost_entries.get(code, 0) + 1
        self.log("놓침", code, f"조건은 채웠지만 {blocked} → 못 산 매수로 {fill:,}원부터 가상 추적")

    def enter(self):
        ok = []
        for code in self.day.cands:
            e, st, note = self.eligible(code)
            if self.name == "A" and st is not None:
                cd = self.day.cands[code]
                if code not in self.pos:
                    cd["state"], cd["note"] = st, note
            if e:
                ok.append(code)
        if self.r.get("rank"):
            ok.sort(key=lambda c: -(self.day.cands[c].get("value") or 0))
        for code in ok:
            blocked = ("하락장세로 쉬는 날" if self.skip else None) or self.blocked_by(code)
            if blocked:
                self.ghost(code, blocked)
            elif self.buy(code) and self.name == "A":
                self.day.cands[code]["state"], self.day.cands[code]["note"] = "보유", ""

    def check_day(self):
        r, x = self.r, self.ret()
        self.peak_ret = max(self.peak_ret, x)
        if r.get("day_target") and x >= r["day_target"]:
            return "목표 달성", f"하루 목표 +{r['day_target']*100:.0f}% 도달"
        if x <= r["day_limit"]:
            return "손실 한도", f"하루 손실 한도 {r['day_limit']*100:.1f}% 도달"
        pr = r.get("protect")
        if pr and self.peak_ret >= pr[0] and x <= pr[1]:
            return "수익 지키기", f"하루 +{self.peak_ret*100:.2f}%까지 갔다가 +{pr[1]*100:.1f}%로 밀림"
        return None

    def stop(self, status, why):
        for code in list(self.pos):
            self.sell(code, why)
        self.active = False
        self.status = status
        self.reason_end = f"{ts()} {why} → 매매를 끝냈어요"
        self.log("마감", None, self.reason_end)

    def step(self):
        if not self.active:
            for code in list(self.ghosts):
                g = self.ghosts[code]
                why = self.exit_reason(g, self.day.cands[code])
                if why:
                    self.close_ghost(code, why)
            return
        self.manage()
        if self.skip:
            self.enter()
            return
        end = self.check_day()
        if end:
            self.stop(*end)
            return
        self.enter()

    def mark_curve(self):
        hm = CLOCK.now().strftime("%H:%M")
        eq = round(self.equity())
        if not self.curve or self.curve[-1][0] != hm:
            self.curve.append([hm, eq])
        else:
            self.curve[-1][1] = eq

    def close(self):
        if self.active and self.skip:
            self.active = False
            self.reason_end = f"{self.skip} — 오늘은 매매하지 않았어요"
        elif self.active:
            for code in list(self.pos):
                self.sell(code, f"{self.end_hm} 운영 시간 끝")
            self.active = False
            self.status = "마감"
            self.reason_end = f"{self.end_hm} 운영 시간이 끝나 남은 보유를 정리했어요 (오늘 {self.ret()*100:+.2f}%)"
            self.log("마감", None, self.reason_end)
        for code in list(self.ghosts):
            self.close_ghost(code, f"{self.end_hm} 운영 시간 끝")
        self.mark_curve()

    def positions_view(self):
        out = []
        for code, p in self.pos.items():
            px = self.day.cands[code].get("price") or p["entry"]
            r = p.get("rules") or self.r
            out.append({"code": code, "name": p["name"], "qty": p["qty"], "entry": p["entry"], "price": px, "t": p["t"],
                        "ret": round((px / p["entry"] - 1) * 100, 2), "stop": round(p["entry"] * (1 - r["stop"])),
                        "take": round(p["entry"] * (1 + r["take"])) if r.get("take") else None, "peak": p["peak"], "why": p["why"]})
        return out

    def ghost_view(self):
        open_ = []
        for code, g in self.ghosts.items():
            px = self.day.cands[code].get("price") or g["entry"]
            open_.append({"code": code, "name": self.day.cands[code]["name"], "t": g["t"], "buy": g["entry"], "price": px,
                          "ret": round((px / g["entry"] - 1) * 100, 2), "blocked": g["blocked"]})
        done = self.ghost_done
        return {"open": open_, "done": done, "n": len(done) + len(open_), "wins": sum(1 for d in done if d["ret"] > 0),
                "pnl": sum(d["pnl"] for d in done)}

    def report(self, n):
        end = round(self.equity())
        wins = [t for t in self.trades if t["pnl"] > 0]
        cost = sum(t["buy"] * t["qty"] * FEE + t["sell"] * t["qty"] * FEE +
                   (0 if self.day.cands.get(t["code"], {}).get("etf") else t["sell"] * t["qty"] * TAX) for t in self.trades)
        gv = self.ghost_view()
        extra = {}
        if self.r.get("watch2"):
            w = [t for t in self.trades if t.get("w2")]
            extra["w2"] = {"n": len(w), "wins": sum(1 for t in w if t["pnl"] > 0), "pnl": sum(t["pnl"] for t in w)}
        return {**extra, "date": self.day.date, "n": n, "start": round(self.start_equity), "end": end, "pnl": end - round(self.start_equity),
                "pct": round((end / self.start_equity - 1) * 100, 2), "trades": len(self.trades), "wins": len(wins), "cost": round(cost),
                "status": self.status, "why": self.reason_end, "peak_pct": round(self.peak_ret * 100, 2),
                "missed": gv["n"], "missed_wins": gv["wins"], "missed_pnl": gv["pnl"],
                "best": max(self.trades, key=lambda t: t["pnl"], default=None), "worst": min(self.trades, key=lambda t: t["pnl"], default=None)}


# ───────────────────────── C 탐색 계좌 ─────────────────────────
def lab_stats(rows):
    """방법별 {n, days, exits: {파는 방법: 평균 %}}"""
    out = {}
    for m in METHODS:
        x = [r for r in rows if r["m"] == m]
        if x:
            out[m] = {"n": len(x), "days": len({r["d"] for r in x}),
                      "exits": {e: round(sum(r["v"][e] for r in x) / len(x), 2) for e in EXITS}}
    return out


def lab_rules(rows):
    """쌓인 기록으로 만든 규칙 {방법: {on, exit}}. 기록이 모자라면 처음 값 그대로."""
    st = lab_stats(rows)
    rules, score = {}, {}
    for m, e0 in METHODS.items():
        s = st.get(m)
        rules[m], score[m] = {"on": True, "exit": e0}, 0.0
        if s and s["days"] >= LAB_DAYS and s["n"] >= LAB_N:
            e = max(EXITS, key=lambda k: s["exits"][k])
            score[m] = s["exits"][e]
            rules[m] = {"on": score[m] > 0, "exit": e}
    if not any(r["on"] for r in rules.values()):
        rules[max(score, key=score.get)]["on"] = True
    return rules


def _lvl(x):
    return 1.0 if x is None else 1.0 if x >= 1 else 0.5 if x <= -1 else 0.8


def _strong(r):
    return (r["usv"].get("score") or 0) >= 1


def late_buy(r):
    """'늦게 사기'의 기준 시각. 보통 10:30, 개장 지연일의 신호는 그만큼 뒤."""
    return colon(late("1030", LATE_OPEN.get(r.get("d", RUN_DATE), 0)))


# 미국장 반영 방식: 신호 하나(r)에 돈을 얼마나(0~1) 넣을지. r 은 {t, th, kr(10시에 두 지수가 시가 위였나), usv{sox,nasdaq,sp500,score}}
US_TESTS = {
    "종합": lambda r: _lvl(r["usv"].get("score")),
    "미반영": lambda r: 1.0,
    "반도체만": lambda r: _lvl(r["usv"].get("sox")),
    "나스닥만": lambda r: _lvl(r["usv"].get("nasdaq")),
    "거꾸로": lambda r: 0.5 if _strong(r) else 1.0 if _lvl(r["usv"].get("score")) == 0.5 else 0.8,
    "국내 확인": lambda r: (1.0 if r.get("kr") else 0.5) if _strong(r) else _lvl(r["usv"].get("score")),
    "늦게 사기": lambda r: (0.0 if r["t"] < late_buy(r) else 1.0) if _strong(r) else _lvl(r["usv"].get("score")),
    "테마 위주": lambda r: (1.0 if r.get("th") else 0.3) if _strong(r) else _lvl(r["usv"].get("score")),
    # 2026-12-18 추가: 그록 '미국 증시 마감 후 일일 브리핑' 메일의 국내 영향 판단(긍정 1 / 중립 0 / 부정 -1)으로 금액 조절.
    # 그록 판단이 없는 날은 '종합'과 같게 계산해서, 그록이 있는 날의 차이만 비교에 남는다.
    "그록": lambda r: GROK_SIZE.get(r["usv"].get("grok"), _lvl(r["usv"].get("score"))),
}
GROK_SIZE = {1: 1.0, 0: 0.8, -1: 0.5}
GROK_TONE = {"긍정": 1, "중립": 0, "부정": -1}
US_DAYS, US_N, US_EDGE = 8, 60, 0.1


def us_stats(rows):
    """미국장 반영 방식별 평균 수익률(%) — 넣은 돈으로 가중, '기본' 팔기 기준"""
    rows = [r for r in rows if r.get("usv")]
    out = {"n": len(rows), "days": len({r["d"] for r in rows}), "avg": {}}
    for k, fn in US_TESTS.items():
        w = [fn(r) for r in rows]
        if rows and sum(w) >= 0.2 * len(rows):
            out["avg"][k] = round(sum(a * r["v"]["기본"] for a, r in zip(w, rows)) / sum(w), 2)
    return out


def us_rule(rows):
    st = us_stats(rows)
    av = st["avg"]
    if st["days"] < US_DAYS or st["n"] < US_N or "종합" not in av:
        return "종합"
    best = max(av, key=av.get)
    return best if av[best] >= av["종합"] + US_EDGE else "종합"


class LabBook(Book):
    """C: 여러 방법을 함께 시험하고, 모든 신호를 자리와 상관없이 가상으로 추적한다."""

    def __init__(self, name, rules, start_equity, day, lab, session="오전"):
        super().__init__(name, rules, start_equity, day)
        self.lab, self.session = lab, session
        self.plan = lab_rules(self.past())
        self.us_rule = us_rule(lab["rows"])
        self.hist, self.shadows, self.rows = {}, [], []
        self.count, self.rest_until = {}, {}

    def theme(self, code):
        return self.day.us["themes"].get(norm(self.day.cands[code].get("name")))

    def us_ctx(self, code, t):
        idx = (self.day.regime or {}).get("idx") or []
        return {"t": t, "th": self.theme(code), "usv": self.day.us["usv"],
                "kr": len(idx) == 2 and all(x["price"] > x["open"] for x in idx)}

    def us_size(self, code):
        return US_TESTS[self.us_rule](self.us_ctx(code, ts())) if self.day.us["usv"] else 1.0

    def past(self):
        return [r for r in self.lab["rows"] if r.get("s", "오전") == self.session]

    def signals(self, code):
        cd, now = self.day.cands[code], CLOCK.now().timestamp()
        px, prev, vw = cd.get("price"), self.day.last_px.get(code), cd.get("vwap")
        if not px or not vw:
            return []
        h = [x for x in self.hist.get(code, []) if now - x[0] <= 300] + [(now, px)]
        self.hist[code] = h
        if cd.get("vi") or cd.get("halt") or (cd.get("upper") and px >= cd["upper"] * 0.95) or prev is None or px <= prev:
            return []
        ps, orh, pct, out = [x[1] for x in h], cd.get("orh"), cd.get("pct") or 0, []
        if orh and orh < px <= orh * 1.015 and px > vw:
            out.append("돌파")
        if pct >= 2 and vw < px <= vw * 1.003 and max(ps) >= px * 1.005:
            out.append("눌림")
        if px > vw and px >= max(ps) and px >= min(ps) * 1.008:
            out.append("급등")
        if px <= vw * 0.985 and px >= min(ps) * 1.005:
            out.append("반등")
        return out

    def track(self):
        for x in list(self.shadows):
            cd = self.day.cands[x["code"]]
            for e, r in EXITS.items():
                if e not in x["v"] and self.exit_reason(dict(x, rules=r), cd):
                    x["v"][e] = self.net(x, cd)
            x["peak"] = max(x["peak"], cd["price"])
            if len(x["v"]) == len(EXITS):
                self.finish(x)

    @staticmethod
    def net(x, cd):
        return round(net_ret(x["entry"], sell_fill(cd["price"], x["etf"]), x["etf"]) * 100, 2)

    def finish(self, x):
        self.shadows.remove(x)
        self.rows.append({"d": self.day.date, "s": self.session, "t": x["t"], "m": x["m"], "src": x["src"], "name": x["name"],
                          "reg": (self.day.regime or {}).get("label"), "us": self.day.us["label"], **self.us_ctx(x["code"], x["t"]), "v": x["v"]})

    def enter(self):
        found = []
        for code in list(self.day.cands):
            for m in self.signals(code):
                found.append((code, m))
        if CLOCK.hm() >= self.r["last_buy"]:
            return
        found.sort(key=lambda x: (self.theme(x[0]) is None, -(self.day.cands[x[0]].get("value") or 0)))   # 강세 테마 먼저
        now = CLOCK.now().timestamp()
        for code, m in found:
            k, cd = (code, m), self.day.cands[code]
            if self.count.get(k, 0) >= MAX_ENTRY_PER_CODE or now < self.rest_until.get(k, 0):
                continue
            self.count[k], self.rest_until[k] = self.count.get(k, 0) + 1, now + COOLDOWN
            fill = buy_fill(cd["price"], cd["etf"])
            self.shadows.append({"code": code, "m": m, "name": cd["name"], "src": cd.get("src"), "entry": fill, "peak": fill,
                                 "t": ts(), "etf": cd["etf"], "v": {}})
            if self.active and self.plan[m]["on"] and code not in self.pos and len(self.pos) < self.r["max_pos"]:
                self.take(code, m, fill)

    def take(self, code, m, fill):
        cd, e = self.day.cands[code], self.plan[m]["exit"]
        qty = int(min(self.cash, self.start_equity / self.r["slots"] * self.us_size(code)) // (fill * (1 + FEE)))
        if qty < 1:
            return
        cost = fill * qty * (1 + FEE)
        self.cash -= cost
        why = f"[{m}] {e} 팔기 · VWAP {cd['vwap']:,.0f}원 · 후보: {cd.get('src')}" + (f" · 테마: {self.theme(code)}" if self.theme(code) else "")
        self.pos[code] = {"qty": qty, "entry": fill, "cost": cost, "peak": fill, "t": ts(), "name": cd["name"], "etf": cd["etf"],
                          "why": why, "rules": EXITS[e]}
        self.entries[code] = self.entries.get(code, 0) + 1
        self.log("매수", code, f"{qty}주 {fill:,}원 ({cost:,.0f}원) · {why}")

    def step(self):
        try:                  # 탐색 쪽 문제로 A·B 가 멈추지 않게
            was = self.active
            super().step()
            self.track()
            if not was:       # 마감 뒤에도 신호 기록은 계속
                self.enter()
        except Exception as ex:
            self.log("오류", None, f"C 탐색 오류 {type(ex).__name__}: {str(ex)[:100]}")

    def close(self):
        super().close()
        for x in list(self.shadows):
            cd = self.day.cands[x["code"]]
            for e in EXITS:
                x["v"].setdefault(e, self.net(x, cd))
            self.finish(x)

    def by(self):
        """미국장·테마별로 나눈 성적 ('기본' 팔기 기준 평균)"""
        rows, out = [r for r in self.past() + self.rows if r.get("us")], {}
        for r in rows:
            for k in ("미국 " + r["us"], "테마 종목" if r.get("th") else "테마 아님"):
                out.setdefault(k, []).append(r["v"]["기본"])
        return {k: {"n": len(v), "avg": round(sum(v) / len(v), 2)} for k, v in out.items()}

    def lab_view(self):
        return {"us": {k: self.day.us.get(k) for k in ("label", "score", "text", "grok")}, "us_rule": self.us_rule, "us_tests": us_stats(self.lab["rows"] + self.rows), "themes": sorted(set(self.day.us["themes"].values())), "by": self.by(),
                "plan": self.plan, "open": len(self.shadows), "today": lab_stats(self.rows),
                "session": self.session, "total": lab_stats(self.past() + self.rows), "changes": self.lab.get("changes", [])[-10:]}

    def save_lab(self):
        self.lab["rows"] += self.rows
        self.rows = []
        new = lab_rules(self.past())
        for m in METHODS:
            if new[m] != self.plan[m]:
                w = f"{self.session} {m}: {'켬' if new[m]['on'] else '쉼'} · {new[m]['exit']} 팔기 (이전 {'켬' if self.plan[m]['on'] else '쉼'} · {self.plan[m]['exit']})"
                self.lab.setdefault("changes", []).append({"decided": self.day.date, "what": w})
        ur = us_rule(self.lab["rows"])
        if ur != self.us_rule:
            self.lab.setdefault("changes", []).append({"decided": self.day.date, "what": f"미국장 반영 방식: {ur} (이전 {self.us_rule})"})
        self.lab.setdefault("rules_by", {})[self.session] = new
        save("lab.json", self.lab)


# ───────────────────────── 하루 ─────────────────────────
class Day:
    def __init__(self, feed, state):
        self.feed = feed
        self.state = state
        self.date = CLOCK.now().strftime("%Y-%m-%d")
        self.cands, self.last_px = {}, {}
        self.events = []
        self.status, self.stage = "준비", "scan"
        self.ticks, self.t_first, self._wrote = 0, None, 0.0
        self.A = Book("A", RULES["A"], state["equity"], self)
        self.B = Book("B", RULES["B"], state.get("b_equity", START_CASH), self)
        self.C = LabBook("C", RULES["C"], state.get("c_equity", START_CASH), self, load("lab.json", None) or {"rows": []})
        self.pool, self.scout, self.am = [], None, None
        self.books = (self.A, self.B, self.C)
        self.pool_note = ""
        self.regime = None
        self.us = read_us(self.date)

    def log(self, kind, code, text, who="A"):
        name = self.cands.get(code, {}).get("name", code) if code else ""
        self.events.append({"t": ts(), "k": kind, "s": who, "code": code, "name": name, "msg": text})
        self.events = self.events[-500:]
        print(f"[{ts()}] {who} {kind} {name} {text}")

    def pick(self):
        cfg = json.load(open(CONFIG, encoding="utf-8"))
        base = [{"code": s["code"], "name": s["name"], "etf": s.get("type") == "etf", "src": "내 종목" if s["group"] == "mine" else "관심"}
                for s in cfg.get("stocks", []) if s.get("group") in ("mine", "watch")]
        mine = {b["code"] for b in base}
        self.stage, self.status = "scan", "후보 고르는 중"
        self.write()
        push(force=True)
        pool, self.pool_note = self.feed.scan_pool()
        pool = [p for p in pool if p["code"] not in mine]
        self.pool = pool
        scored = []
        for p in pool:
            q = self.feed.quote_now(p["code"])
            if not q or q.get("halt"):
                continue
            if q["price"] < 2000 or not (0.5 <= (q["pct"] or 0) <= 15):
                continue
            scored.append((q["value"], p, q))
        scored.sort(key=lambda x: -x[0])
        top = [dict(p, src="거래대금 상위", value=v) for v, p, q in scored[:TOP_N]]
        taken = {c["code"] for c in base + top}
        extra = [dict(p, src="C 후보", value=v, c_only=True) for v, p, q in scored[TOP_N:] if p["code"] not in taken and (q["pct"] or 0) >= 2.0][:C_EXTRA]
        for c in base + top + extra:
            self.cands[c["code"]] = dict(c, state="대기", note="")
        self.log("후보", None, f"내 종목·관심 {len(base)}개 + 거래대금 상위 {len(top)}개 = {len(self.cands)}개를 지켜봅니다 "
                               f"({self.pool_note} 중 상승률 0.5~15%·2,000원 이상에서 골랐어요)")
        if extra:
            self.log("후보", None, f"C 계좌만 보는 후보 {len(extra)}개 추가 (상승률 2% 이상 거래대금 상위)", "C")

    def refill(self):
        """탐색기가 찾아 둔 C 후보를 받아 넣는다. (판단을 늦추지 않도록 조회는 탐색기가 따로 한다)"""
        while self.scout and len(self.cands) < MAX_CANDS:
            try:
                code, cd = self.scout.found.get_nowait()
            except queue.Empty:
                return
            if code in self.cands:
                continue
            self.cands[code] = cd
            if self.feed.live_ok():
                self.feed.live.add(code)
            self.log("후보", code, f"{cd['src']} 후보로 추가 ({cd['pct']:+.2f}%)" + (f" · {cd['memo']}" if cd.get("memo") else ""), "C")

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
                cd["state"], cd["note"] = "제외", "오전 분봉 부족"
        return live_any

    def assess(self):
        """10:00 매매 직전 장세 판단 → B 계좌 하루 목표·쉬는 날 결정"""
        idx = [x for x in (self.feed.index("0001", "코스피"), self.feed.index("1001", "코스닥")) if x]
        rg = RULES["B"]["regime"]
        reg = {"idx": idx, "label": "판단 못 함", "b_target": RULES["B"]["day_target"], "b_skip": False, "weak": False, "c_skip": False}
        if len(idx) == 2:
            weak = all(x["pct"] < 0 for x in idx)
            lo = min(x["pct"] for x in idx)
            above = all(x["price"] > x["open"] for x in idx)
            down_hit = [x for x in idx if x["pct"] <= rg["down"] and x["price"] < x["open"]]
            txt = " · ".join(f"{x['name']} {x['pct']:+.2f}%" + (" 시가 위" if x["price"] > x["open"] else " 시가 아래") for x in idx)
            if weak:
                reg["weak"] = True
                for bk in (self.A, self.B, self.C):
                    if bk.r.get("weak"):
                        bk.r = dict(bk.r, **bk.r["weak"])
            if down_hit:
                reg.update(label="강한 하락", b_skip=True)
                self.B.skip = f"강한 하락장세({txt})"
            elif lo >= rg["up"][-1][0] and above:
                tgt = next(t for th, t in rg["up"] if lo >= th)
                reg.update(label="강한 상승", b_target=tgt)
                self.B.r = dict(self.B.r, day_target=tgt)
            elif weak:
                reg["label"] = "약한 하락"
            else:
                reg["label"] = "보통"
            reg["text"] = txt
        reg["a_max_pos"], reg["b_max_pos"], reg["c_max_pos"] = self.A.r["max_pos"], self.B.r["max_pos"], self.C.r["max_pos"]
        self.regime = reg
        msg = f"장세 {reg['label']}" + (f" ({reg.get('text')})" if reg.get("text") else " (지수를 못 받아 기본 규칙)")
        msg += " → B는 오늘 매매 안 함, 신호만 기록" if reg["b_skip"] else f" → B 하루 목표 +{reg['b_target']*100:.0f}%"
        self.log("장세", None, msg, "B")
        if reg["weak"]:
            self.log("장세", None, f"약한 하락(두 지수 모두 마이너스) → 동시 보유 A {self.A.r['max_pos']}종목 · B {self.B.r['max_pos']}종목 · C {self.C.r['max_pos']}종목, A·B 추격 한도 {self.A.r['chase']*100:.1f}%", "A")
        if reg["c_skip"]:
            self.log("장세", None, "강한 하락 → C는 오늘 매매 안 함, 신호만 기록", "C")

    def refresh(self):
        for code, cd in self.cands.items():
            q = self.feed.quote(code)
            if not q:
                continue
            cd.update(price=q["price"], pct=q["pct"], vwap=q["vwap"], value=q.get("value"),
                      high=q.get("high"), low=q.get("low"), upper=q.get("upper") or cd.get("upper"), vi=q.get("vi"), halt=q.get("halt"))
            if not cd.get("name") and q.get("name"):
                cd["name"] = q["name"]

    def step(self):
        self.ticks += 1
        self.t_first = self.t_first or ts()
        self.refresh()
        self.stage = "manage"
        for bk in self.books:
            bk.step()
        for code, cd in self.cands.items():
            if cd.get("price"):
                self.last_px[code] = cd["price"]
        for bk in self.books:
            bk.mark_curve()
        try:
            self.refill()
        except Exception as ex:
            self.log("오류", None, f"후보 보충 오류 {type(ex).__name__}", "C")
        self.stage = "entry" if self.A.active else "manage"
        if not self.A.active:
            self.status = self.A.status

    def tick_avg(self):
        if not self.t_first or self.ticks < 2:
            return None
        return round(minutes_between(self.t_first, ts()) * 60 / (self.ticks - 1), 2)

    def side(self, bk):
        return {"status": ("쉬는 날" if bk.skip else bk.status) if not bk.active or bk.skip else "운영 중", "target": bk.r["day_target"],
                "max_pos": bk.r["max_pos"], "start": round(bk.start_equity), "equity": round(bk.equity()),
                "cash": round(bk.cash), "ret": round(bk.ret() * 100, 3), "positions": bk.positions_view(), "curve": bk.curve,
                "trades": bk.trades, "ghosts": bk.ghost_view(), "why": bk.reason_end}

    def c_view(self):
        v = dict(self.side(self.C), lab=self.C.lab_view())
        if self.am:           # 오후에는 오전 결과와 이어서 보여 준다
            m = self.am
            v.update(start=round(m.start_equity), ret=round((self.C.equity() / m.start_equity - 1) * 100, 3),
                     trades=m.trades + self.C.trades, curve=m.curve + self.C.curve)
        return v

    def write(self, soon=False):
        if soon and not FAKE and time.time() - self._wrote < WRITE_SEC:
            return
        self._wrote = time.time()
        A, B = self.A, self.B
        save("live.json", {
            "date": self.date, **MARK, "updated": CLOCK.now().strftime("%Y-%m-%d %H:%M:%S"), "fake": FAKE,
            "status": self.status, "stage": self.stage, "ticks": self.ticks, "tick_avg": self.tick_avg(), "pool": self.pool_note,
            "start": round(A.start_equity), "equity": round(A.equity()), "cash": round(A.cash), "ret": round(A.ret() * 100, 3),
            "positions": A.positions_view(), "curve": A.curve, "trades": A.trades, "ghosts": A.ghost_view(),
            "regime": self.regime,
            "b": self.side(B), "c": self.c_view(), "a_max_pos": A.r["max_pos"],
            "cands": [dict(code=k, **{x: v.get(x) for x in ("name", "src", "etf", "price", "pct", "vwap", "orh", "orl", "state", "note", "c_only")})
                      for k, v in self.cands.items()],
            "events": self.events[-160:], "day_n": len(self.state["days"]) + 1, "b_day_n": len(self.state.get("b_days", [])) + 1,
            "c_day_n": len(self.state.get("c_days", [])) + 1,
            "planned": PLANNED_DAYS, "errors": self.feed.errors(), "feed": self.feed.stats()})


# ───────────────────────── C 후보 탐색기 ─────────────────────────
def norm(name):
    return str(name or "").replace(" ", "")


def read_brief(today):
    """아침 브리핑 작업이 brief 가지에 남긴 오늘 자료 (없거나 날짜가 다르면 빈 값)"""
    try:
        with open(NEWS, encoding="utf-8") as fp:
            js = json.load(fp)
        return js if isinstance(js, dict) and js.get("date") == today else {}
    except (OSError, ValueError):
        return {}


def read_news(today):
    x = read_brief(today).get("stocks")
    return [r for r in x if isinstance(r, dict) and r.get("name")][:5] if isinstance(x, list) else []


def read_grok(js, today):
    """아침 브리핑 예약이 그록 메일(미국 증시 마감 후 일일 브리핑)에서 옮겨 적은 값. 오늘 것만 쓴다.
    {"date", "received", "sox", "nasdaq", "sp500", "kr_tone": 긍정/중립/부정, "semi_tone", "note"} → {tone, text, 지수...}"""
    g = js.get("grok") if isinstance(js.get("grok"), dict) else {}
    if g.get("date") != today:
        return {}
    out = {k: g[k] for k in US_MIX if k in g}
    tone = GROK_TONE.get(str(g.get("kr_tone") or "").strip())
    out["tone"] = tone
    if tone is not None:
        semi = str(g.get("semi_tone") or "").strip()
        out["text"] = f"그록: 국내 {g['kr_tone']}" + (f" · 반도체 {semi}" if semi in GROK_TONE else "") + (f" ({str(g.get('note'))[:40]})" if g.get("note") else "")
    return out


def read_us(today):
    """간밤 미국장 → {label, score, size, text, themes: {종목명: 테마}}"""
    js = read_brief(today)
    us = js.get("us") if isinstance(js.get("us"), dict) else {}
    ok = lambda d, k: isinstance(d.get(k), (int, float)) and not isinstance(d.get(k), bool) and abs(d[k]) < 20
    got = {k: float(us[k]) for k in US_MIX if ok(us, k)}
    gk = read_grok(js, today)
    for k in US_MIX:                       # 기사에서 못 찾은 지수는 그록 메일 숫자로 채운다
        if k not in got and ok(gk, k):
            got[k] = float(gk[k])
    out = {"label": "모름", "score": None, "text": "", "themes": {}, "usv": {}, "grok": gk.get("text", "")}
    if got:
        score = sum(US_MIX[k] * v for k, v in got.items()) / sum(US_MIX[k] for k in got)
        out.update(score=round(score, 2), label="강세" if score >= 1 else "약세" if score <= -1 else "보통",
                   text=" · ".join(f"{US_NAME[k]} {v:+.2f}%" for k, v in got.items()), usv=dict(got, score=round(score, 2)))
        if gk.get("tone") is not None:
            out["usv"]["grok"] = gk["tone"]
    th = js.get("themes")
    for t in (th if isinstance(th, list) else [])[:4]:
        if isinstance(t, dict) and isinstance(t.get("stocks"), list):
            for n in t["stocks"][:4]:
                out["themes"][norm(n)] = str(t.get("name") or "테마")[:20]
    return out


class Scout:
    """시세 조회 전용으로 따로 돌면서 C 계좌 후보를 찾아 found 에 넣는다."""

    def __init__(self, feed, day):
        self.feed, self.day, self.found = copy.copy(feed), day, queue.Queue()
        if not FAKE:
            self.feed.k, self.feed.flags = feed.c.Kis(feed.tok), {}
        self.ring, self.news, self.theme, self.wait = None, {}, {}, []
        self.count, self.seen, self.window = {}, set(), None

    def start(self):
        if not FAKE:
            threading.Thread(target=self.run, daemon=True).start()

    def run(self):
        while CLOCK.hm() < T_PM_CLOSE:
            try:
                self.poll()
            except Exception as ex:
                print("후보 탐색 오류:", type(ex).__name__, str(ex)[:100])
            time.sleep(3)

    def load(self):
        if FAKE:
            rows = self.feed.master_pool()
        else:
            import screen
            rows = [{"code": r["code"], "name": r["name"], "etf": False} for r in sorted(screen.universe()[0], key=lambda r: -r["cap"])]
        by = {norm(r["name"]): r for r in rows}
        first = []
        for x in read_news(self.day.date):
            r = by.get(norm(x["name"]))
            if r:
                first.append(r)
                self.news[r["code"]] = str(x.get("why") or "")[:60]
        for n, t in self.day.us["themes"].items():
            r = by.get(n)
            if r and r["code"] not in self.news:
                first.append(r)
                self.theme[r["code"]] = t
        self.ring = list({r["code"]: r for r in first + self.day.pool + rows[:SCOUT_N]}.values())
        print(f"C 후보 탐색: {len(self.ring)}개를 훑어요 (아침 뉴스 {len(self.news)}개 · 테마 {len(self.theme)}개)")

    def sort_of(self, code, q):
        pct, val, vr = q.get("pct") or 0, q.get("value") or 0, q.get("volr") or 0
        big = FAKE or val >= 10_000_000_000
        if code in self.news and pct > -5:
            return "아침 뉴스"
        if code in self.theme and pct > -5:
            return "강세 테마"
        if big and 5 <= pct <= 20:
            return "당일 급등"
        if big and vr >= 80 and 1 <= pct <= 20:      # 오늘 거래량이 이미 어제 하루치의 80% 이상
            return "거래량 급증"
        if (FAKE or val >= 30_000_000_000) and 2 <= pct <= 15:
            return "장중 보충"
        return None

    def poll(self):
        hm = CLOCK.hm()
        w = "오전" if SCOUT_AM[0] <= hm < SCOUT_AM[1] else "오후" if SCOUT_PM[0] <= hm < SCOUT_PM[1] else None
        if not w:
            return
        if w != self.window:          # 오전·오후마다 새로 센다
            self.window, self.count, self.seen, self.wait = w, {}, set(), []
        if self.ring is None:
            self.ring = list(self.day.pool)
            self.load()
        if self.wait and hm >= T_OPEN:
            self.offer(*self.wait.pop(0))
            return
        if not self.ring or sum(self.count.values()) >= sum(SRC_MAX.values()):
            return
        p = self.ring.pop(0)
        self.ring.append(p)
        code = p["code"]
        if code in self.day.cands or code in self.seen:
            return
        q = self.feed.rest(code) if hasattr(self.feed, "rest") else self.feed.quote(code)
        if not q or q.get("halt") or (q.get("price") or 0) < 2000:
            return
        src = self.sort_of(code, q)
        if not src or self.count.get(src, 0) >= SRC_MAX[src]:
            return
        self.count[src] = self.count.get(src, 0) + 1
        self.seen.add(code)
        self.wait.append((p, src, q))

    def offer(self, p, src, q):
        code = p["code"]
        cd = {"code": code, "name": p["name"], "etf": False, "src": src, "c_only": True, "state": "대기", "note": "", "price": q["price"],
              "pct": q["pct"], "vwap": q["vwap"], "value": q["value"], "memo": self.news.get(code) or self.theme.get(code, "")}
        if self.window == "오후":
            cd["orh"], cd["orl"] = q["high"], q["low"]
        else:
            bars = self.feed.opening_bars(code)
            if len(bars) >= 20:
                cd["orh"], cd["orl"] = max(b[2] for b in bars), min(b[3] for b in bars)
        self.found.put((code, cd))


# ───────────────────────── C 오후 매매 ─────────────────────────
def afternoon(day, feed, state, today):
    """13:30~15:00, C 계좌만 한 번 더. 오늘 오전 기록에 이어 붙인다."""
    CLOCK.until(T_PM_PREP)
    am = day.C
    for code, cd in list(day.cands.items()):      # 힘이 빠진 C 전용 후보는 비우고 새로 찾는다
        if cd.get("c_only"):
            q = feed.quote_now(code)
            if not q or (q.get("pct") or 0) < 2:
                del day.cands[code]
                if getattr(feed, "live", None):
                    feed.live.drop(code)
    while day.scout and not day.scout.found.empty():
        day.scout.found.get_nowait()
    CLOCK.until(T_PM_OPEN)
    day.refresh()
    for cd in day.cands.values():                 # 오후의 '박스'는 13:30까지의 오늘 고가·저가
        cd["orh"], cd["orl"] = cd.get("high"), cd.get("low")
    day.last_px = {}
    pm = LabBook("C", dict(RULES["C"], last_buy=T_PM_LAST), state["c_equity"], day, load("lab.json", None) or {"rows": []}, "오후")
    pm.end_hm = "15:00"
    day.am, day.C, day.books = am, pm, (pm,)
    day.log("오후", None, f"C 오후 매매 시작 (후보 {len(day.cands)}개, 15:00까지)", "C")
    while CLOCK.hm() < "1459" and (pm.active or pm.shadows):
        t0 = time.time()
        if FAKE:
            day.scout.poll()
        day.step()
        day.stage = "done"
        day.write(soon=True)
        push()
        tick = TICK_WS if feed.live_ok() else TICK_REST
        CLOCK.sleep(tick if FAKE else max(TICK_MIN, tick - (time.time() - t0)))
    day.refresh()
    pm.close()
    rep = pm.report(len(state["c_days"]))
    last = state["c_days"][-1]
    am_pct, start = last["pct"], last["start"]
    both = {"end": rep["end"], "pnl": rep["end"] - start, "pct": round((rep["end"] / start - 1) * 100, 2), "trades": last["trades"] + rep["trades"],
            "wins": last["wins"] + rep["wins"], "cost": last["cost"] + rep["cost"], "am_pct": am_pct, "pm_pct": rep["pct"]}
    last.update(both)
    state["c_equity"] = rep["end"]
    d = load(f"days/{today}.json", None)
    if d:
        pm_lab = dict(pm.lab_view(), signals=pm.rows)
        d["c"].update(both, trades_list=am.trades + pm.trades, curve=am.curve + pm.curve,
                      pm=dict(rep, trades_list=pm.trades, lab=pm_lab,
                              cands=[{"name": v.get("name"), "src": v.get("src")} for v in day.cands.values()],
                              events=[e for e in day.events if e["t"] >= "13:00" and e["k"] in ("오류", "마감", "오후")]))
        save(f"days/{today}.json", d)
    save("state.json", state)
    pm.save_lab()
    day.write()
    push(force=True)
    print(f"C 오후: {rep['pct']:+.2f}%, 하루 합계 {both['pct']:+.2f}%")


# ───────────────────────── 내일 후보 풀 ─────────────────────────
def build_pool(feed):
    """11:30 뒤: 시가총액 상위 200개를 오늘 거래대금 순으로 줄여 내일 아침 후보 풀(60개)로 둔다."""
    rows = []
    for p in feed.master_pool():
        q = feed.rest(p["code"]) if hasattr(feed, "rest") else feed.quote(p["code"])
        if q and q.get("value") and not q.get("halt") and (q.get("price") or 0) >= 2000:
            rows.append((q["value"], p))
    rows.sort(key=lambda x: -x[0])
    pool = {"date": CLOCK.now().strftime("%Y-%m-%d"), "codes": [{"code": p["code"], "name": p["name"]} for v, p in rows[:POOL_N]]}
    if pool["codes"]:
        save("pool.json", pool)
        print(f"내일 후보 풀 {len(pool['codes'])}개 저장")


# ───────────────────────── 실행 ─────────────────────────
def new_state():
    return {"start_cash": START_CASH, "equity": START_CASH, "planned": PLANNED_DAYS, "began": None, "days": [], "rules": RULES["A"]}


def check():
    """실제 연결 점검만 한다 (기록·매매 없음)."""
    f = RealFeed()
    q = f.rest("005930")
    print("현재가 005930:", "OK" if q else "실패", (q or {}).get("price"), "VWAP", (q or {}).get("vwap"))
    codes = ["005930", "000660", "122630", "005380"]
    ok = f.start_live(codes)
    if ok:
        time.sleep(20)
        for c in codes:
            print("실시간", c, f.live.get(c, max_age=60))
    print("실시간 상태:", f.stats())
    print("조회 오류:", f.errors())


def main():
    if os.environ.get("DANTA_CHECK") == "1":
        return check()
    os.makedirs(OUT, exist_ok=True)
    state = load("state.json", None) or new_state()
    state.setdefault("b_days", [])
    state.setdefault("b_equity", START_CASH)
    state.setdefault("b_began", None)
    state.setdefault("c_days", [])
    state.setdefault("c_equity", START_CASH)
    state.setdefault("c_began", None)
    state["rules"], state["rules_b"], state["rules_c"] = RULES["A"], RULES["B"], RULES["C"]
    state["rule_changes"] = [{"from": "2026-12-09", "what": "A·B 동시 보유 3종목 → 5종목 (한 종목 자산 1/3 → 1/5)"},
                             {"from": "2026-12-09", "what": "B 장세 판단: 강한 상승이면 하루 목표 +3~5%, 강한 하락이면 그날 매매 안 함"},
                             {"from": "2026-12-10", "what": "A·B 약한 하락(두 지수 모두 마이너스)이면 동시 보유 3종목·추격 한도 0.8%"},
                             {"from": "2026-12-10", "what": "B 다시 사기는 처음 산 값보다 높을 때만 / 박스 폭·VWAP 거리 조건은 기록만"},
                             {"from": "2026-12-10", "what": "C 계좌 시작 (운영 시간만 같고 규칙은 따로)"},
                             {"from": "2026-12-11", "what": "C를 탐색 계좌로 바꿈: 사는 방법 4가지를 함께 시험하고 기록으로 규칙을 만들어 감"},
                             {"from": "2026-12-11", "what": "C 오후 매매(13:30~15:00) 추가, 후보에 아침 뉴스·당일 급등·거래량 급증 추가"},
                             {"from": "2026-12-11", "what": "C 미국장 대응: 간밤 미국장 강세 100%·보통 80%·약세 50%로 한 종목 금액 조절, 강세 테마 먼저 매수 (성적은 c.lab.by 에서 비교, A·B는 그대로)"},
                             {"from": "2026-12-11", "what": "C 미국장 반영 방식 8가지 동시 비교 (c.lab.us_tests.avg = 방식별 평균 수익률 %, 지금 쓰는 방식 = c.lab.us_rule). 정오 분석의 C 탐색에서 함께 볼 것. 하루 치로는 차이가 거의 안 나므로 날짜가 쌓여야 의미가 있음"}]
    state["rule_changes"].append({"from": "2026-12-15", "what": "A·B·C 판단 간격 약 3.5초 → 0.5초 (실시간 시세일 때). 손절·익절이 더 제때 일어나도록, 조회·저장은 판단과 따로 돌림"})
    state["rule_changes"].append({"from": AB_RESTART, "what": "A·B 2차 시작 (새 1,000만원): 10:30부터 11:00까지만 매수 · VWAP보다 2.5% 넘게 위면 안 삼 · 박스 고가 위 10초 버틴 뒤 매수 · 10:30 전 신호는 놓친 신호로 기록. 1차(12/8~12/14) 기록은 state.round1"})
    today = CLOCK.now().strftime("%Y-%m-%d")
    if today >= "2027-01-04":
        state["rule_changes"].append({"from": "2027-01-04", "what": "이날 하루만 개장 지연일(10:00 개장): A·B·C 오전 시각을 모두 1시간씩 늦춤 (박스 10:00~10:59, 매매 11:00~12:30, A·B 매수 11:30~12:00, C 매수 12:20까지). 손절·익절·금액 규칙과 오후 매매는 그대로. 그날 기록에는 day_type = 개장 지연일"})
    if today >= AB_RESTART and not state.get("round1"):
        state["round1"] = {k: state.get(k) for k in ("days", "b_days", "equity", "b_equity", "began", "b_began")}
        state.update(days=[], b_days=[], equity=START_CASH, b_equity=START_CASH, began=None, b_began=None, ab_round=2, ab_from=today)
        print("A·B 2차 시작: 새 1,000만원")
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
    day.status, day.stage = "대기", "wait"
    if SHIFT:
        day.log("안내", None, f"개장 지연일: 오늘은 장이 {colon(T_MKT)}에 열려서 오전 매매를 {SHIFT}분 늦춰 {colon(T_OPEN)}~{colon(T_END)}에 해요")
    day.write()
    push(force=True)

    CLOCK.until(T_SCAN)
    day.pick()
    day.scout = Scout(feed, day)
    day.scout.start()
    day.write()
    push(force=True)

    CLOCK.until(T_OPEN)
    day.status = "오전 박스 계산"
    if not day.opening_box():
        day.status, day.stage = "휴장", "done"
        day.log("휴장", None, "오늘 분봉이 없어 휴장일로 보고 쉬었어요")
        day.write()
        push(force=True)
        return
    for code, cd in day.cands.items():
        if "orh" in cd:
            day.log("박스", code, f"{colon(T_MKT)}~{colon(T_BOX)} 고가 {cd['orh']:,}원 · 저가 {cd['orl']:,}원")
    day.assess()
    u = day.us
    day.log("미국장", None, (f"{u['label']} ({u['text']} → 종합 {u['score']:+.2f}%)" if u["score"] is not None else "자료 없음")
            + (f" · {u['grok']}" if u.get("grok") else " · 그록 메일 없음")
            + f" → C는 '{day.C.us_rule}' 방식으로 금액 조절" + (f" · 강세 테마 {', '.join(sorted(set(u['themes'].values())))}" if u["themes"] else ""), "C")
    feed.start_live(list(day.cands))
    day.status = "운영 중"

    while CLOCK.hm() < T_CLOSE and any(bk.active or bk.ghosts or getattr(bk, "shadows", None) for bk in day.books):
        t0 = time.time()
        if FAKE:
            day.scout.poll()
        day.step()
        day.write(soon=True)
        push()
        tick = TICK_WS if feed.live_ok() else TICK_REST
        CLOCK.sleep(tick if FAKE else max(TICK_MIN, tick - (time.time() - t0)))
    if CLOCK.hm() < T_CLOSE:
        CLOCK.until(T_CLOSE)
    day.refresh()
    for bk in day.books:
        bk.close()
    day.status = day.A.status
    day.stage = "done"

    rep = day.A.report(len(state["days"]) + 1)
    if day.B.skip:
        day.B.status = "쉬는 날"
    repb = day.B.report(len(state["b_days"]) + 1)
    repb["target"] = day.B.r["day_target"]
    if day.C.skip:
        day.C.status = "쉬는 날"
    repc = day.C.report(len(state["c_days"]) + 1)
    state["began"] = state["began"] or today
    state["b_began"] = state["b_began"] or today
    state["c_began"] = state["c_began"] or today
    keys = ("date", "n", "start", "end", "pnl", "pct", "trades", "wins", "cost", "status", "peak_pct", "missed", "missed_wins", "missed_pnl")
    state["days"].append(dict({k: rep[k] for k in keys}, **MARK))
    state["b_days"].append(dict({k: repb[k] for k in keys}, **({"w2": repb["w2"]} if "w2" in repb else {}), **MARK))
    state["c_days"].append(dict({k: repc[k] for k in keys}, **MARK))
    state["equity"], state["b_equity"], state["c_equity"] = rep["end"], repb["end"], repc["end"]
    save(f"days/{today}.json", dict(rep, **MARK, trades_list=day.A.trades, curve=day.A.curve, events=day.events, ghosts=day.A.ghost_view(),
                                     b=dict(repb, trades_list=day.B.trades, curve=day.B.curve, ghosts=day.B.ghost_view()),
                                     c=dict(repc, trades_list=day.C.trades, curve=day.C.curve, ghosts=day.C.ghost_view(), lab=dict(day.C.lab_view(), signals=day.C.rows)),
                                     feed=feed.stats(), tick_avg=day.tick_avg(), regime=day.regime,
                                     cands=[dict(code=k, name=v.get("name"), src=v.get("src"), orh=v.get("orh"), orl=v.get("orl")) for k, v in day.cands.items()]))
    save("state.json", state)
    day.write()
    day.C.save_lab()
    push(force=True)
    print(f"A: {rep['pct']:+.2f}% ({rep['pnl']:+,}원), 매매 {rep['trades']}번 · 놓친 신호 {rep['missed']}번 ({rep['missed_pnl']:+,}원)")
    print(f"B: {repb['pct']:+.2f}% ({repb['pnl']:+,}원), 매매 {repb['trades']}번 · 놓친 신호 {repb['missed']}번")
    print(f"C: {repc['pct']:+.2f}% ({repc['pnl']:+,}원), 매매 {repc['trades']}번 · 놓친 신호 {repc['missed']}번")
    print("시세:", feed.stats(), "평균 판단 간격(초):", day.tick_avg())
    build_pool(feed)
    push(force=True)
    try:
        afternoon(day, feed, state, today)
    except Exception as ex:
        day.log("오류", None, f"C 오후 매매 오류 {type(ex).__name__}: {str(ex)[:120]}", "C")
        day.write()
        push(force=True)


if __name__ == "__main__":
    main()
