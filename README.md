# stock-board

개인용 국내 주식 관제 보드입니다. 조회 전용이며 주문 기능은 없습니다.

- `index.html`, `engine.js` — 사이트 화면과 신호 계산
- `scripts/collect.py` — 한국투자증권 Open API에서 시세·뉴스 제목·전문가 의견을 받아 `data` 가지에 저장
- `config/stocks.json` — 받아올 종목과 섹터 목록
- `.github/workflows/collect.yml` — 평일 장중 10분마다 수집 실행
- `danta.html`, `scripts/danta.py`, `.github/workflows/danta.yml` — 단타 실험 (실제 시세 · 가상 1,000만원, 평일 10:00~11:30, 기록은 `danta` 가지)
- `danta-c.html` — 단타 실험 C(탐색) 계좌만 모아 보는 화면 (표시 전용, `danta` 가지의 기록을 읽기만 함)
- `danta-d.html`, `scripts/d_engine.py`, `.github/workflows/danta_d.yml` — D 실험 (미국장 공격형, Alpaca 모의계좌 $10,000, 2026-12-15부터 1달). 규칙 `config/d_rules.json`, 바뀐 기록 `config/d_changelog.json`, 기록은 `danta-d` 가지, 아침 점검 안내 `docs/d-routine.md`, 화면 그래프 `glow/`

신호는 일봉 기준 규칙의 계산 결과이며 수익을 보장하지 않습니다.
