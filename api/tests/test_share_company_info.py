import types

from scripts.share_company_info import plan


def job(company, raw):
    return types.SimpleNamespace(company=company, raw=raw)


def test_fills_only_blank_company_info_from_richest_same_company():
    rich = job("(주)로보티즈", {"회사 정보": {"사업내용": "로봇", "업종": "제조"}, "회사 정보 출처": "u", "규모·사원수": "100명"})
    empty = job("로보티즈", {"회사 정보": {}, "규모·사원수": "미확인"})
    other = job("다른회사", {})
    changes = plan([rich, empty, other])
    assert len(changes) == 1
    j, fill = changes[0]
    assert j is empty and fill["회사 정보"] == {"사업내용": "로봇", "업종": "제조"}
    assert fill["규모·사원수"] == "100명" and fill["회사 정보 출처"] == "u"


def test_does_not_overwrite_existing_values():
    rich = job("A사", {"회사 정보": {"사업내용": "x"}, "회사 정보 출처": "u1"})
    own = job("A사", {"회사 정보": {"사업내용": "기존"}})
    assert plan([rich, own]) == []
