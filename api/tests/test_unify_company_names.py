import types

from scripts.unify_company_names import company_key, plan


def job(company):
    return types.SimpleNamespace(company=company, raw={"기업명": company})


def test_key_ignores_legal_prefix_and_spacing():
    assert company_key("(주)로보티즈") == company_key("로보티즈") == company_key("㈜로보티즈")
    assert company_key("투모로 로보틱스") == company_key("투모로로보틱스")


def test_plan_uses_sheet_name_and_skips_unknown_and_ambiguous():
    names = {company_key("(주)로보티즈"): {"(주)로보티즈"}, company_key("A사"): {"A사", "에이사"}}
    jobs = [job("로보티즈"), job("(주)로보티즈"), job("A사"), job("모르는회사")]
    changes, ambiguous = plan(jobs, names)
    assert [(old, new) for _, old, new in changes] == [("로보티즈", "(주)로보티즈")]
    assert ambiguous
