"""회사 설명 칸을 정리한다. 전체 회사 공통. (기본: 미리보기, 외부 AI 호출 없음)

    python -m scripts.clean_company_text            # 미리보기
    python -m scripts.clean_company_text --apply    # 저장

정리 규칙: "설명 …, 업종 · N명" 형식을 나눈다.
  회사 설명·제품 → 설명 부분만
  회사 업종(없을 때만) → 업종, 규모·사원수(없을 때만) → N명
분야가 비어 있으면 정리된 설명으로 분야를 채운다(규칙 기반).
이미 값이 있는 칸은 건드리지 않는다. 채운 곳은 '채움 기록'에 남긴다.
"""
import argparse
import re
from datetime import date

from scripts.sync_sheet import FIELD_RULES

# 보드 분야 이름과 같은 이름. 반도체 후공정·검사 장비 표현을 보강한다.
RULES = [
    ("🔬 반도체·디스플레이 장비", r"후공정|전공정|프로브|probe\s*station|핸들러|handler|HBM|반도체\s*장비|반도체\s*검사|디스플레이\s*장비|웨이퍼|반도체"),
    ("👁 머신비전·검사장비", r"검사\s*장비|검사장비|계측|비전\s*검사|\bAOI\b|공정\s*검사|검사\s*자동화"),
    ("🏭 공장자동화·스마트팩토리", r"자동화\s*장비|자동화\s*설비|공정\s*자동화|스마트\s*팩토리|스마트팩토리|자동화\s*시스템"),
    ("🔋 2차전지 장비", r"2차\s*전지|이차전지|배터리\s*장비"),
] + FIELD_RULES
MAX_FIELDS = 2
MASHED = re.compile(r"\s*·\s*(\d[\d,]*\s*명)\s*$")


def split_mashed(text: str) -> tuple[str, str, str]:
    """(설명, 업종, 사원수). 사원수 꼬리가 없으면 설명만 돌려준다."""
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


def plan_job(raw: dict) -> dict | None:
    """한 공고의 변경안. 바꿀 것이 없으면 None."""
    raw = raw or {}
    original = raw.get("회사 설명·제품") or ""
    desc, ind, emp = split_mashed(original)
    changes = {}
    if emp and desc != str(original).strip():
        changes["회사 설명·제품"] = desc
    if ind and is_blank(raw.get("회사 업종")):
        changes["회사 업종"] = ind
    if emp and is_blank(raw.get("규모·사원수")):
        changes["규모·사원수"] = emp
    if is_blank(raw.get("분야")):
        fields = classify_text(desc or str(original))
        if fields:
            changes["분야"] = fields
    return changes or None


def apply_raw(raw: dict, changes: dict, today: date) -> dict:
    out = dict(raw or {})
    log = dict(out.get("채움 기록") or {})
    for k, v in changes.items():
        out[k] = v
        log[k] = f"회사 설명 정리 {today.isoformat()}"
    out["채움 기록"] = log
    return out


def main(argv=None) -> int:
    from app.db import SessionLocal
    from app.models import Job
    ap = argparse.ArgumentParser(description="회사 설명 칸 정리(전체 공통, 기본: 미리보기)")
    ap.add_argument("--apply", action="store_true")
    a = ap.parse_args(argv)
    today = date.today()
    with SessionLocal() as db:
        jobs = list(db.query(Job).all())
        todo = [(j, ch) for j in jobs if (ch := plan_job(j.raw or {}))]
        print(f"정리할 공고 {len(todo)}건")
        for j, ch in todo[:10]:
            print(f"  id {j.id} | {j.company} | {list(ch)}")
        if not a.apply:
            print("→ 저장하려면 --apply")
            return 0
        for j, ch in todo:
            j.raw = apply_raw(j.raw or {}, ch, today)
        db.commit()
        print(f"저장 완료: {len(todo)}건")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
