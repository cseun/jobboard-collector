import pytest

from scripts.multi_role import validate


def payload(role):
    return {"parent_source_key": "https://www.saramin.co.kr/zf_user/jobs/relay/view?rec_idx=1", "roles": [role]}


def test_keyword_miss_is_excluded_without_manual_flag():
    _, selected, excluded = validate(payload({"title": "IT"}))
    assert selected == [] and excluded == ["IT"]


def test_manual_target_with_reason_is_selected():
    _, selected, excluded = validate(payload({"title": "IT", "manual_target": True, "manual_reason": "제조사 사내 ERP 운영"}))
    assert [r["title"] for r in selected] == ["IT"] and excluded == []


def test_manual_target_without_reason_is_rejected():
    with pytest.raises(ValueError):
        validate(payload({"title": "IT", "manual_target": True}))
