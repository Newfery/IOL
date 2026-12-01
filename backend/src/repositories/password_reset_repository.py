from datetime import datetime

from sqlalchemy import func
from sqlalchemy.orm import Session

from src.db.models.password_reset_model import PasswordResetChallenge


class PasswordResetRepository:
    def __init__(self, db: Session):
        self.db = db

    def get_by_email(self, email: str) -> PasswordResetChallenge | None:
        return (
            self.db.query(PasswordResetChallenge)
            .filter(PasswordResetChallenge.email == email)
            .first()
        )

    def get_by_token_hash(self, token_hash: str) -> PasswordResetChallenge | None:
        return (
            self.db.query(PasswordResetChallenge)
            .filter(PasswordResetChallenge.reset_token_hash == token_hash)
            .first()
        )

    def delete_expired_before(self, cutoff: datetime) -> None:
        self.db.query(PasswordResetChallenge).filter(
            func.coalesce(
                PasswordResetChallenge.verified_at,
                PasswordResetChallenge.created_at,
            )
            <= cutoff
        ).delete(synchronize_session=False)
        self.db.commit()

    def save(self, challenge: PasswordResetChallenge) -> None:
        existing = self.get_by_email(challenge.email)
        if existing is not None:
            self.db.delete(existing)
            self.db.flush()
        self.db.add(challenge)
        self.db.commit()

    def delete(self, challenge: PasswordResetChallenge, commit: bool = True) -> None:
        self.db.delete(challenge)
        if commit:
            self.db.commit()
