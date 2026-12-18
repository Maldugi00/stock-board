# D 실험 아침 점검 (화~토 10:20 KST)

D 실험은 미국장 공격형 모의투자 실험이에요. Alpaca 모의계좌(D 전용, 2026-12-15 $10,000 시작, 2027-01-15까지)로
`scripts/d_engine.py`가 밤새 30초마다 사고팔고, 이 점검이 하루에 한 번 기록을 보고 규칙 고칠 것을 **제안**해요.
예약 실행에는 GitHub 쓰기 권한이 없어서(2026-12-18 확인), 점검은 파일을 직접 바꾸지 않아요. 주인님이 좋다고 하시면 채팅의 Claude가 적용해요.
목표는 한 달 동안 규칙을 고쳐 가며 가장 좋은 방법을 찾는 거예요.

## 읽을 것 (모두 공개 주소)
- 요약: https://raw.githubusercontent.com/Maldugi00/stock-board/danta-d/summary.json
  - `lab`: 사는 방법(GAP·ORB·PULL·BOUNCE·HOLD) × 파는 방법(짧게·기본·길게·추적·끝까지)의 가상 성적(건수·평균 %·승률), 시간대별(`sess`: pre·regular·after)
  - `real`: 실제 모의 매매의 방법별·산 시간대별 결과, `days`: 날짜별 자산·QQQ·거래 수·시세 잡힌 비율(`cov`)
- 지금 상태: https://raw.githubusercontent.com/Maldugi00/stock-board/danta-d/live.json (보유, 오류 `errors`)
- 어제 하루: https://raw.githubusercontent.com/Maldugi00/stock-board/danta-d/days/YYYY-MM-DD.json (미국 날짜, 체결 `fills`·신호 `signals`)
- 지금 규칙: 저장소 `config/d_rules.json`, 바뀐 기록: `config/d_changelog.json`

## 할 일
1. 어제(미국 날짜) 거래가 있었는지 봐요. 휴장이었거나 기록이 없으면 규칙은 그대로 두고 짧게 보고만 해요.
   엔진은 장이 없을 때도 30분마다 `live.json`을 새로 써요(`running`, `next_open` 다음 장 시각, `run` 실행 번호).
   `updated`가 1시간 넘게 오래됐으면 엔진이 멈춘 거라 그것부터 보고해요. `errors`가 있어도 먼저 보고해요.
   실행 기록: https://github.com/Maldugi00/stock-board/actions/workflows/danta_d.yml (로그는 GitHub 로그인이 필요할 수 있어요)
2. 기록을 보고 규칙을 고칠 걸 제안할지 정해요. 아래 범위 안에서만, 한 번에 너무 많이 말고(보통 1~3가지) 제안해요.
   - 건수가 적은 칸(예: 10건 미만)은 한두 건에 흔들리니 크게 믿지 않아요. 근거가 약하면 "그대로 두는 게 좋아요"도 좋은 판단이에요.
   - 시세 잡힌 비율(`cov`)이 낮은 시간대는 기록을 덜 믿어요.
3. 제안은 정확하게 써요: 바꿀 칸과 값(예: `strategies.PULL.exit` 기본 → 길게), 근거 숫자(건수·평균 %·승률), 다음에 볼 것.
4. 파일을 바꾸거나 커밋하지 않아요. 주인님이 채팅에서 좋다고 하시면 채팅의 Claude가 `config/d_rules.json`의 `version`을 1 올리고
   `config/d_changelog.json`에 `{v, date, by:"아침 점검 제안·주인님 승인", what, why, watch}`를 더해 main에 올려요.
   그때 `PROJECT_STATUS.md`의 현재 상태·변경 기록도 같이 고쳐요. 엔진은 다음 장(18:00 KST 프리장)부터 새 규칙을 읽어요.
5. 아침 보고를 보내요 (아래 형식).

## 제안할 수 있는 범위 (이 밖은 제안하지 않아요)
- `sessions`: pre·regular·after 각각 true/false (적어도 하나는 true)
- `strategies.X`: `on`(적어도 하나는 켜 둠), `exit`(짧게·기본·길게·추적·끝까지), `weight`(0.25~2), `sessions`
- `params`: 각 방법의 숫자 기준 (지금 값의 절반~두 배 안에서)
- `exits`: 파는 방법의 숫자 (sl -10~-0.5, tp 0.5~20, arm·trail 0.5~10)
- `max_positions` 1~6, `position_pct` 5~50, `daily_stop_pct` -12~-3, `min_price` 1~20, `movers` true/false, `ban`·`extra` 종목 목록(미국 주식·ETF 기호, 각 10개까지)
- 바꾸지 않는 것: 엔진 코드, 워크플로, 계좌·키, 다른 파일. 옵션·공매도는 쓰지 않아요(엔진이 사기만 해요).

## 아침 보고 형식 (한국어, 존댓말, 짧게)
- 첫 줄: 어제 결과 한 문장 (자산 $, 하루 %, 시작부터 %, 같은 기간 QQQ %)
- 거래: 몇 건, 잘된 것·안된 것 한 줄씩
- 규칙 제안: 바꿀 칸·값과 근거 숫자 (없으면 "그대로 두는 게 좋아요"와 이유 한 줄). 제안이 있으면 마지막에 "이대로 바꿀까요?"로 물어요
- 문제가 있었으면 한 줄 (시세 끊김, 주문 거절 등)
- 화면: https://maldugi00.github.io/stock-board/danta-d.html
- 토요일 보고에는 한 주 요약(주간 수익, 가장 나았던 방법·시간대)을 한 단락 더해요.
- 2027-01-15 보고는 마지막 보고로, 한 달 동안 찾은 가장 좋은 방법을 정리해요.
