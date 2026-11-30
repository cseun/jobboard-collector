"""대시보드 상단에 띄울 '확인 필요' 알림. 공용 데이터(shared_data, key='alerts')에 쌓는다."""
from datetime import date

from sqlalchemy.orm import Session

from .models import SharedData

KEY = "alerts"
KEEP = 30


def add_alert(db: Session, kind: str, title: str, detail: str, day: date | None = None) -> None:
    row = db.get(SharedData, KEY) or SharedData(key=KEY, value=[])
    db.add(row)
    items = list(row.value or [])
    items.append({"종류": kind, "title": title[:120], "detail": detail[:400], "날짜": (day or date.today()).isoformat()})
    row.value = items[-KEEP:]
