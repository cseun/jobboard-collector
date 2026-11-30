"""테크윙 공고의 회사 설명을 정리하고, 설명 글로 '분야'를 채웁니다. (회사 이름에 '테크윙'이 들어간 공고만)

    python -m scripts.fix_techwing            # 미리보기(저장 안 함)
    python -m scripts.fix_techwing --apply    # 실제 저장

정리 규칙 (카드에 보이는 형식 기준):
  "설명 …, 업종 · 568명"  →  회사 설명·제품: "설명 …"
                              회사 업종(없을 때만): "업종"
                              규모·사원수(없을 때만): "568명"
- 이미 값이 있는 칸은 건드리지 않습니다. 분야도 비어 있을 때만 채웁니다.
- 채운 곳은 '채움 기록'에 남깁니다.
"""
import argparse
import re
from datetime import date

# 보드 분야 이름과 같은 이름. 반도체 후공정·검사 장비 표현을 보강합니다.
RULES = [
    ("🔬 반도체·디스플레이 장비", r"후공정|전공정|프로브|probe\s*station|핸들러|handler|HBM|반도체\s*장비|반도체\s*검사|디스플레이\s*장비|웨이퍼|반도체"),
    ("👁 머신비전·검사장비", r"검사\s*장비|검사장비|계측|비전\s*검사|\bAOI\b|공정\s*검사|검사\s*자동화"),
    ("🏭 공장자동화·스마트팩토리", r"자동화\s*장비|자동화\s*설비|공정\s*자동화|스마트\s*팩토리|스마트팩토리|자동화\s*시스템"),
    ("🔋 2차전지 장비", r"2차\s*전지|이차전지|배터리\s*장비"),
]
MAX_FIELDS = 2
COMPANY_MATCH = "테크윙"
MASHED = re.compile(r"\s*·\s*(\d[\d,]*\s*명)\s*$")      # 끝의 "· 568명"


def split_mashed(text: str) -> tuple[str, str, str]:
    """(설명, 업종, 사원수). 사원수 꼬리가 없으면 설명만 그대로 돌려줍니다."""
    t = (text or "").strip()
    m = MASHED.search(t)
    if not m:
        return t, "", ""
    emp = m.group(1).replace(" ", "")
    body = t[: m.start()]
    parts = body.rsplit(",", 1)
    ind = ""
    if len(parts) == 2 and 0 < len(parts[1].strip()) <= 10 and "(" not in parts[1] and ")" not in parts[1]:
        ind = parts[1].strip()
        body = parts[0]
    return body.strip(), ind, emp


def classify_text(text: str) -> list[str]:
    if not text:
        return []
    return [name for name, pat in RULES if re.search(pat, text, re.I)][:MAX_FIELDS]


def is_blank(v) -> bool:
    if v is None:
        return True
    if isinstance(v, (list, dict)):
        return not v
    return str(v).strip() in ("", "미확인", "-", "원문 확인 필요")


def plan_job(job) -> dict | None:
    """한 공고의 변경안. 바뀔 것이 없으면 None."""
    raw = dict(job.raw or {})
    desc, ind, emp = split_mashed(raw.get("회사 설명·제품") or "")
    changes = {}
    if emp and desc != (raw.get("회사 설명·제품") or "").strip():
        changes["회사 설명·제품"] = desc
    if ind and is_blank(raw.get("회사 업종")):
        changes["회사 업종"] = ind
    if emp and is_blank(raw.get("규모·사원수")):
        changes["규모·사원수"] = emp
    if is_blank(raw.get("분야")):
        fields = classify_text(desc or raw.get("회사 설명·제품") or "")
        if fields:
            changes["분야"] = fields
    return changes or None


def apply_job(job, changes: dict, today: date) -> None:
    raw = dict(job.raw or {})
    log = dict(raw.get("채움 기록") or {})
    for k, v in changes.items():
        raw[k] = v
        if k == "회사 설명·제품":
            log[k] = f"테크윙 설명 정리 {today.isoformat()}"
        else:
            log[k] = f"테크윙 설명 규칙 {today.isoformat()}"
    raw["채움 기록"] = log
    job.raw = raw


def main(argv=None) -> int:
    from app.db import SessionLocal
    from app.models import Job
    ap = argparse.ArgumentParser(description="테크윙 공고 회사 설명 정리 + 분야 채우기(기본: 미리보기)")
    ap.add_argument("--apply", action="store_true")
    a = ap.parse_args(argv)
    today = date.today()
    with SessionLocal() as db:
        jobs = [j for j in db.query(Job).all() if COMPANY_MATCH in (j.company or "")]
        print(f"대상 공고 {len(jobs)}건 (회사 이름에 '{COMPANY_MATCH}')")
        todo = []
        for j in jobs:
            ch = plan_job(j)
            if ch:
                todo.append((j, ch))
                print(f"- id {j.id} | {j.company} | {j.title[:30]}")
                for k, v in ch.items():
                    print(f"    {k}: {v}")
        print(f"변경 예정 {len(todo)}건")
        if not a.apply:
            print("→ 저장하려면 --apply")
            return 0
        for j, ch in todo:
            apply_job(j, ch, today)
        db.commit()
        print(f"저장 완료: {len(todo)}건")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
