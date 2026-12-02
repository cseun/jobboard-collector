"""사람인 면접후기 목록 카드 수집 (로그인 없이 보이는 공개 목록만). 서버 컨테이너에서 실행한다.

    docker compose exec -T api python -m scripts.saramin_reviews --count 1            # 미리보기 (저장 안 함)
    docker compose exec -T api python -m scripts.saramin_reviews --count 10 --apply   # interview_reviews에 저장

- 회사는 활성 공고에 있는 회사 중 아직 처리하지 않은 것부터 순서대로 고른다.
- 목록 페이지를 카드가 없을 때까지 넘기고, 페이지 사이 4~6초 쉰다. 회사 사이 10초 이상 쉰다.
- 같은 후기(출처 saramin, 회사|작성일|직무·기술|질문 앞 3개)는 다시 저장하지 않는다.
- 403, 429면 그 회사에서 중단한다.
"""
import argparse
import hashlib
import json
import random
import re
import time
from datetime import date
from pathlib import Path
from urllib.parse import quote

import httpx
from bs4 import BeautifulSoup
from sqlalchemy import select

from app import config
from app.db import SessionLocal
from app.models import InterviewReview, Job

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"
LIST_URL = ("https://www.saramin.co.kr/zf_user/interview-review?my=0&page={page}&csn=&group_cd="
            "&orderby=registration&career_cd=&job_category=&company_nm={company}")
STATE = Path(config.FILES_DIR) / "saramin_state.json"
MAX_PAGES = 50


def _txt(el) -> str:
    return el.get_text(" ", strip=True) if el is not None else ""


def _core(name: str) -> str:
    return re.sub(r"\(주\)|㈜|주식회사|\s", "", name or "")


def parse_card(card, company: str, url: str) -> dict:
    lis = [_txt(li) for li in card.select("ul.info_interview li")]
    item = {
        "회사": _txt(card.select_one("strong.txt_company")).replace(_txt(card.select_one("span.result")), "").strip(),
        "결과": _txt(card.select_one("span.result")),
        "작성일": _txt(card.select_one("span.txt_date")),
        "직무·기술": lis[0] if len(lis) > 0 else "",
        "시기": lis[1] if len(lis) > 1 else "",
        "경력": lis[2] if len(lis) > 2 else "",
        "후기 주소": url,
    }
    for dl in card.select("dl.review"):
        k, v = re.sub(r"\s+", " ", _txt(dl.select_one("dt"))).strip(), _txt(dl.select_one("dd"))
        if k:
            item[k] = v
    for view in card.select("div.info_view"):
        label = re.sub(r"\s+", " ", _txt(view.select_one("strong.tit_view"))).strip()
        if not label:
            continue
        if label in ("면접 유형", "면접 질문"):
            item[label] = [_txt(li) for li in view.select("li") if _txt(li)]
        else:
            item[label] = _txt(view).replace(label, "", 1).strip()
    item["회사"] = item["회사"] or company
    return item


def item_key(item: dict) -> str:
    qs = "/".join((item.get("면접 질문") or [])[:3])
    raw = "|".join([item.get("회사", ""), item.get("작성일", ""), item.get("직무·기술", ""), qs])
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()


def fetch_company(client: httpx.Client, company: str) -> tuple[list[dict], str]:
    """(후기 목록, 상태). 상태는 'ok' 또는 중단 사유."""
    items: list[dict] = []
    for page in range(1, MAX_PAGES + 1):
        url = LIST_URL.format(page=page, company=quote(_core(company)))   # 검색어는 (주) 등을 뺀 이름
        r = client.get(url, headers={"User-Agent": UA, "Accept-Language": "ko-KR,ko;q=0.9"})
        if r.status_code in (403, 429):
            return items, f"HTTP {r.status_code}로 중단"
        cards = BeautifulSoup(r.text, "html.parser").select(".box_review")
        if not cards:
            break
        for c in cards:
            it = parse_card(c, company, url)
            if _core(it["회사"]) and _core(company) in _core(it["회사"]):   # 검색어와 다른 회사 카드는 버린다
                items.append(it)
        time.sleep(random.uniform(4, 6))
    return items, "ok"


def targets(db, count: int, done: set[str]) -> list[str]:
    names = db.execute(select(Job.company).where(Job.deleted_at.is_(None))).scalars().all()
    seen, out = set(), []
    for n in names:
        if n and n not in seen and n not in done:
            seen.add(n)
            out.append(n)
        if len(out) >= count:
            break
    return out


def save_items(db, company: str, items: list[dict]) -> tuple[int, int]:
    new = dup = 0
    for it in items:
        sid = item_key(it)
        if db.scalar(select(InterviewReview.id).where(InterviewReview.source == "saramin",
                                                      InterviewReview.source_id == sid)):
            dup += 1
            continue
        m = re.search(r"(\d{4})[.\-/](\d{1,2})[.\-/](\d{1,2})", it.get("작성일", ""))
        posted = date(int(m.group(1)), int(m.group(2)), int(m.group(3))) if m else None
        qs = it.get("면접 질문") or []
        raw = "\n".join([f"{k}: {', '.join(v) if isinstance(v, list) else v}" for k, v in it.items()
                         if k not in ("후기 주소",)])
        db.add(InterviewReview(
            source="saramin", source_id=sid, url=it.get("후기 주소", ""), company=company,
            career=it.get("경력") or None, posted_at=posted, result=it.get("결과") or None,
            difficulty=it.get("난이도") or None, questions=qs, raw_text=raw, summary=None,
            job_category=(it.get("직무·기술") or None),   # 카드의 직무 값을 그대로 쓴다 (AI 없음)
            extra={k: v for k, v in it.items() if k not in ("회사", "결과", "작성일", "후기 주소", "면접 질문")},
        ))
        new += 1
    db.commit()
    return new, dup


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="사람인 면접후기 목록 수집(서버)")
    ap.add_argument("--count", type=int, default=1, help="이번에 처리할 회사 수")
    ap.add_argument("--apply", action="store_true", help="실제로 저장 (없으면 미리보기)")
    ap.add_argument("--company", action="append", help="이 회사만 처리 (여러 번 줄 수 있음). 지정하면 처리 기록을 무시")
    a = ap.parse_args(argv)
    done = set(json.loads(STATE.read_text(encoding="utf-8")).get("done", [])) if STATE.exists() else set()
    with SessionLocal() as db:
        names = a.company if a.company else targets(db, a.count, done)
        if not names:
            print("처리할 새 회사가 없습니다.")
            return 0
        report = []
        with httpx.Client(timeout=20, follow_redirects=True) as client:
            for i, co in enumerate(names):
                items, status = fetch_company(client, co)
                new = dup = 0
                if a.apply and items:
                    new, dup = save_items(db, co, items)
                if a.apply and status == "ok":
                    done.add(co)
                    STATE.parent.mkdir(parents=True, exist_ok=True)
                    STATE.write_text(json.dumps({"done": sorted(done)}, ensure_ascii=False), encoding="utf-8")
                report.append({"회사": co, "읽은 카드": len(items), "새로 저장": new, "중복": dup, "상태": status})
                if i < len(names) - 1:
                    time.sleep(random.uniform(10, 15))
    print(json.dumps({"mode": "저장함" if a.apply else "미리보기", "결과": report}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
