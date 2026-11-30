#!/usr/bin/env bash
# 하루 한 번 수집기를 돌립니다(cron이 부름). 직접 실행해도 됩니다: sudo bash ops/collect_daily.sh
# - 이미 돌고 있으면 겹쳐 실행하지 않음(flock) · 최대 2시간 · 로그는 ~/jobboard-collect.log (오래된 줄은 자동 정리)
# - 수집이 끝나면 이어서 ① 회사 정보(scripts.enrich_companies, COMPANY_MAX·기본 40) ② 마감 갱신(scripts.refresh_status, REFRESH_MAX·기본 100) ③ 빈칸 채우기(FILL_MAX·기본 10) ④ 지원 준비 요청 처리(PREP_MAX·기본 3). 각각 0이면 건너뜀. 회사 정보 단계는 번호 찾기(FIND_MAX·기본 30)·뉴스(NEWS_MAX·기본 30)도 함께 함
# - 회사 정보 정리(회사명 통일 → 회사 정보 공유 → 회사 설명 정리, AI 호출 없음)
# - △ 공고 상세 재판정(RECHECK_MAX·기본 50, AI 호출)
# - 수집 직후 오늘 수집분 복수 직무 분할(ROLE_SPLIT_MAX·기본 200, 0이면 끔) → 오늘 수집분 빈칸 채우기(FILL_NEW_MAX·기본 100, 0이면 끔) → 이후 기존 적체분 빈칸 채우기(FILL_MAX·기본 10)
# - 환경변수로 바꾸기: COLLECT_ARGS="--apply --details --ai-images 20"  COLLECT_SOURCE="saramin,jobkorea"(기본. 원티드는 서버 IP를 막아서(403) 내 PC Chrome 예약으로 받음 → docs/LOCAL_WANTED_COLLECTION.md)  COLLECT_EMAIL=내@메일
set -u
DIR="$(cd "$(dirname "$0")/.." && pwd)"
LOG="${COLLECT_LOG:-/var/log/jobboard-collect.log}"
ARGS="${COLLECT_ARGS:---apply --details --ai-images 20}"
SOURCE="${COLLECT_SOURCE:-saramin,jobkorea}"
EMAIL_OPT=""; [ -n "${COLLECT_EMAIL:-}" ] && EMAIL_OPT="--email ${COLLECT_EMAIL}"
touch "$LOG" 2>/dev/null || LOG="$HOME/jobboard-collect.log"
exec 9>/tmp/jobboard-collect.lock
if ! flock -n 9; then echo "[$(date '+%F %T')] 이미 실행 중이라 건너뜀" >> "$LOG"; exit 0; fi
{
  echo "=== $(date '+%F %T %Z') 시작: scripts.collect --source $SOURCE $ARGS ==="
  cd "$DIR" && timeout 7200 docker compose exec -T api python -m scripts.collect --source "$SOURCE" $ARGS $EMAIL_OPT
  rc=$?
  echo "=== $(date '+%F %T %Z') 끝 (종료 코드 $rc: 0 정상 · 2 사이트가 막아서 중단 · 124 시간 초과) ==="
  if [ "${COMPANY_MAX:-40}" != "0" ]; then
    echo "--- 회사 정보(최대 ${COMPANY_MAX:-40}곳) ---"
    timeout 3600 docker compose exec -T api python -m scripts.enrich_companies --apply --max "${COMPANY_MAX:-40}" --geo-max "${GEO_MAX:-20}" --find-max "${FIND_MAX:-30}" --news-max "${NEWS_MAX:-30}"
  fi
  # 회사 정보 정리(AI 호출 없음): 회사명 통일 → 같은 회사 정보 공유 → 회사 설명 정리
  echo "--- 회사명 통일 ---"
  timeout 600 docker compose exec -T api python -m scripts.unify_company_names --apply
  echo "--- 같은 회사 정보 공유 ---"
  timeout 600 docker compose exec -T api python -m scripts.share_company_info --apply
  echo "--- 회사 설명 정리 ---"
  timeout 600 docker compose exec -T api python -m scripts.clean_company_text --apply
  if [ "${DETAIL_BACKFILL_MAX:-0}" != "0" ]; then
    echo "--- 기존 공고 상세 재조회(최대 ${DETAIL_BACKFILL_MAX}건) ---"
    timeout 3600 docker compose exec -T api python -m scripts.backfill_details --apply --max "${DETAIL_BACKFILL_MAX}"
  fi
  if [ "${REFRESH_MAX:-100}" != "0" ]; then
    echo "--- 마감 갱신(최대 ${REFRESH_MAX:-100}건) ---"
    timeout 3600 docker compose exec -T api python -m scripts.refresh_status --apply --source saramin,jobkorea --max "${REFRESH_MAX:-100}"
  fi
  if [ "${ROLE_SPLIT_MAX:-30}" != "0" ]; then
    # 오늘 수집한 상세 공고 중 복수 직무인 것을 직무별 공고로 나눔(AI 호출 상한 ROLE_SPLIT_MAX, 기본 30건)
    TODAY="$(TZ=Asia/Seoul date +%F)"
    echo "--- 복수 직무 검사·분할(아직 검사 안 한 상세 공고 전부, 하루 최대 ${ROLE_SPLIT_MAX:-200}건) ---"
    timeout 3600 docker compose exec -T api python -m scripts.role_split --all --max "${ROLE_SPLIT_MAX:-200}" --apply
  fi
  if [ "${RECHECK_MAX:-50}" != "0" ]; then
    echo "--- △ 공고 상세 재판정(하루 최대 ${RECHECK_MAX:-50}건) ---"
    timeout 3600 docker compose exec -T api python -m scripts.recheck_uncertain --max "${RECHECK_MAX:-50}" --apply
  fi
  if [ "${IMAGE_ROLES_MAX:-20}" != "0" ]; then
    # 이미지 공고를 방식 B로 읽어 직무별로 나눔(검증 없음, 출력 잘리면 대시보드에 '확인 필요' 알림)
    echo "--- 이미지 공고 직무 분할(하루 최대 ${IMAGE_ROLES_MAX:-20}건) ---"
    timeout 3600 docker compose exec -T api python -m scripts.role_split --images --max "${IMAGE_ROLES_MAX:-20}" --apply
  fi
  if [ "${FILL_NEW_MAX:-100}" != "0" ]; then
    # 방금 수집한 공고(최초 수집 = 오늘)의 빈칸을 먼저 채움. 수집 건수에 맞춰 상한을 넉넉히 둠
    TODAY="$(TZ=Asia/Seoul date +%F)"
    echo "--- 오늘 수집분 빈칸 채우기($TODAY 이후 수집, 최대 ${FILL_NEW_MAX:-100}건) ---"
    timeout 3600 docker compose exec -T api python -m scripts.fill_gaps --apply --max "${FILL_NEW_MAX:-100}" --since "$TODAY" $EMAIL_OPT
  fi
  if [ "${FILL_MAX:-10}" != "0" ]; then
    echo "--- 빈칸 채우기(최대 ${FILL_MAX:-10}건) ---"
    timeout 3600 docker compose exec -T api python -m scripts.fill_gaps --apply --max "${FILL_MAX:-10}" $EMAIL_OPT
  fi
  if [ "${PREP_MAX:-3}" != "0" ]; then
    echo "--- 지원 준비 요청 처리(최대 ${PREP_MAX:-3}건) ---"
    timeout 3600 docker compose exec -T api python -m scripts.prep_jobs --apply --max "${PREP_MAX:-3}" $EMAIL_OPT
  fi
  docker compose exec -T api python -m scripts.collect --report 2
} >> "$LOG" 2>&1
# 로그가 커지면 최근 3000줄만 남김
[ "$(wc -l < "$LOG")" -gt 6000 ] && tail -n 3000 "$LOG" > "$LOG.tmp" && mv "$LOG.tmp" "$LOG"
exit "$rc"
