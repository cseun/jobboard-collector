"""공고 복지 대표 항목과 매칭 키워드(DB 테이블 welfare_keywords).

- 처음 한 번 기본 목록을 넣고, 이후에는 DB 값을 그대로 씁니다(관리자가 DB에서 바꿔도 됨).
- 분류는 SQL LIKE로 합니다: 본문 복지 문장에 keyword가 들어 있으면 그 category가 붙습니다.
"""
from sqlalchemy import text as sql_text

DEFAULT_WELFARE = [
    ("식사 지원", "식사"), ("식사 지원", "식대"), ("식사 지원", "구내식당"), ("식사 지원", "점심"), ("식사 지원", "간식"),
    ("교통·통근 지원", "통근"), ("교통·통근 지원", "교통"), ("교통·통근 지원", "셔틀"), ("교통·통근 지원", "차량"),
    ("주거 지원", "기숙사"), ("주거 지원", "사택"), ("주거 지원", "주거"), ("주거 지원", "숙소"),
    ("건강검진·의료", "건강검진"), ("건강검진·의료", "의료"), ("건강검진·의료", "검진"),
    ("교육·자기계발", "교육"), ("교육·자기계발", "자기계발"), ("교육·자기계발", "도서"), ("교육·자기계발", "본인학자금"), ("교육·자기계발", "자격증"),
    ("경조사 지원", "경조"), ("경조사 지원", "생일"), ("경조사 지원", "축의"), ("경조사 지원", "조의"),
    ("휴가·휴직", "휴가"), ("휴가·휴직", "휴직"), ("휴가·휴직", "연차"), ("휴가·휴직", "반차"),
    ("출산·육아 지원", "출산"), ("출산·육아 지원", "육아"), ("출산·육아 지원", "보육"), ("출산·육아 지원", "어린이집"), ("출산·육아 지원", "자녀학자금"), ("출산·육아 지원", "가족수당"),
    ("성과급·인센티브", "성과급"), ("성과급·인센티브", "인센티브"), ("성과급·인센티브", "상여"), ("성과급·인센티브", "보너스"), ("성과급·인센티브", "스톡옵션"),
    ("재택·유연근무", "재택"), ("재택·유연근무", "유연"), ("재택·유연근무", "탄력"), ("재택·유연근무", "시차"),
    ("명절·생일 선물", "명절선물"), ("명절·생일 선물", "생일선물"), ("명절·생일 선물", "선물"),
    ("장기근속 포상", "장기근속"), ("장기근속 포상", "우수사원포상"),
    ("사내동호회·체육", "동호회"), ("사내동호회·체육", "체육"),
    ("복지포인트", "복지포인트"), ("복지포인트", "복지 포인트"),
]
MAX_CATEGORIES = 6


def seed_welfare(db) -> int:
    """키워드 표가 비어 있으면 기본 목록을 넣는다. 넣은 건수를 돌려준다."""
    from .models import WelfareKeyword
    if db.query(WelfareKeyword).count():
        return 0
    cats: list[str] = []
    for cat, _ in DEFAULT_WELFARE:
        if cat not in cats:
            cats.append(cat)
    for i, (cat, kw) in enumerate(DEFAULT_WELFARE):
        db.add(WelfareKeyword(category=cat, keyword=kw, sort=cats.index(cat)))
    db.commit()
    return len(DEFAULT_WELFARE)


def welfare_categories(db, body: str) -> list[str]:
    """복지 문장(한 덩어리)에서 LIKE로 대표 항목을 찾는다. 많아도 MAX_CATEGORIES개까지."""
    if not (body or "").strip():
        return []
    rows = db.execute(sql_text(
        "SELECT category FROM welfare_keywords WHERE :t LIKE '%' || keyword || '%' "
        "GROUP BY category ORDER BY MIN(sort) LIMIT :n"),
        {"t": body, "n": MAX_CATEGORIES}).scalars().all()
    return list(rows)
