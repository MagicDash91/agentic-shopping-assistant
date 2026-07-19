"""Long-term shopping-preference memory (PRD 8.7): a pgvector-backed
semantic store of durable preferences (preferred brand, budget range,
primary use case) per user. Writes are proposed here with `confirmed=False`
and only flip to True through the human-in-the-loop interrupt in
backend/graph/nodes/hitl.py -- this module never confirms its own writes.
"""
from uuid import UUID

from sqlalchemy import delete
from sqlalchemy.orm import Session

from backend.db.models import UserPreference
from backend.knowledge.embeddings import get_embedder


def propose_preference(db: Session, user_id: UUID, preference_type: str, preference_value: str) -> UserPreference:
    """Upserts an unconfirmed preference row awaiting HITL approval. Existing
    confirmed preferences of the same type are left untouched until the new
    proposal is itself confirmed (see confirm_preference)."""
    embedding = get_embedder().embed_one(f"{preference_type}: {preference_value}")

    existing = (
        db.query(UserPreference)
        .filter(
            UserPreference.user_id == user_id,
            UserPreference.preference_type == preference_type,
            UserPreference.confirmed.is_(False),
        )
        .one_or_none()
    )
    if existing:
        existing.preference_value = preference_value
        existing.embedding = embedding
        return existing

    pending = UserPreference(
        user_id=user_id,
        preference_type=preference_type,
        preference_value=preference_value,
        embedding=embedding,
        confirmed=False,
    )
    db.add(pending)
    db.flush()
    return pending


def confirm_preference(db: Session, preference_id: UUID) -> None:
    """Called only after the HITL interrupt is explicitly approved.
    Replaces any prior confirmed preference of the same type/user (the
    `uq_user_preference_type` constraint means at most one confirmed row
    per user+type survives)."""
    pending = db.get(UserPreference, preference_id)
    if pending is None:
        return

    db.execute(
        delete(UserPreference).where(
            UserPreference.user_id == pending.user_id,
            UserPreference.preference_type == pending.preference_type,
            UserPreference.preference_id != pending.preference_id,
        )
    )
    pending.confirmed = True


def discard_preference(db: Session, preference_id: UUID) -> None:
    """Called when the HITL interrupt is rejected -- the proposal is dropped."""
    pending = db.get(UserPreference, preference_id)
    if pending is not None:
        db.delete(pending)


def get_confirmed_preferences(db: Session, user_id: UUID) -> list[UserPreference]:
    return db.query(UserPreference).filter(UserPreference.user_id == user_id, UserPreference.confirmed.is_(True)).all()
