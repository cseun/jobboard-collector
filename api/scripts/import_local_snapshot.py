"""운영 pg_dump의 공고·공용 회사 캐시만 PC SQLite로 가져온다.

python -m scripts.import_local_snapshot --sql C:/Users/User/Downloads/jobboard_latest.sql --db ../work/local_lab.sqlite

개인 계정·지원 이력·API 키는 가져오지 않는다. 원본 SQL은 수정하지 않는다.
"""
import argparse
import gzip
import json
import os
import re
from datetime import date, datetime
from pathlib import Path


COPY = re.compile(r'^COPY (?:public\.)?"?(jobs|shared_data)"? \((.*?)\) FROM stdin;$')
ESCAPE = re.compile(r"\\(x[0-9a-fA-F]{2}|[0-7]{1,3}|.)")
DATES = {"deadline_date", "posted_date", "first_seen"}
TIMESTAMPS = {"updated_at"}


def unescape(value: str):
    if value == r"\N":
        return None
    def replace(m):
        code = m.group(1)
        if code.startswith("x"):
            return chr(int(code[1:], 16))
        if code[0] in "01234567":
            return chr(int(code, 8))
        return {"t": "\t", "n": "\n", "r": "\r", "b": "\b", "f": "\f", "v": "\v"}.get(code, code)
    return ESCAPE.sub(replace, value)


def rows(path: Path):
    opener = gzip.open if path.suffix == ".gz" else open
    table, cols = None, []
    with opener(path, "rt", encoding="utf-8") as file:
        for line in file:
            line = line.rstrip("\n")
            if line.endswith("\r"):
                line = line[:-1]
            if table:
                if line == r"\.":
                    table, cols = None, []
                    continue
                values = [unescape(x) for x in line.split("\t")]
                if len(values) != len(cols):
                    raise ValueError(f"{table}: COPY 열 개수가 맞지 않습니다")
                row = dict(zip(cols, values))
                for k in DATES & row.keys():
                    row[k] = date.fromisoformat(row[k]) if row[k] else None
                for k in TIMESTAMPS & row.keys():
                    row[k] = datetime.fromisoformat(row[k]).replace(tzinfo=None) if row[k] else None
                for k in ("raw", "value"):
                    if k in row:
                        row[k] = json.loads(row[k]) if row[k] else {}
                if table == "jobs":
                    row["id"] = int(row["id"])
                yield table, row
            else:
                match = COPY.match(line)
                if match:
                    table, cols = match.group(1), [s.strip().strip('"') for s in match.group(2).split(",")]


def import_snapshot(sql: Path, db_path: Path) -> dict:
    if not sql.is_file():
        raise FileNotFoundError(sql)
    if db_path.exists():
        raise FileExistsError(f"기존 로컬 DB를 덮어쓰지 않습니다: {db_path}")
    db_path.parent.mkdir(parents=True, exist_ok=True)
    os.environ["DATABASE_URL"] = f"sqlite:///{db_path.resolve().as_posix()}"
    from app.db import Base, engine
    from app.models import Job, SharedData  # noqa: F401 — 테이블 등록

    counts = {"jobs": 0, "shared_data": 0}
    Base.metadata.create_all(engine)
    try:
        with engine.begin() as conn:
            for table, row in rows(sql):
                model = Job if table == "jobs" else SharedData
                allowed = set(model.__table__.columns.keys())
                conn.execute(model.__table__.insert().values(**{k: v for k, v in row.items() if k in allowed}))
                counts[table] += 1
            if not counts["jobs"]:
                raise ValueError("공고 COPY 데이터를 찾지 못했습니다. pg_dump 형식을 확인하세요.")
    except Exception:
        engine.dispose()
        db_path.unlink(missing_ok=True)
        raise
    return {**counts, "db": str(db_path)}


def main(argv=None):
    ap = argparse.ArgumentParser(description="pg_dump의 공고·공용 캐시만 로컬 SQLite로 가져오기")
    ap.add_argument("--sql", type=Path, required=True)
    ap.add_argument("--db", type=Path, required=True)
    args = ap.parse_args(argv)
    print(json.dumps(import_snapshot(args.sql, args.db), ensure_ascii=False))


if __name__ == "__main__":
    main()
