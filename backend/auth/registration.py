"""Persistent portal accounts, separate from the public synthetic account list."""
from uuid import uuid4
import os

from sqlalchemy import Boolean, Column, LargeBinary, String
from sqlalchemy.exc import IntegrityError

from backend.auth import accounts
from backend.core.schemas import Role, InstitutionRole
from backend.db.database import Base, SessionLocal


class Registration(Base):
    __tablename__ = "portal_registrations"
    email = Column(String(254), primary_key=True)
    user_id = Column(String(64), nullable=False, unique=True)
    name = Column(String(80), nullable=False)
    role = Column(String(16), nullable=False)
    salt = Column(LargeBinary, nullable=False)
    password_hash = Column(LargeBinary, nullable=False)
    active = Column(Boolean, nullable=False, default=False)


def prepare(email, name, password, role):
    salt = os.urandom(16)
    return accounts.Account(
        email, name, role.value.title(), f"{role.value}_{uuid4().hex}", role, role.value,
        salt=salt, password_hash=accounts._hash(password, salt),
    )


def save(account):
    with SessionLocal() as db:
        db.add(Registration(email=account.email, user_id=account.user_id, name=account.name,
                            role=account.role.value, salt=account.salt, password_hash=account.password_hash,
                            active=account.role == Role.BORROWER))
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            return False
    return True


def lookup(email):
    with SessionLocal() as db:
        row = db.get(Registration, email)
        if not row:
            return None
        role = Role(row.role)
        account = accounts.Account(email, row.name, role.value.title(), row.user_id, role, role.value,
                                   salt=row.salt, password_hash=row.password_hash, active=row.active)
        if row.active and role == Role.LENDER:
            account.institution_id = "bank_issuing"
            account.persona_key = "maker"
            account.title = "Credit officer (maker)"
            account.permissions = [InstitutionRole.ISSUING_OFFICER.value, InstitutionRole.MAKER.value]
        elif row.active and role == Role.ADMIN:
            account.permissions = [InstitutionRole.ML_VALIDATOR.value]
        return account


def approve(email, role):
    """The operator must independently verify the requested role before approval."""
    with SessionLocal() as db:
        row = db.get(Registration, email.strip().lower())
        if not row or row.active or row.role != role or role not in ("admin", "lender", "auditor"):
            raise ValueError("No pending registration matches that email and role.")
        row.active = True
        db.commit()
