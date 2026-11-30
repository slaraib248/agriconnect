"""In-app notification persistence + WebSocket push + optional email/SMS hooks."""

from sqlalchemy.orm import Session

from app.models.platform import Notification


def create_notification(
    db: Session,
    user_id: int,
    category: str,
    title: str,
    message: str,
    link_path: str | None = None,
) -> Notification:
    notif = Notification(
        user_id=user_id,
        category=category,
        title=title,
        message=message,
        link_path=link_path,
        channel="in_app",
    )
    db.add(notif)
    db.flush()
    return notif


def serialize_notification(notif: Notification) -> dict:
    return {
        "id": notif.id,
        "user_id": notif.user_id,
        "category": notif.category,
        "title": notif.title,
        "message": notif.message,
        "link_path": notif.link_path,
        "is_read": notif.is_read,
        "channel": notif.channel,
        "created_at": notif.created_at.isoformat(),
    }
