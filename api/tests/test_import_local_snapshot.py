import json

from scripts.import_local_snapshot import rows


def test_reads_only_jobs_and_company_cache_from_pg_copy(tmp_path):
    path = tmp_path / "backup.sql"
    path.write_text(
        "COPY public.jobs (id, source_key, company, title, raw, deadline_date) FROM stdin;\n"
        '1\tsaramin:1\t테스트회사\t로봇\\tSW\t' + json.dumps({"필수": "ROS2"}, ensure_ascii=False) + '\t\\N\n'
        "\\.\n"
        "COPY public.shared_data (key, value) FROM stdin;\n"
        'companies\t' + json.dumps({"CSN": {"fields": {"업종": "로봇"}}}, ensure_ascii=False) + '\n'
        "\\.\n"
        "COPY public.user_ai_keys (user_id, ciphertext) FROM stdin;\n1\tsecret\n\\.\n",
        encoding="utf-8")
    found = list(rows(path))
    assert [table for table, _ in found] == ["jobs", "shared_data"]
    assert found[0][1]["title"] == "로봇\tSW" and found[0][1]["deadline_date"] is None
    assert found[1][1]["value"]["CSN"]["fields"]["업종"] == "로봇"
