from datetime import date

from app.db import SessionLocal
from app.models import Job
from scripts.fill_gaps import pick_targets


def _job(db, key, first, jid_hint):
    j = Job(source_key=key, company="회사", title="개발자", status="접수중",
            raw={"필수": "", "우대": "", "최초 수집": first})
    db.add(j)
    db.flush()
    return j


def test_since_and_only_ids_narrow_targets(client):
    with SessionLocal() as db:
        old = _job(db, "https://www.saramin.co.kr/zf_user/jobs/relay/view?rec_idx=1001", "2026-11-20", 1)
        new = _job(db, "https://www.saramin.co.kr/zf_user/jobs/relay/view?rec_idx=1002", "2026-11-30", 2)
        db.commit()
        old_id, new_id = old.id, new.id
    ref = date(2026, 11, 30)
    with SessionLocal() as db:
        all_ids = {j.id for j in pick_targets(db, ("필수", "우대"), ref, 50)}
        assert {old_id, new_id} <= all_ids
        since_ids = {j.id for j in pick_targets(db, ("필수", "우대"), ref, 50, since=ref)}
        assert new_id in since_ids and old_id not in since_ids
        only = {j.id for j in pick_targets(db, ("필수", "우대"), ref, 50, only_ids={old_id})}
        assert only == {old_id}
