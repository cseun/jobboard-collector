"""구글 시트 '채용공고' 탭에 없는 공고를 DB에서 지운다. (기본: 미리보기)

    python -m scripts.prune_to_sheet 채용공고.csv            # 미리보기: 남길 것/지울 것 수
    python -m scripts.prune_to_sheet 채용공고.csv --apply    # 실제 삭제 (먼저 pg_dump 백업)

CSV는 시트의 '채용공고' 탭을 파일 > 다운로드 > CSV로 받은 것입니다.
'원문 URL' 열에서 URL을 읽습니다(한 칸에 여러 URL이 ' | '로 묶여 있으면 모두 인정).
안전장치: 시트에서 읽은 URL이 MIN_KEEP개보다 적으면 중단합니다.
"""
import argparse
import csv
import sys

from scripts.sync_sheet import canon

MIN_KEEP = 500


def keep_keys(csv_path: str) -> set[str]:
    keys = set()
    with open(csv_path, encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if "원문 URL" not in (reader.fieldnames or []):
            raise SystemExit("CSV에 '원문 URL' 열이 없습니다.")
        for row in reader:
            for part in (row.get("원문 URL") or "").split("|"):
                part = part.strip()
                if part.startswith("http"):
                    keys.add(canon(part))
    return keys


def main(argv=None) -> int:
    from app.db import SessionLocal
    from app.models import Job
    ap = argparse.ArgumentParser(description="시트에 없는 DB 공고 삭제(기본: 미리보기)")
    ap.add_argument("csv")
    ap.add_argument("--apply", action="store_true")
    a = ap.parse_args(argv)
    keep = keep_keys(a.csv)
    print(f"시트에서 읽은 URL 키: {len(keep)}개")
    if len(keep) < MIN_KEEP:
        print(f"중단: 키가 {MIN_KEEP}개보다 적습니다. CSV가 맞는지 확인하세요.")
        return 2
    with SessionLocal() as db:
        jobs = list(db.query(Job).all())
        # 직무 분할과 관련된 공고(직무 공고·원본 합본)는 시트에 없어도 남긴다
        def is_split(j):
            r = j.raw or {}
            return bool(r.get('합본 공고 키') or r.get('합본 공고 표시') or r.get('직무별 공고 키'))
        drop = [j for j in jobs if canon(j.source_key) not in keep and not is_split(j)]
        protected = sum(1 for j in jobs if canon(j.source_key) not in keep and is_split(j))
        print(f'직무 분할 공고(보호): {protected}건')
        kept = len(jobs) - len(drop)
        print(f"DB 공고 {len(jobs)}건 → 남김 {kept}건, 삭제 {len(drop)}건")
        for j in drop[:10]:
            print(f"  예: id {j.id} | {j.company} | {j.title[:30]}")
        if not a.apply:
            print("→ 실행하려면 --apply (먼저 백업)")
            return 0
        from app.models import utcnow
        db.query(Job).filter(Job.id.in_([j.id for j in drop])).update({Job.deleted_at: utcnow()}, synchronize_session=False)
        db.commit()
        print(f"삭제 완료: {len(drop)}건, 남은 공고 {db.query(Job).count()}건")
    return 0


if __name__ == "__main__":
    sys.exit(main())
