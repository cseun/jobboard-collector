from scripts.collect import career_min


def test_career_rules():
    assert career_min("경력 (요구 연수 원문 미기재)") == 1
    assert career_min("경력") == 1
    assert career_min("경력무관") == 0
    assert career_min("신입·경력") == 0
    assert career_min("경력 3~5년") == 3
    assert career_min("경력 6년 이상") == 6
    assert career_min("") is None
