import types
from datetime import date

from scripts.recheck_uncertain import parse, targets


def job(rel, status="접수중", body="본문 " * 60, mark=None):
    raw = {"관련도": rel, "원문 본문": body}
    if mark:
        raw["△ 재판정"] = mark
    return types.SimpleNamespace(company="A", title="B", status=status, raw=raw)


def test_targets_only_unchecked_active_uncertain_with_body():
    jobs = [job("△"), job("○"), job("△", status="마감"), job("△", body="짧음"), job("△", mark="2026-11-29")]
    assert len(targets(jobs, 10)) == 1


def test_parse_accepts_only_circle_or_cross():
    assert parse({"판정": "○", "이유": "로봇 SW"}) == ("○", "로봇 SW")
    assert parse({"판정": "?", "이유": "x"}) is None
    assert parse("not dict") is None
