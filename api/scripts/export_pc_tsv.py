"""PC에서 수집해 TSV 파일 하나로 내보냅니다. DB에 저장하지 않습니다.

    python -m scripts.export_pc_tsv --keywords-file scripts/keywords_ax_ai.txt \
        --watch-file scripts/watch_ax_ai.txt --source saramin,jobkorea --out jobboard_ax_ai.tsv

- 목록 → 상세 → 회사 정보 순서로 읽습니다. 요청 사이 3~5초 쉽니다(Fetcher 기본값).
- 이미 보드에 있는지 확인하지 않습니다(DB를 쓰지 않음). 중복은 원문 URL 기준으로만 뺍니다.
- 이미지 공고는 글자만 남기고 '이미지 공고'로 표시합니다(AI 호출 없음).
- 출력 열은 설계된 헤더 그대로입니다. 값의 탭·줄바꿈은 공백/' / '로 바꿉니다.
"""
import argparse
import csv
import re
from datetime import date
from pathlib import Path

from scripts.collect import DETAIL_URL, Fetcher, crawl, load_keywords, parse_detail, skip_reason, watch_crawl
from scripts.collect_sources import SOURCES, saramin_company_parse, saramin_company_url, jobkorea_parse_detail, wanted_parse_detail
from scripts.sync_sheet import classify
from scripts.text_requirements import parse_sections
from app.dates import today_kst

HEADER = [
    "번호", "사이트", "원문 URL", "학력 구분(필터용)", "경력 구분(필터용)", "분야", "직무 분류", "기업명", "근무 위치",
    "상세 지역", "규모·사원수", "회사 설명·제품", "공고명", "담당 업무", "접수 상태", "마감(KST)", "신입·경력(원문)",
    "학력 요건(원문)", "필수", "우대", "급여(공고)", "전형 절차", "복지", "등록일", "최종 확인", "회사 주소", "대표자명",
    "설립일", "업종", "매출액", "홈페이지", "회사 복지", "회사 정보 출처", "원문 본문",
]
COMPANY_KEYS = {"회사 주소": "주소", "대표자명": "대표자명", "설립일": "설립일", "업종": "업종", "매출액": "매출액",
                "홈페이지": "홈페이지", "회사 복지": "복지", "규모·사원수": "사원수", "회사 설명·제품": "사업내용"}
BODY_MAX = 4000


def clean(v) -> str:
    """탭·줄바꿈을 없애 한 칸에 한 줄로 만듭니다."""
    if v is None:
        return ""
    if isinstance(v, (list, tuple)):
        v = " / ".join(str(x) for x in v if str(x).strip())
    if isinstance(v, dict):
        v = " / ".join(f"{k}: {x}" for k, x in v.items())
    return re.sub(r"\s+", " ", str(v)).strip()


def edu_bucket(text: str) -> str:
    t = clean(text)
    if not t:
        return ""
    if "박사" in t:
        return "박사 이상"
    if "석사" in t:
        return "석사 이상"
    if re.search(r"대졸|대학교|학사|4년제|졸업", t):
        return "대졸(학사)"
    if "고졸" in t:
        return "고졸"
    if re.search(r"학력\s*무관|무관", t):
        return "무관"
    return ""


def career_bucket(text: str) -> str:
    t = clean(text)
    if not t:
        return ""
    if "신입·경력" in t or "경력무관" in t or "경력 무관" in t:
        return "무관"
    if "인턴" in t:
        return "인턴"
    if t.startswith("신입"):
        return "신입"
    if t.startswith("경력"):
        return "경력"
    return ""


def detail_for(src_name: str, p: dict, fetch) -> dict:
    """사이트별 상세 파서 호출. 실패하면 빈 dict(행은 그대로 남김)."""
    try:
        if src_name == "saramin":
            return parse_detail(fetch(DETAIL_URL.format(id=p["id"])))
        if src_name == "jobkorea":
            return jobkorea_parse_detail(fetch(SOURCES["jobkorea"].view(p["id"])))
        if src_name == "wanted":
            return wanted_parse_detail(fetch(SOURCES["wanted"].detail_url(p["id"])))
    except Exception as e:  # 한 건 실패가 전체를 멈추지 않게
        return {"_error": f"{type(e).__name__}"}
    return {}


def company_for(p: dict, fetch, cache: dict) -> dict:
    csn = p.get("csn")
    if not csn:
        return {}
    if csn not in cache:
        try:
            comp = saramin_company_parse(fetch(saramin_company_url(csn))) or {}
            cache[csn] = comp.get("fields") or {}
        except Exception:
            cache[csn] = {}
    return cache[csn]


def build_row(no: int, p: dict, src_name: str, det: dict, comp: dict, ref: date) -> dict:
    site = SOURCES[src_name].site
    text = det.get("text") or ""
    is_image = bool(det.get("is_image"))
    sections = parse_sections(text) if text and not is_image else {}
    cls = classify(p["title"], p["company"])
    due_raw = p.get("due_raw") or ""
    row = {h: "" for h in HEADER}
    row.update({
        "번호": no, "사이트": site, "원문 URL": SOURCES[src_name].view(p["id"]),
        "학력 구분(필터용)": edu_bucket(p.get("edu")), "경력 구분(필터용)": career_bucket(p.get("career")),
        "분야": ", ".join(cls.get("분야", [])), "직무 분류": ", ".join(cls.get("직무 분류", [])),
        "기업명": p["company"], "근무 위치": clean(p.get("loc")) or clean(det.get("근무지")),
        "공고명": p["title"], "접수 상태": clean(p.get("status")) or "접수중",
        "마감(KST)": due_raw, "신입·경력(원문)": clean(p.get("career")), "학력 요건(원문)": clean(p.get("edu")),
        "등록일": p.get("day") if p.get("day_kind") == "등록일" else "", "최종 확인": ref.strftime("%m/%d"),
        "회사 정보 출처": saramin_company_url(p["csn"]) if p.get("csn") else "",
    })
    # 상세: 필수·우대·담당 업무·전형·급여·복지
    row["담당 업무"] = clean(sections.get("담당 업무") or det.get("담당 업무"))
    row["필수"] = clean(sections.get("필수") or det.get("필수"))
    row["우대"] = clean(sections.get("우대") or det.get("우대"))
    row["전형 절차"] = clean(sections.get("전형 절차") or det.get("전형 절차"))
    row["급여(공고)"] = clean(sections.get("급여") or det.get("급여"))
    row["복지"] = clean(sections.get("복지") or det.get("복지"))
    row["원문 본문"] = clean(text)[:BODY_MAX] if text else ("이미지 공고" if is_image else "")
    if is_image:
        row["상세 지역"] = "이미지 공고"
    # 회사 정보(사람인 기업정보)
    for col, key in COMPANY_KEYS.items():
        if comp.get(key):
            row[col] = clean(comp[key])
    return row


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--keywords-file", default="scripts/keywords_ax_ai.txt")
    ap.add_argument("--watch-file", default="scripts/watch_ax_ai.txt")
    ap.add_argument("--source", default="saramin,jobkorea", help="saramin · jobkorea · wanted (쉼표 구분)")
    ap.add_argument("--out", default="jobboard_ax_ai.tsv")
    ap.add_argument("--max-new", type=int, default=0, help="0이면 제한 없음")
    ap.add_argument("--no-company", action="store_true", help="회사 정보 페이지를 읽지 않음")
    a = ap.parse_args(argv)

    ref = today_kst()
    sources = [s.strip() for s in a.source.split(",") if s.strip()]
    keywords = load_keywords(Path(a.keywords_file))
    watch = [ln.strip() for ln in Path(a.watch_file).read_text(encoding="utf-8").splitlines()
             if ln.strip() and not ln.startswith("#")] if a.watch_file and Path(a.watch_file).exists() else []
    fetch = Fetcher().get
    known: set[str] = set()          # DB를 쓰지 않으므로 빈 집합 (URL 기준 중복은 seen으로 뺌)
    seen: dict = {}
    skipped: dict = {}
    say = print

    for name in sources:
        crawl(keywords, known, fetch, ref, say=say, skip=lambda p: skip_reason(p), src=SOURCES[name], seen=seen, skipped=skipped)
    if watch:
        watch_crawl(watch, known, fetch, ref, sources, seen, skipped, lambda p: skip_reason(p), say, 10)

    new = list(seen.values())
    if a.max_new:
        new = new[: a.max_new]

    cache: dict = {}
    rows = []
    for no, p in enumerate(new, 1):
        src_name = p.get("src", "saramin")
        det = detail_for(src_name, p, fetch)
        comp = {} if a.no_company else company_for(p, fetch, cache)
        rows.append(build_row(no, p, src_name, det, comp, ref))
        say(f"  [{no}/{len(new)}] {SOURCES[src_name].site} · {p['company']} — {p['title'][:30]}")

    out = Path(a.out)
    with out.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f, delimiter="\t", lineterminator="\n", quoting=csv.QUOTE_MINIMAL)
        w.writerow(HEADER)
        for r in rows:
            w.writerow([r[h] for h in HEADER])

    missing = {h: sum(1 for r in rows if not r[h]) for h in ("필수", "우대", "회사 주소", "원문 본문")}
    say(f"완료: {len(rows)}건 → {out}")
    say(f"빈칸: {missing}")
    say(f"건너뜀 사유: {dict(skipped)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
