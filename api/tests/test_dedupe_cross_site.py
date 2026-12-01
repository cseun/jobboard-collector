from scripts.collect import career_min
from scripts.dedupe_cross_site import same_posting, score


def _p(company, title, career="신입", tasks="머신비전 SW 개발", deadline="2026-12-10", cats=("비전·영상처리 SW",)):
    return {"company": company, "title": title, "cats": list(cats), "career": career, "tasks": tasks, "deadline": deadline}


def test_same_posting_across_sites():
    a = _p("(주)테크윙", "머신비전 SW 개발자")
    b = _p("㈜테크윙", "머신비전 SW 개발자 채용")
    assert same_posting(a, b, career_min)


def test_different_when_any_condition_differs():
    a = _p("(주)테크윙", "머신비전 SW 개발자")
    assert not same_posting(a, _p("(주)테크윙", "머신비전 SW 개발자", career="경력 5년 이상"), career_min)
    assert not same_posting(a, _p("(주)테크윙", "머신비전 SW 개발자", deadline="2026-12-20"), career_min)
    assert not same_posting(a, _p("(주)테크윙", "머신비전 SW 개발자", tasks="생산 관리"), career_min)
    assert not same_posting(a, _p("(주)다른회사", "머신비전 SW 개발자"), career_min)


def test_keeps_the_fuller_posting():
    assert score({"담당 업무": "x", "필수": "y"}) > score({"담당 업무": "x"})
