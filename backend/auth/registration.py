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
    business_name = Column(String(120), nullable=True)
    city = Column(String(60), nullable=True)


def _title(role, business, city):
    if business:
        return f"{business} · {city}" if city else business
    return role.value.title()


def prepare(email, name, password, role, business=None, city=None):
    salt = os.urandom(16)
    acc = accounts.Account(
        email, name, _title(role, business, city), f"{role.value}_{uuid4().hex}", role, role.value,
        salt=salt, password_hash=accounts._hash(password, salt),
    )
    acc.business_name, acc.city = business, city
    return acc


def save(account):
    with SessionLocal() as db:
        db.add(Registration(email=account.email, user_id=account.user_id, name=account.name,
                            role=account.role.value, salt=account.salt, password_hash=account.password_hash,
                            active=account.role == Role.BORROWER,
                            business_name=getattr(account, "business_name", None),
                            city=getattr(account, "city", None)))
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
        account = accounts.Account(email, row.name, _title(role, row.business_name, row.city), row.user_id, role, role.value,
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


def _to_account(row):
    role = Role(row.role)
    return accounts.Account(row.email, row.name, _title(role, row.business_name, row.city), row.user_id, role,
                            role.value, salt=row.salt, password_hash=row.password_hash, active=row.active)


def active_borrowers():
    """Registered, active borrowers (for lender/admin views such as borrowing limits)."""
    with SessionLocal() as db:
        return [_to_account(r) for r in db.query(Registration)
                .filter(Registration.role == Role.BORROWER.value, Registration.active.is_(True)).all()]


def by_user_id(user_id):
    with SessionLocal() as db:
        row = db.query(Registration).filter(Registration.user_id == user_id).first()
        return _to_account(row) if row else None
