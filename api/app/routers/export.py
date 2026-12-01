"""외부(예약 작업·시트·보드)가 가져가는 읽기 전용 통로. 토큰(EXPORT_TOKEN)이 설정돼 있을 때만 열립니다.

GET /api/export/companies?since=2026-12-01
  헤더 X-Export-Token: <토큰>
  → 그 날짜 이후 처음 수집된 회사별 요약(회사명, 공고 수, 최초 수집일, 사이트, csn, 근무 위치, 공고명 목록)
"""
import hmac
import os
from collections import defaultdict
from datetime import date

from fastapi import APIRouter, Header, HTTPException, Query
from sqlalchemy import select

from ..db import SessionLocal
from ..models import Job

router = APIRouter(prefix="/api/export", tags=["export"])


def _token() -> str:
    return os.environ.get("EXPORT_TOKEN", "").strip()


@router.get("/companies")
def export_companies(since: date = Query(...), x_export_token: str | None = Header(default=None)):
    tok = _token()
    if not tok:
        raise HTTPException(status_code=404)              # 토큰이 없으면 아예 없는 것처럼 보임
    if not x_export_token or not hmac.compare_digest(x_export_token, tok):
        raise HTTPException(status_code=401, detail="토큰이 맞지 않습니다")
    with SessionLocal() as db:
        jobs = list(db.execute(select(Job).where(Job.first_seen >= since).order_by(Job.id)).scalars())
    by = defaultdict(lambda: {"공고 수": 0, "최초 수집일": None, "사이트": set(), "csn": None, "근무 위치": set(), "공고명": []})
    for j in jobs:
        c = by[j.company or "(회사명 없음)"]
        raw = j.raw or {}
        c["공고 수"] += 1
        fs = j.first_seen.isoformat() if j.first_seen else None
        if fs and (c["최초 수집일"] is None or fs < c["최초 수집일"]):
            c["최초 수집일"] = fs
        c["사이트"].add((j.source_key or "").split(":", 1)[0])
        c["csn"] = c["csn"] or raw.get("csn")
        if raw.get("근무 위치"):
            c["근무 위치"].add(str(raw["근무 위치"]))
        c["공고명"].append(j.title or "")
    out = []
    for name, c in sorted(by.items(), key=lambda kv: -kv[1]["공고 수"]):
        out.append({"회사": name, "공고 수": c["공고 수"], "최초 수집일": c["최초 수집일"],
                    "사이트": sorted(s for s in c["사이트"] if s), "csn": c["csn"],
                    "근무 위치": sorted(c["근무 위치"]), "공고명": c["공고명"]})
    return {"since": since.isoformat(), "회사 수": len(out), "회사": out}
