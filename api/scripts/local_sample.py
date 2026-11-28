"""PC에서 새 공고 후보 원문을 AI API 없이 저장한다.

python -m scripts.local_sample collect --out ../work/local_sample.json
운영 DB를 변경하지 않는다.
"""
import argparse
import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urljoin

import httpx

from scripts import collect as co
from scripts.collect_sources import SOURCES, jobkorea_parse_detail, jobkorea_parse_frame, jobkorea_status, saramin_status
from scripts.text_requirements import parse_sections

def save(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def fetch_candidate(p: dict, fetch) -> dict:
    src, rid = p["src"], p["id"]
    url = SOURCES[src].view(rid)
    item = {"key": f"{src}:{rid}", "company": p["company"], "title": p["title"], "posting_url": url,
            "collected_at_utc": datetime.now(timezone.utc).isoformat(), "source": src}
    if src == "jobkorea":
        html = fetch(url)
        info = jobkorea_parse_detail(html)
        item["status"] = jobkorea_status(html)
        if not info["text"] and info["iframe"]:
            info = {**info, **jobkorea_parse_frame(fetch(urljoin(url, info["iframe"]))) }
            item["body_source"] = "잡코리아 별도 HTML"
        item["company_fields"] = info.get("company_fields") or {}
    else:
        html = fetch(SOURCES[src].detail_url(rid))
        info = co.parse_detail(html)
        item["status"] = saramin_status(fetch(url))
        item["csn"] = p.get("csn") or ""
        item["body_source"] = "사람인 상세 HTML"
    item["text"] = (info.get("text") or "")[:co.BODY_KEEP]
    item["text_length"] = len(info.get("text") or "")
    item["images"] = info.get("images") or []
    item["is_image"] = bool(info.get("is_image"))
    item["sections_by_rule"] = parse_sections(item["text"]) if not item["is_image"] else {}
    item["failure_reason"] = ("이미지 OCR 검증 대기" if item["is_image"] else
                              "본문 읽기 실패" if not item["text"] else
                              "항목 구분 실패" if not item["sections_by_rule"].get("담당 업무") or not item["sections_by_rule"].get("필수") else "")
    return item


def collect(out: Path, limit: int, keywords: list[str], sources: list[str], known: set[str] | None = None) -> dict:
    fetcher = co.Fetcher(sleep=(1.0, 2.0), max_requests=120)
    data = {"collected_at_utc": datetime.now(timezone.utc).isoformat(), "keywords": keywords,
            "sources": sources, "records": [], "errors": [], "skipped": []}
    seen = set()
    known = known or set()
    for source_index, source in enumerate(sources):
        remaining = limit - len(data["records"])
        source_quota = remaining if source_index == len(sources) - 1 else min(remaining, (limit + len(sources) - 1) // len(sources))
        source_added = 0
        result = co.crawl(keywords, known, fetcher.get, co.today_kst(), stop_known=99, max_pages=1,
                          say=lambda *_: None, src=SOURCES[source], skip=lambda p: co.skip_reason(p, co.MAX_CAREER, co.load_exclude(), False))
        if result["blocked"]:
            data["errors"].append(f"{source}: {result['blocked']}")
            continue
        for p in result["new"]:
            key = f"{source}:{p['id']}"
            if key in seen:
                continue
            seen.add(key)
            try:
                record = fetch_candidate(p, fetcher.get)
            except (httpx.HTTPError, co.Blocked) as exc:
                data["errors"].append(f"{key}: {type(exc).__name__}")
                continue
            status = record["status"] or {}
            if status.get("closed") or (status.get("due") and status["due"] < co.today_kst()):
                continue
            if not status or (not status.get("due") and status.get("kind") not in ("상시", "채용시")):
                record["failure_reason"] = "접수 상태 확인 실패"
            if re.search(r"교육생|훈련생|교육과정|국비지원", record["title"]):
                data["skipped"].append({"key": key, "reason": "채용 공고가 아닌 교육 모집"})
                continue
            if record["is_image"] or len(record["text"]) < 80 or record["failure_reason"] == "접수 상태 확인 실패":
                data["skipped"].append({"key": key, "reason": record["failure_reason"] or "텍스트 원문 부족"})
                continue
            # date 객체는 JSON에 넣기 전에 ISO 문자열로 바꾼다.
            if status.get("due"):
                record["status"] = {**status, "due": status["due"].isoformat()}
            data["records"].append(record)
            source_added += 1
            save(out, data)
            if len(data["records"]) >= limit or source_added >= source_quota:
                break
        if len(data["records"]) >= limit:
            break
    data["site_requests"] = fetcher.n
    save(out, data)
    return {"saved": len(data["records"]), "site_requests": fetcher.n, "errors": data["errors"], "out": str(out)}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="새 공고 후보 5건 PC 원문 수집(AI·운영 DB 변경 없음)")
    ap.add_argument("mode", choices=("collect",))
    ap.add_argument("--out", type=Path, default=Path("../work/local_sample.json"))
    ap.add_argument("--limit", type=int, default=5)
    ap.add_argument("--keywords", default="ROS2,로봇 소프트웨어")
    ap.add_argument("--source", default="saramin,jobkorea")
    args = ap.parse_args(argv)
    if not 1 <= args.limit <= 5:
        ap.error("--limit은 1~5")
    sources = [s.strip() for s in args.source.split(",") if s.strip()]
    if any(s not in ("saramin", "jobkorea") for s in sources):
        ap.error("--source는 saramin,jobkorea만 지원")
    known = set()
    if os.environ.get("DATABASE_URL"):
        from app.db import SessionLocal
        with SessionLocal() as db:
            known = co.known_keys(db)
    result = collect(args.out, args.limit, [x.strip() for x in args.keywords.split(",") if x.strip()], sources, known)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
