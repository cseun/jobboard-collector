from scripts.compare_senior_prompts import LABELS, score


def test_score_counts_matching_fields():
    assert score(("예", "예"), {"대상": "예", "신입또는팀원": "예"})["맞음"] == 2
    assert score(("예", "모름"), {"대상": "예", "신입또는팀원": "예"})["맞음"] == 1
    assert score(("예", "예"), None)["맞음"] == 0


def test_labels_are_the_three_confirmed_postings():
    assert set(LABELS) == {2623, 2624, 2408}
