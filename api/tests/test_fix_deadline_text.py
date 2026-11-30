import types
from datetime import date

from scripts.fix_deadline_text import clean_due_text, plan


def test_broken_text_keeps_leading_date_and_normal_text_untouched():
    assert clean_due_text("11/26 1112448:00:00") == "11/26"
    assert clean_due_text("12/19") == "12/19"
    assert clean_due_text("11/30 23:59") == "11/30 23:59"
    assert clean_due_text("상시") == "상시"


def test_plan_fixes_when_date_matches_and_skips_when_not():
    ok = types.SimpleNamespace(deadline_text="11/26 1112448:00:00", deadline_date=date(2026, 11, 26))
    bad = types.SimpleNamespace(deadline_text="11/26 1112448:00:00", deadline_date=date(2026, 11, 28))
    fix, skip = plan([ok, bad])
    assert [new for _, new in fix] == ["11/26"]
    assert len(skip) == 1
