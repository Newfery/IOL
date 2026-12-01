from datetime import datetime

from sqlalchemy import Column, DateTime, Integer, String

from src.db.connection import Base


class PasswordResetChallenge(Base):
    __tablename__ = "password_reset_challenge"

    email = Column(String(255), primary_key=True)
    verification_code_hash = Column(String(64), nullable=True)
    reset_token_hash = Column(String(64), nullable=True)
    attempts = Column(Integer, nullable=False, default=0)
    created_at = Column(DateTime(timezone=True), nullable=False)
    verified_at = Column(DateTime(timezone=True), nullable=True)
