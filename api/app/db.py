from sqlalchemy import JSON, create_engine, inspect, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, sessionmaker
from sqlalchemy.pool import StaticPool

from . import config

# Postgres에서는 JSONB, 테스트용 SQLite에서는 일반 JSON
JSONType = JSON().with_variant(JSONB(), "postgresql")

_kwargs: dict = {"pool_pre_ping": True}
if config.DATABASE_URL.startswith("sqlite"):
    _kwargs["connect_args"] = {"check_same_thread": False}
    if ":memory:" in config.DATABASE_URL or config.DATABASE_URL.endswith("sqlite://"):
        _kwargs["poolclass"] = StaticPool

engine = create_engine(config.DATABASE_URL, **_kwargs)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _migrate_job_numbers(conn) -> None:
    """기존 공고에 job_no를 id 순서대로 한 번 붙이고, 이후 새 공고도 자동으로 번호를 받게 합니다(Postgres)."""
    conn.execute(text("CREATE SEQUENCE IF NOT EXISTS jobs_job_no_seq"))
    conn.execute(text("ALTER TABLE jobs ALTER COLUMN job_no SET DEFAULT nextval('jobs_job_no_seq')"))
    conn.execute(text(
        "UPDATE jobs SET job_no = sub.n FROM (SELECT id, nextval('jobs_job_no_seq') AS n FROM jobs WHERE job_no IS NULL ORDER BY id) sub "
        "WHERE jobs.id = sub.id"))
    conn.execute(text('DROP INDEX IF EXISTS "ix_jobs_job_no"'))
    conn.execute(text('CREATE UNIQUE INDEX IF NOT EXISTS "ix_jobs_job_no" ON "jobs" ("job_no")'))


def init_db() -> None:
    """표를 만들고, 이미 있는 표에 새로 생긴 칸(비어도 되는 칸)을 덧붙입니다. 여러 번 불러도 안전합니다.
    (create_all은 새 표만 만들고 기존 표에 칸을 추가하지 않기 때문에 필요합니다.)"""
    Base.metadata.create_all(engine)
    from .welfare import seed_welfare
    from sqlalchemy.orm import sessionmaker as _sm
    with _sm(bind=engine)() as _s:
        seed_welfare(_s)
    insp = inspect(engine)
    with engine.begin() as conn:
        for table in Base.metadata.sorted_tables:
            if not insp.has_table(table.name):
                continue
            have = {c["name"] for c in insp.get_columns(table.name)}
            for col in table.columns:
                if col.name in have or col.primary_key or not col.nullable:
                    continue
                ddl = col.type.compile(dialect=engine.dialect)
                conn.execute(text(f'ALTER TABLE "{table.name}" ADD COLUMN "{col.name}" {ddl}'))
                if col.index:
                    conn.execute(text(f'CREATE INDEX IF NOT EXISTS "ix_{table.name}_{col.name}" ON "{table.name}" ("{col.name}")'))
        if engine.dialect.name == "postgresql" and insp.has_table("jobs"):
            _migrate_job_numbers(conn)
