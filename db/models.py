"""
SQLAlchemy async models for the LOOP Developer Agent platform.

Tables:
  - developers       — Developer accounts (platform users)
  - applications     — LOOP API applications registered by developers
  - audit_logs       — Immutable audit log of every policy decision + API call
  - payments         — Payment records (one per initiated STK push / prompt)
  - agent_sessions   — Developer agent conversation sessions
  - test_runs        — Results of sandbox integration test runs

All UUIDs are generated server-side. All timestamps are UTC.
"""
import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    JSON,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.ext.asyncio import AsyncAttrs, create_async_engine, AsyncSession
from sqlalchemy.orm import DeclarativeBase, relationship, sessionmaker

from loop.config import get_settings


def _now() -> datetime:
    return datetime.now(timezone.utc)


class Base(AsyncAttrs, DeclarativeBase):
    pass


# ------------------------------------------------------------------ #
# Developer                                                            #
# ------------------------------------------------------------------ #

class Developer(Base):
    __tablename__ = "developers"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    email = Column(String(255), unique=True, nullable=False, index=True)
    name = Column(String(255), nullable=False)
    created_at = Column(DateTime(timezone=True), default=_now, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)

    applications = relationship("Application", back_populates="developer")
    audit_logs = relationship("AuditLog", back_populates="developer")
    agent_sessions = relationship("AgentSession", back_populates="developer")


# ------------------------------------------------------------------ #
# Application                                                          #
# ------------------------------------------------------------------ #

class Application(Base):
    """A LOOP API application (one set of consumer credentials per app)."""

    __tablename__ = "applications"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    developer_id = Column(UUID(as_uuid=True), ForeignKey("developers.id"), nullable=False)
    name = Column(String(255), nullable=False)
    environment = Column(String(20), nullable=False, default="sandbox")  # sandbox | production
    merchant_till = Column(String(50), nullable=True)
    # Consumer key/secret are NOT stored — they come from environment only
    created_at = Column(DateTime(timezone=True), default=_now, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)

    __table_args__ = (
        UniqueConstraint("developer_id", "name", name="uq_app_developer_name"),
    )

    developer = relationship("Developer", back_populates="applications")
    payments = relationship("Payment", back_populates="application")


# ------------------------------------------------------------------ #
# AuditLog                                                             #
# ------------------------------------------------------------------ #

class AuditLog(Base):
    """
    Immutable record of every policy decision and API call.

    Rows are INSERT-only — never updated or deleted.
    """

    __tablename__ = "audit_logs"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    developer_id = Column(UUID(as_uuid=True), ForeignKey("developers.id"), nullable=True)
    tool_name = Column(String(100), nullable=False)
    policy_decision = Column(String(20), nullable=False)  # ALLOW | DENY | REQUIRES_APPROVAL
    policy_reason = Column(Text, nullable=True)
    merchant_reference = Column(String(200), nullable=True)
    amount = Column(Numeric(12, 2), nullable=True)
    loop_status_code = Column(String(10), nullable=True)
    loop_message = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=_now, nullable=False)
    # Store request/response metadata (never secret values)
    metadata = Column(JSON, nullable=True)

    developer = relationship("Developer", back_populates="audit_logs")


# ------------------------------------------------------------------ #
# Payment                                                              #
# ------------------------------------------------------------------ #

class Payment(Base):
    """Tracks the lifecycle of a LOOP payment (STK push, prompt, etc.)."""

    __tablename__ = "payments"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    application_id = Column(UUID(as_uuid=True), ForeignKey("applications.id"), nullable=True)
    merchant_reference = Column(String(200), unique=True, nullable=False, index=True)
    tool_used = Column(String(100), nullable=False)  # e.g. initiate_mpesa_stk_push
    amount = Column(Numeric(12, 2), nullable=False)
    customer_phone = Column(String(30), nullable=True)
    merchant_till = Column(String(50), nullable=False)
    status = Column(String(30), nullable=False, default="initiated")
    loop_transaction_id = Column(String(200), nullable=True)
    loop_status_code = Column(String(10), nullable=True)
    loop_message = Column(Text, nullable=True)
    raw_response = Column(JSON, nullable=True)
    created_at = Column(DateTime(timezone=True), default=_now, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=_now, onupdate=_now, nullable=False)

    application = relationship("Application", back_populates="payments")


# ------------------------------------------------------------------ #
# AgentSession                                                         #
# ------------------------------------------------------------------ #

class AgentSession(Base):
    """A developer agent conversation session."""

    __tablename__ = "agent_sessions"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    developer_id = Column(UUID(as_uuid=True), ForeignKey("developers.id"), nullable=True)
    project_path = Column(Text, nullable=True)
    detected_framework = Column(String(50), nullable=True)
    detected_language = Column(String(50), nullable=True)
    messages = Column(JSON, nullable=True)  # List of {role, content} dicts
    integration_plan = Column(Text, nullable=True)
    generated_code = Column(Text, nullable=True)
    status = Column(String(30), nullable=False, default="active")  # active | completed | failed
    created_at = Column(DateTime(timezone=True), default=_now, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=_now, onupdate=_now, nullable=False)

    developer = relationship("Developer", back_populates="agent_sessions")


# ------------------------------------------------------------------ #
# TestRun                                                              #
# ------------------------------------------------------------------ #

class TestRun(Base):
    """Result of a sandbox integration test run (`loop test`)."""

    __tablename__ = "test_runs"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    environment = Column(String(20), nullable=False, default="sandbox")
    total = Column(Integer, nullable=False, default=0)
    passed = Column(Integer, nullable=False, default=0)
    failed = Column(Integer, nullable=False, default=0)
    skipped = Column(Integer, nullable=False, default=0)
    results = Column(JSON, nullable=True)  # List of {test_name, status, message} dicts
    created_at = Column(DateTime(timezone=True), default=_now, nullable=False)


# ------------------------------------------------------------------ #
# Engine / session factory                                             #
# ------------------------------------------------------------------ #

def create_engine_and_session():
    """Create the async engine and session factory from settings."""
    settings = get_settings()
    engine = create_async_engine(
        settings.database_url,
        echo=False,
        pool_pre_ping=True,
    )
    async_session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    return engine, async_session


async def create_tables():
    """Create all tables (for development / testing). Use Alembic for production."""
    engine, _ = create_engine_and_session()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    await engine.dispose()
