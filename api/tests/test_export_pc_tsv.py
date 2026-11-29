from datetime import date
from pathlib import Path

from scripts import export_pc_tsv as ex
from scripts.collect import parse_detail
from scripts.collect_sources import saramin_company_parse, saramin_parse

FX = Path(__file__).parent / "fixtures"


def test_edu_and_career_buckets():
    assert ex.edu_bucket("대졸↑") == "대졸(학사)"
    assert ex.edu_bucket("석사 이상") == "석사 이상"
    assert ex.edu_bucket("") == ""
    assert ex.career_bucket("경력 5년↑") == "경력"
    assert ex.career_bucket("신입·경력") == "무관"
    assert ex.career_bucket("신입") == "신입"


def test_clean_removes_tabs_and_newlines():
    assert ex.clean("a\tb\nc") == "a b c"
    assert ex.clean(["- 가", "- 나"]) == "- 가 / - 나"


def test_build_row_from_fixtures_has_full_header_and_company_fields():
    items = saramin_parse((FX / "saramin_list.html").read_text(encoding="utf-8"))
    assert items, "목록 픽스처에서 공고를 읽어야 함"
    p = dict(items[0], src="saramin")
    det = parse_detail((FX / "saramin_detail_text.html").read_text(encoding="utf-8"))
    comp = (saramin_company_parse((FX / "saramin_company.html").read_text(encoding="utf-8")) or {}).get("fields") or {}
    row = ex.build_row(1, p, "saramin", det, comp, date(2026, 11, 29))
    assert list(row.keys()) == ex.HEADER
    assert row["사이트"] == "사람인" and row["원문 URL"].startswith("https://www.saramin.co.kr/")
    assert row["최종 확인"] == "11/29"
    assert row["원문 본문"]
    assert all("\t" not in str(v) and "\n" not in str(v) for v in row.values())
