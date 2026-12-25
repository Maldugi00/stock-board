# stock-board (주식 관제 보드) — 프로젝트 현황 (PROJECT_STATUS)

> **규칙 (사용자 지시, 2026-12-17)**: Claude(Duet·채팅·Claude Code) 누구든 이 저장소를 작업하기 전에 `git pull` 후 이 파일을 먼저 읽는다. 무엇을 바꾸면 끝나기 전에 '현재 상태'와 '변경 기록'을 고쳐 커밋·푸시한다.
> 비밀번호·토큰·API 키는 이 파일에 적지 않는다.

최종 업데이트: 2026-12-25

## 현재 상태
- 개인용 국내 주식 관제 보드 (조회 전용, 주문 기능 없음). 사이트: https://maldugi00.github.io/stock-board/ (공개 저장소)
- 수집: `scripts/collect.py` 가 한국투자증권 Open API에서 시세·뉴스 제목·전문가 의견을 받아 `data` 갈래에 저장 (평일 장중 10분마다, `collect.yml`). 미국장은 `collect_us.yml`·`screen_us.yml`·`us.html`.
- 단타 실험(실제 시세 · 가상 1,000만원, 평일 10:00~11:30, 기록은 `danta` 갈래): A·B 2차가 2026-12-15 새 1,000만원으로 시작. `danta-c.html` 은 C(탐색) 계좌 보기 전용.
- D 실험(미국장 공격형): Alpaca **모의계좌** $10,000, 2026-12-15부터 1달. 엔진 `scripts/d_engine.py`, 규칙 `config/d_rules.json`, 바뀐 기록 `config/d_changelog.json`, 화면 `danta-d.html`. 2026-12-17 종가매매 가상 장부와 D 탭 수익률 비교 추가. 규칙 **v4 (2026-12-23)**: 갭 상승(GAP) 매수는 정규장에서만(프리장 뺌, 프리장 GAP 신호는 가상 장부에서 계속 추적). v3(12-19)부터 GAP 매도 방식 길게(+8%/-4%), v2(12-18)부터 반등 매수(BOUNCE) 실제 매수 꺼짐. v4는 12-23 09:33 KST에 시작한 실행(v3로 도는 중)이 이어 받는 새 실행(약 15:20 KST 예상)부터 읽혀 그날 18:00 프리장부터 적용 예정. 이미 들고 있던 종목은 산 때 방식 그대로. 종가매매 가상 장부(`danta-d-close` 갈래 `close.json`)는 12-23 10:32 기준 12-22까지 채워져 있음(12-19 이후 멈췄다던 보고 뒤 다시 채워짐). 아침 점검 예약(화~토 10:20)은 규칙을 직접 바꾸지 않고 제안만 하며, 주인님이 좋다고 하시면 채팅의 Claude가 적용함(`docs/d-routine.md`). 엔진은 `danta_d.yml` 이 345분마다 스스로 이어 돌리고(`chain=1`), 새로 이어진 실행이 그때의 main 규칙을 읽음.
  - 중간 확인 (2026-12-23 17:20 KST): v4 적용돼 도는 중. 12-16~12-22 5거래일 D +1.0% vs QQQ +6.9%, 실력인지 우연인지 아직 구분 안 됨(p=0.86). 규칙은 그대로 두고 기록을 더 모으자고 제안함(주인님 답 전).
  - 화면 그래프 (2026-12-25, 주인님 "1번만 적용해줘"): `danta-d.html` 에 '매매로 쌓인 손익과 큰 거래', '종목별 사고판 자리', '매매 방법별 승률' 추가. 그리기 파일은 `glow/` (`glow-core.js` 공통, `10-pick.js` 승률 봉우리, `d-trades.js` D 전용). `danta-d` 갈래 `days/날짜.json` 의 `fills`(실제 체결)만 읽고 1분마다 새 체결이 있으면 다시 그림. 규칙·엔진·워크플로는 그대로. 기록에 분 단위 가격 흐름이 없어서 가격선 대신 판 거래마다 쌓인 손익선으로 그리고, 종목별로는 산 값과 판 값을 곧은 선으로 이음.
- 그록 메일 참고 (2026-12-18, 주인님 요청): 그록(noreply@x.ai) 메일 본문만 쓰고 메일 속 링크는 열지 않음. 매수 신호 단독으로 쓰지 않고 참고·비교용, 주문 없음.
  - 아침 '미국 증시 마감 후 일일 브리핑' → 08:17 예약이 `brief` 갈래 `danta_cands.json` 에 `grok` 칸(국내 영향 긍정/중립/부정, SOX·나스닥·S&P)을 적으면, `danta.py` C 계좌가 미국장 반영 방식 '그록'을 다른 8가지와 나란히 비교 (기존 자동 전환 규칙 그대로, 빈 미국 지수도 그록 숫자로 채움). `danta-c.html` 에도 표시.
  - 오후 '한국장 종가매매 10분전 알림' → 16:21 예약이 `brief` 갈래 `grok_close.json` 을 적으면, `scripts/k_close.py` (`k_close.yml`, 평일 16:50·19:20·다음 날 08:00 KST)가 가상 종가매매 장부 2개('그록 그대로', '그록+조건', 각 1,000만원, 2026-12-17 종가부터)를 계산해 `k-close` 갈래에 저장. 그록 입력은 `k-close` 갈래 `grok/날짜.json` 에 보관.
  - 두 예약(08:17·16:21)의 문구 수정은 메인 채팅에서 해야 함 (확인 필요: 적용됐는지).
- 종목 목록은 사이트에서 편집 (`edit.yml`, "사이트에서 종목 편집" 커밋).
- 갈래: main, data, danta, danta-d, danta-d-check, danta-d-close, danta-fast-tick, danta-note, danta-test, brief, collector, kis-test, k-close

## 실행 방법
- 화면: 위 사이트 주소 (GitHub Pages).
- 수집·실험은 GitHub Actions 예약으로 돌아요: collect, collect_us, screen, screen_us, danta, danta_d, d_close, k_close, trade, edit.
- 한국장 종가매매 장부 바로 돌리기: `gh api -X POST repos/Maldugi00/stock-board/actions/workflows/k_close.yml/dispatches -f ref=main`
- 시험(가짜 시세): `K_FAKE=1 DATA_DIR=data python3 scripts/k_close.py`
- 한국투자증권·Alpaca 키는 저장소 Secrets 에만 둠.

## 남은 일
- D 실험 1달(2026-12-15 ~ 2027-01-15 무렵) 끝나면 결과 정리 (확인 필요)
- 단타 A·B 2차 결과 정리 (확인 필요)
- (이 칸은 처음 만들 때 커밋만 보고 짐작한 것 — 주인님 확인 후 고쳐 주세요)

## 변경 기록
- 2026-12-25 D 화면에 매매 그래프 추가 (`danta-d.html`, `glow/`, 화면만, 규칙·엔진·워크플로·기존 화면 내용 변경 없음). 12-24 기록까지 확인: 판 거래 37건, 합계 +$98.75, 방법별 건수·손익·승률이 `summary.json` 과 모두 같음(갭 상승 13건 8승 -$58.11, 30분 돌파 17건 9승 +$378.02, VWAP 눌림 2건 0승 -$196.64, 과매도 반등 4건 1승 -$19.62, 이전 보유 1건 -$4.90). 바꾸기 전 커밋 8967b3d, 되돌리려면 이 커밋을 `git revert`. 그래프 원본은 Duet 메인 채널의 chart-kit (Claude Duet)
- 2026-12-23 D 중간 통계 확인 (규칙·코드 변경 없음, `danta-d` 갈래 `summary.json`·`lab.json`·`live.json`과 `danta-d-close` 갈래 기준). 실제: 5거래일(12-16~12-22) $10,000 → $10,101.23(+1.0%), QQQ 627.07 → 670.21(+6.9%). 하루 수익률 -2.54, +2.64, +3.93, -1.53, -1.33%, t=0.18, 양쪽 p=0.86이라 실력이라는 증거는 아직 없음. 지금 수준이면 t=2까지 약 600거래일이 필요해 2027-01-15에도 판정하기엔 짧을 가능성이 큼. 가상 GAP(길게): 50건 평균 +1.10%, 건별 p=0.12인데 27건이 12-17 하루에 몰림, 날짜별 평균 -1.08, +2.98, +3.74, -4.49, -3.30%. 그래서 v3·v4의 근거는 약했음(날짜가 적고 한쪽에 몰림). `live.json` 에서 `rules_v` 4 확인(12-23 16:48 KST). 제안: 규칙 그대로 두고 기록 더 모으기(주인님 답 전). quant-trading-math 는 설치하지 않고 통계를 직접 계산함 (Claude Duet)
- 2026-12-23 D 규칙 v4: GAP 매수 시간대 [pre, regular] → [regular] (`strategies.GAP.sessions`, 아침 점검 제안·주인님 승인). 근거: 실제 매매 프리 8건 평균 -0.13%·승률 50% vs 정규 23건 +0.25%·48%, 가상(길게) 프리 7건 +0.21%·43% vs 정규 43건 +1.25%·60% (프리 표본 적음). `config/d_rules.json`, `config/d_changelog.json`, 커밋 3652aed (Claude Duet)
- 2026-12-19 D 규칙 v3: GAP 매도 방식 추적 → 길게 (`strategies.GAP.exit`, 아침 점검 제안·주인님 승인). 근거: 가상 GAP 신호 40건(3일치) 길게 평균 +2.38%·승률 72% vs 추적 +1.80%·70%. `config/d_rules.json`, `config/d_changelog.json`, 커밋 bfdb1dd (Claude Duet)
- 2026-12-18 그록 메일 참고 추가: C 계좌 미국장 반영 방식 '그록'(`danta.py`, `danta-c.html`), 한국장 종가매매 가상 장부(`scripts/k_close.py`, `.github/workflows/k_close.yml`, 갈래 `k-close`, 12/17·12/18 메일 후보로 시작). 주문 없음. 첫 실제 계산 12-18 20:20: 12/17 SK하이닉스 '그록 그대로' -0.02%(수수료·세금 뒤), '그록+조건'은 조건 미달로 안 삼. 연결 오류(HTTP 0) 이유를 장부 errors 에 남기게 고침. 두 예약에 넣을 문구는 메인 채팅이 적용 (Claude Duet)
- 2026-12-18 D 아침 점검을 "제안만, 주인님 승인 후 적용" 방식으로 바꿈 (예약 실행엔 GitHub 쓰기 권한이 없음). `docs/d-routine.md` (Claude Duet)
- 2026-12-18 D 규칙 v2: 반등 매수(BOUNCE) 끔 (주인님 요청, 근거는 아침 점검 보고의 가상 52건 전부 평균 손실). `config/d_rules.json`, `config/d_changelog.json` (Claude Duet)
- 2026-12-17 이 파일 처음 만듦 (저장소 내용·최근 커밋 기준으로 정리, Claude Code)
