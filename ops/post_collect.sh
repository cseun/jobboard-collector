#!/usr/bin/env bash
# 재수집이 끝난 뒤 한 번 실행합니다. 수동 실행: sudo bash ops/post_collect.sh
#
# 순서 (앞 단계가 실패하면 뒤 단계는 하지 않습니다):
#  0. 수집 프로세스가 없고, 판정 1·2 공고의 상세 미진행이 0인지 확인 (아니면 중단하고 보고서만 남김)
#  1. 데이터베이스 백업 (pg_dump) — 삭제 전 필수
#  2. 중복 정리 미리보기 → 삭제 대상이 DEDUPE_MAX 이하일 때만 --apply (삭제 표시만, 행은 남음)
#  3. 항목 채우기(AI, detail_check)를 DETAIL_BATCH 건씩 나눠 DETAIL_TOTAL 건까지 순서대로 실행 (병렬 아님)
#  4. 결과 요약 파일 작성: $OUT_DIR/summary.txt
#
# 환경변수: DETAIL_TOTAL(기본 1000), DETAIL_BATCH(기본 30), DEDUPE_MAX(기본 200), OUT_DIR, ROOT
set -u
ROOT="${ROOT:-$HOME/jobboard}"
STAMP="$(date +%Y%m%d_%H%M%S)"
OUT_DIR="${OUT_DIR:-$HOME/post_collect_logs/$STAMP}"
DETAIL_TOTAL="${DETAIL_TOTAL:-1000}"
DETAIL_BATCH="${DETAIL_BATCH:-30}"
DEDUPE_MAX="${DEDUPE_MAX:-200}"
SUMMARY="$OUT_DIR/summary.txt"
mkdir -p "$OUT_DIR"
cd "$ROOT" || exit 1

log() { echo "[$(date '+%F %T')] $*" | tee -a "$SUMMARY"; }
psql_q() {
  docker compose exec -T db sh -c "psql -U \"\$POSTGRES_USER\" -d \"\$POSTGRES_DB\" -tAc \"$1\""
}

log "시작 (출력: $OUT_DIR)"

# 0-1. 수집 프로세스 확인 (이 스크립트 자신이 매칭되지 않도록 문자열을 나눠 씀)
collect_running() {
  docker compose exec -T api sh -c 'for p in /proc/[0-9]*; do c=$(tr "\0" " " < $p/cmdline 2>/dev/null); case "$c" in *"python -m scripts.col""lect"*) exit 0;; esac; done; exit 1'
}
if collect_running; then
  log "중단: 수집 프로세스가 아직 돌고 있습니다. 끝난 뒤 다시 실행하세요."
  exit 1
fi

# 0-2. 상세 미진행 확인 (수집이 한도로 멈췄다면 여기서 멈춤)
PENDING="$(psql_q "select count(*) from collect_candidates where judge_state in (1,2) and detail_state = '미진행'" | tr -d '[:space:]')"
DONE="$(psql_q "select count(*) from collect_candidates where judge_state in (1,2) and detail_state = '완료'" | tr -d '[:space:]')"
log "상세 완료 $DONE 건, 상세 미진행 $PENDING 건"
if [ "${PENDING:-1}" != "0" ]; then
  log "중단: 상세 미진행이 남아 있습니다. 수집을 다시 이어서 실행한 뒤 다시 돌리세요. (아래 단계는 하지 않음)"
  exit 2
fi

# 1. 백업
BACKUP="$OUT_DIR/jobboard_$STAMP.sql.gz"
if docker compose exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" "$POSTGRES_DB"' | gzip > "$BACKUP"; then
  log "백업 완료: $BACKUP ($(du -h "$BACKUP" | cut -f1))"
else
  log "중단: 백업 실패. 삭제 단계는 하지 않습니다."
  exit 3
fi

# 2. 중복 정리: 미리보기 → 기준 확인 → 적용
docker compose exec -T api python -m scripts.dedupe_cross_site > "$OUT_DIR/dedupe_preview.json"
TO_DELETE="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["삭제 대상 수"])' "$OUT_DIR/dedupe_preview.json" 2>/dev/null || echo 0)"
log "중복 정리 미리보기: 삭제 대상 $TO_DELETE 건 (기준 $DEDUPE_MAX 건 이하일 때만 적용)"
if [ "$TO_DELETE" -gt 0 ] && [ "$TO_DELETE" -le "$DEDUPE_MAX" ]; then
  docker compose exec -T api python -m scripts.dedupe_cross_site --apply > "$OUT_DIR/dedupe_apply.json"
  log "중복 정리 적용 완료 (삭제 표시, 행은 남음)"
elif [ "$TO_DELETE" -gt "$DEDUPE_MAX" ]; then
  log "중복 정리 적용 안 함: 기준 초과. 미리보기 파일을 확인하세요."
fi

# 3. 항목 채우기 (AI). 한 번에 DETAIL_BATCH 건씩, 순서대로
done_n=0
round=0
while [ "$done_n" -lt "$DETAIL_TOTAL" ]; do
  round=$((round + 1))
  docker compose exec -T api python -m scripts.detail_check --max "$DETAIL_BATCH" --apply > "$OUT_DIR/detail_round_$round.json" 2>&1
  rc=$?
  log "항목 채우기 $round회차 (최대 $DETAIL_BATCH건) 종료 코드 $rc"
  if [ "$rc" -ne 0 ]; then
    log "중단: 항목 채우기 오류. 로그 $OUT_DIR/detail_round_$round.json 확인"
    break
  fi
  done_n=$((done_n + DETAIL_BATCH))
  # 더 채울 공고가 없으면 결과에 0건으로 나옴
  if grep -q '"확인": 0\|"대상": 0' "$OUT_DIR/detail_round_$round.json" 2>/dev/null; then
    log "항목 채우기 대상이 없어 종료"
    break
  fi
done

log "완료. 요약: $SUMMARY"
