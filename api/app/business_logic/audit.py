from sqlalchemy.orm import Session

from app.models import AuditLog


def record(db: Session, user_id: int | None, action: str, entity: str = "", entity_id: str = "", **detail) -> None:
    """Append-only trail: who did what, when. Never store report content here."""
    db.add(AuditLog(user_id=user_id, action=action, entity=entity, entity_id=str(entity_id), detail=detail))
