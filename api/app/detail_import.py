"""내 PC가 읽은 공고 상세를 보드 DB에 반영합니다.

- 기존 공고(원문 URL이 같음): 빈칸만 채웁니다. 이미 있는 값은 건드리지 않습니다.
- 새 공고: 필수·담당 업무·원문 본문·회사 정보·접수 상태가 모두 있을 때만 만듭니다(수집기 품질 기준과 같은 취지).
- 기본은 미리보기이고, apply=True일 때만 저장합니다. 미리보기는 DB를 바꾸지 않습니다.
"""
from datetime import date

from .dates import today_kst
from .gaps import PLACEHOLDERS, apply_fill, is_blank
from .models import Job

# 보드 칸 이름 → 요청 필드. gaps.apply_fill이 허용하는 칸(WRITABLE)만 여기서 씁니다.
FILLABLE = {
    "필수": "required", "우대": "preferred", "급여(공고)": "pay", "전형 절차": "process",
    "근무 위치": "location", "복지": "benefits", "신입·경력": "career", "학력 요건": "edu",
}
# apply_fill 허용 밖이지만 빈칸일 때만 넣는 칸
BLANK_ONLY = {"담당 업무": "tasks", "원문 본문": "body"}
STATUS_OK = ("접수중", "상시", "채용시")


def clean(v) -> str:
    text = " ".join(str(v or "").split())
    return "" if text in PLACEHOLDERS else text


def new_job_problem(row) -> str:
    """새 공고를 만들 수 없는 이유. 없으면 빈 문자열."""
    if not (row.company or "").strip() or not (row.title or "").strip():
        return "기업명·공고명 없음"
    if not any(str(row.status or "").startswith(s) for s in STATUS_OK):
        return "접수 상태 확인 안 됨(접수중·상시·채용시 아님)"
    if not clean(row.required):
        return "필수 없음"
    if not clean(row.tasks):
        return "담당 업무 없음"
    if not clean(row.body):
        return "원문 본문 없음"
    if not row.company_info:
        return "회사 정보 없음"
    return ""


def _company_raw(row) -> dict:
    return dict(row.company_info or {})


def merge_existing(job: Job, row, today: date | None = None) -> dict:
    """기존 공고에 빈칸만 채웁니다. {'applied': [...], 'skipped': {...}}"""
    today = today or today_kst()
    fields = {boardcol: getattr(row, attr) for boardcol, attr in FILLABLE.items() if clean(getattr(row, attr))}
    res = apply_fill(job, fields, by="pc", today=today)
    applied, skipped = list(res["applied"]), dict(res["skipped"])
    raw = dict(job.raw or {})
    log = dict(raw.get("채움 기록") or {})
    changed = False
    for col, attr in BLANK_ONLY.items():
        val = clean(getattr(row, attr))
        if val and is_blank(raw.get(col)):
            raw[col] = val
            log[col] = f"pc {today.isoformat()}"
            applied.append(col)
            changed = True
        elif val:
            skipped[col] = "이미 값이 있음"
    if row.company_info and is_blank(raw.get("회사 정보")):
        raw["회사 정보"] = _company_raw(row)
        raw["회사 정보 출처"] = row.company_source or row.url
        log["회사 정보"] = f"pc {today.isoformat()}"
        applied.append("회사 정보")
        changed = True
    if changed:
        raw["채움 기록"] = log
        job.raw = raw
    return {"applied": applied, "skipped": skipped}


def build_new_job(row, today: date | None = None) -> Job:
    today = today or today_kst()
    raw = {
        "구분": "[신규·PC]", "출처": f"{row.source} PC 업로드", "기업명": row.company.strip(),
        "공고명·담당 업무": row.title.strip(), "원문 URL": row.url, "접수 상태": row.status.strip(),
        "마감(KST)": clean(row.deadline), "근무 위치": clean(row.location) or "미확인",
        "신입·경력": clean(row.career), "학력 요건": clean(row.edu), "담당 업무": clean(row.tasks),
        "필수": clean(row.required), "우대": clean(row.preferred), "전형 절차": clean(row.process),
        "급여(공고)": clean(row.pay), "복지": clean(row.benefits), "원문 본문": clean(row.body),
        "회사 정보": _company_raw(row), "회사 정보 출처": row.company_source or row.url,
        "최초 수집": today.isoformat(), "최종 확인": today.strftime("%m/%d"), "상세 확인일": today.isoformat(),
        "채움 기록": {k: f"pc {today.isoformat()}" for k in ("필수", "담당 업무", "원문 본문", "회사 정보")},
    }
    return Job(source_key=row.url, company=row.company.strip(), title=row.title.strip(), location=raw["근무 위치"],
               status=row.status.strip(), deadline_text=raw["마감(KST)"] or None, last_checked=raw["최종 확인"],
               first_seen=today, raw=raw)
