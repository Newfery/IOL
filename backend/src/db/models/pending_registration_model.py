from datetime import datetime

from sqlalchemy import Column, DateTime, Integer, String

from src.db.connection import Base


class PendingRegistration(Base):
    __tablename__ = "pending_registration"

    email = Column(String(255), primary_key=True)
    nombre = Column(String, nullable=False)
    cuit = Column(String(11), nullable=False)
    perfil_riesgo = Column(String, nullable=False)
    password_hash = Column(String, nullable=False)
    password_fingerprint = Column(String(64), nullable=False)
    verification_code_hash = Column(String(64), nullable=False)
    attempts = Column(Integer, nullable=False, default=0)
    created_at = Column(DateTime(timezone=True), nullable=False)
