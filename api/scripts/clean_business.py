"""카드의 '회사 설명·제품'(사람인 사업내용)에서 공고·직무와 관련 없는 항목을 뺍니다.

    python -m scripts.clean_business            # 미리보기: 바뀔 공고 목록만 보여 줌
    python -m scripts.clean_business --apply    # 저장 (먼저 pg_dump 백업)

규칙: 항목(쉼표로 나눈 것)을 남기는 조건
  - 제조·장비·SW·로봇·자동화 등 관련 키워드가 있거나
  - 항목의 단어(2글자 이상)가 공고 제목·본문에 나온다.
  둘 다 아니면 뺀다(예: '부동산 임대', '분양'). 모두 빠지면 원래 값을 그대로 둔다(정보 손실 방지).
"""
import argparse
import json
import re

RELEVANT = re.compile(r"제조|장비|SW|S/W|소프트웨어|로봇|자동화|검사|비전|영상|반도체|디스플레이|전자|전기|기계|AI|인공지능|데이터|시스템|솔루션|개발|연구|IT|정보|통신|네트워크|센서|모터|제어|계측|시험|측정|부품|설비|공정|임베디드|소재|엔지니어링", re.I)


def split_items(text: str) -> list[str]:
    """쉼표로 나누되 괄호 안의 쉼표는 나누지 않는다('의약품(램시마,트룩시마) 연구' 한 항목)."""
    out, cur, depth = [], "", 0
    for ch in text or "":
        if ch in "([（":
            depth += 1
        elif ch in ")]）" and depth:
            depth -= 1
        if ch in ",，" and depth == 0:
            out.append(cur.strip())
            cur = ""
        else:
            cur += ch
    out.append(cur.strip())
    return [x for x in out if x]


def filter_business(text: str, title: str, body: str) -> str:
    items = split_items(text)
    if len(items) < 2:
        return text
    hay = f"{title or ''} {body or ''}".lower()
    keep = []
    for it in items:
        toks = [t.lower() for t in re.findall(r"[0-9A-Za-z가-힣]+", it) if len(t) >= 2]
        if RELEVANT.search(it) or any(t in hay for t in toks):
            keep.append(it)
    return ", ".join(keep) if keep else text


def main(argv=None) -> int:
    import argparse as _ap
    from sqlalchemy import select
    from app.db import SessionLocal
    from app.models import Job
    ap = _ap.ArgumentParser(description="회사 사업내용에서 공고와 무관한 항목 제거(기본은 미리보기)")
    ap.add_argument("--apply", action="store_true")
    a = ap.parse_args(argv)
    changed = []
    with SessionLocal() as db:
        for j in db.execute(select(Job)).scalars():
            raw = dict(j.raw or {})
            old = raw.get("회사 설명·제품") or ""
            new = filter_business(old, j.title or "", raw.get("원문 본문") or "")
            if new and new != old:
                changed.append({"id": j.job_no, "회사": j.company, "전": old[:120], "후": new[:120]})
                if a.apply:
                    raw["회사 설명·제품"] = new
                    j.raw = raw
        if a.apply:
            db.commit()
    print(json.dumps({"mode": "저장함" if a.apply else "미리보기", "바뀔 공고": len(changed), "목록(최대 80)": changed[:80]},
                     ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
