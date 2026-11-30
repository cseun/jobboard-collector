import csv

from scripts.prune_to_sheet import keep_keys


def test_reads_urls_and_splits_multi_url_cells(tmp_path):
    p = tmp_path / "s.csv"
    with open(p, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["번호", "원문 URL"])
        w.writerow(["1", "https://www.saramin.co.kr/zf_user/jobs/view?rec_idx=55524610"])
        w.writerow(["2", "https://www.saramin.co.kr/zf_user/jobs/view?rec_idx=55484148 | https://www.saramin.co.kr/zf_user/jobs/view?rec_idx=55484190"])
        w.writerow(["3", "미기재"])
    keys = keep_keys(str(p))
    assert "saramin:55524610" in keys and "saramin:55484148" in keys and "saramin:55484190" in keys
    assert len(keys) == 3
