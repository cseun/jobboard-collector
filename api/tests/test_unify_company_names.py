import types

from scripts.unify_company_names import company_key, pick_name, plan


def job(company):
    return types.SimpleNamespace(company=company, raw={"기업명": company})


def test_key_ignores_legal_prefix_and_spacing():
    assert company_key("(주)로보티즈") == company_key("로보티즈") == company_key("㈜로보티즈")
    assert company_key("투모로 로보틱스") == company_key("투모로로보틱스")


def test_plan_uses_most_common_sheet_name_and_leaves_unknown():
    from collections import Counter
    names = {company_key("로보티즈"): Counter({"로보티즈": 1, "(주)로보티즈": 1}), company_key("A사"): Counter({"A사": 2})}
    jobs = [job("로보티즈"), job("(주)로보티즈"), job("A사"), job("모르는회사")]
    changes, split = plan(jobs, names)
    assert [(old, new) for _, old, new in changes] == [("로보티즈", "(주)로보티즈")]
    assert split and split[0][0] == "(주)로보티즈"


def test_most_common_wins_over_legal_prefix():
    from collections import Counter
    from scripts.unify_company_names import pick_name
    assert pick_name(Counter({"율시스템㈜": 3, "율시스템": 1})) == "율시스템㈜"
    assert pick_name(Counter({"로보티즈": 2, "(주)로보티즈": 1})) == "로보티즈"


def test_db_names_counts_spellings_for_daily_run():
    from scripts.unify_company_names import db_names
    jobs = [job("(주)로보티즈"), job("로보티즈"), job("로보티즈")]
    names = db_names(jobs)
    assert pick_name(names[company_key("로보티즈")]) == "로보티즈"
