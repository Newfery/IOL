from datetime import datetime

from sqlalchemy.orm import Session

from src.db.models.pending_registration_model import PendingRegistration


class PendingRegistrationRepository:
    def __init__(self, db: Session):
        self.db = db

    def get_by_email(self, email: str) -> PendingRegistration | None:
        return (
            self.db.query(PendingRegistration)
            .filter(PendingRegistration.email == email)
            .first()
        )

    def delete_expired_before(self, cutoff: datetime) -> None:
        self.db.query(PendingRegistration).filter(
            PendingRegistration.created_at <= cutoff
        ).delete(synchronize_session=False)
        self.db.commit()

    def save(self, registration: PendingRegistration) -> None:
        existing = self.get_by_email(registration.email)
        if existing is not None:
            self.db.delete(existing)
            self.db.flush()
        self.db.add(registration)
        self.db.commit()

    def delete(self, registration: PendingRegistration) -> None:
        self.db.delete(registration)
        self.db.commit()
