#!/usr/bin/env bash
# 하루 한 번 수집기를 돌립니다(cron이 부름). 직접 실행해도 됩니다: sudo bash ops/collect_daily.sh
# - 이미 돌고 있으면 겹쳐 실행하지 않음(flock) · 최대 2시간 · 로그는 ~/jobboard-collect.log (오래된 줄은 자동 정리)
# - 수집이 끝나면 이어서 ① 회사 정보(scripts.enrich_companies, COMPANY_MAX·기본 40) ② 마감 갱신(scripts.refresh_status, REFRESH_MAX·기본 100) ③ 빈칸 채우기(FILL_MAX·기본 10) ④ 지원 준비 요청 처리(PREP_MAX·기본 3). 각각 0이면 건너뜀. 회사 정보 단계는 번호 찾기(FIND_MAX·기본 30)·뉴스(NEWS_MAX·기본 30)도 함께 함
# - 회사 정보 정리(회사명 통일 → 회사 정보 공유 → 회사 설명 정리, AI 호출 없음)
# - 상세 확인(DETAIL_CHECK_MAX·기본 100): 직무 분할·대상·팀원·관련도를 한 번에 → 오늘 수집분 빈칸 채우기(FILL_NEW_MAX·기본 100, 0이면 끔) → 이후 기존 적체분 빈칸 채우기(FILL_MAX·기본 10)
# - 환경변수로 바꾸기: COLLECT_ARGS="--apply --details --ai-images 20"  COLLECT_SOURCE="saramin,jobkorea"(기본. 원티드는 서버 IP를 막아서(403) 내 PC Chrome 예약으로 받음 → docs/LOCAL_WANTED_COLLECTION.md)  COLLECT_EMAIL=내@메일
set -u
DIR="$(cd "$(dirname "$0")/.." && pwd)"
LOG="${COLLECT_LOG:-/var/log/jobboard-collect.log}"
ARGS="${COLLECT_ARGS:---apply --details --no-senior-ai}"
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
  if [ "${DETAIL_CHECK_MAX:-100}" != "0" ]; then
    # 상세 확인: 직무 분할 · 구직 대상 · 신입·팀원 · 관련도(△ 재판정·직급 확인 포함)를 공고당 한 번 호출로
    echo "--- 상세 확인(하루 최대 ${DETAIL_CHECK_MAX:-100}건) ---"
    timeout 3600 docker compose exec -T api python -m scripts.detail_check --max "${DETAIL_CHECK_MAX:-100}" --apply
  fi
  if [ "${IMAGE_ROLES_MAX:-20}" != "0" ]; then
    # 이미지 공고를 방식 B로 읽어 직무별로 나눔(검증 없음, 출력 잘리면 대시보드에 '확인 필요' 알림)
    echo "--- 이미지 공고 직무 분할(하루 최대 ${IMAGE_ROLES_MAX:-20}건) ---"
    timeout 3600 docker compose exec -T api python -m scripts.role_split --images --max "${IMAGE_ROLES_MAX:-20}" --apply
  fi
  if [ "${PREP_MAX:-3}" != "0" ]; then
    echo "--- 지원 준비 요청 처리(최대 ${PREP_MAX:-3}건) ---"
    timeout 3600 docker compose exec -T api python -m scripts.prep_jobs --apply --max "${PREP_MAX:-3}" $EMAIL_OPT
  fi
  if [ "${DEDUPE_MAX:-200}" != "0" ]; then
    # 중복 정리: 삭제 전 백업 → 삭제 대상 수가 기준 이하일 때만 적용(삭제 표시만, 행은 남음). 기준 초과면 적용하지 않고 로그에 남김
    BKDIR="${BACKUP_DIR:-$HOME/jobboard-backups}"; mkdir -p "$BKDIR"
    BK="$BKDIR/jobboard_$(date +%Y%m%d_%H%M%S).sql.gz"
    echo "--- 백업 ---"
    if docker compose exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" "$POSTGRES_DB"' | gzip > "$BK"; then
      ls -1t "$BKDIR"/jobboard_*.sql.gz 2>/dev/null | tail -n +8 | xargs -r rm -f    # 최근 7개만 보관
      echo "백업: $BK"
      N="$(docker compose exec -T api python -m scripts.dedupe_cross_site | python3 -c 'import json,sys; print(json.load(sys.stdin)["삭제 대상 수"])' 2>/dev/null || echo 0)"
      echo "--- 중복 정리: 삭제 대상 ${N}건 (기준 ${DEDUPE_MAX:-200}건 이하일 때만 적용) ---"
      if [ "$N" -gt 0 ] && [ "$N" -le "${DEDUPE_MAX:-200}" ]; then
        docker compose exec -T api python -m scripts.dedupe_cross_site --apply
      elif [ "$N" -gt "${DEDUPE_MAX:-200}" ]; then
        echo "기준 초과: 적용하지 않음. 원인 확인 필요"
      fi
    else
      echo "백업 실패: 중복 정리를 하지 않음"
    fi
  fi
  docker compose exec -T api python -m scripts.collect --report 2
} >> "$LOG" 2>&1
# 로그가 커지면 최근 3000줄만 남김
[ "$(wc -l < "$LOG")" -gt 6000 ] && tail -n 3000 "$LOG" > "$LOG.tmp" && mv "$LOG.tmp" "$LOG"
exit "$rc"
