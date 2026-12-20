"""Relational model for EVIDENCECHAIN. All references are enforced by the database."""
import os
from sqlalchemy import (
    MetaData, Table, Column, Integer, BigInteger, String, Text, DateTime,
    ForeignKey, UniqueConstraint, CheckConstraint, Index, create_engine, event,
)

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql+psycopg://evidencechain:evidencechain@localhost:5433/evidencechain")
engine = create_engine(DATABASE_URL, pool_pre_ping=True)
if engine.dialect.name == "sqlite":
    @event.listens_for(engine, "connect")
    def enable_foreign_keys(connection, _):
        connection.execute("PRAGMA foreign_keys=ON")

m = MetaData()


def pk(name):
    return Column(name, Integer, primary_key=True)


def fk(name, target, nullable=False, primary_key=False):
    return Column(name, Integer, ForeignKey(target), nullable=nullable, primary_key=primary_key)


def timestamp(name, nullable=False):
    return Column(name, DateTime(timezone=True), nullable=nullable)


users = Table("users", m, pk("user_id"),
    Column("full_name", String(120), nullable=False),
    Column("email", String(150), unique=True, nullable=False),
    Column("password_hash", Text, nullable=False),
    Column("department", String(100), nullable=False),
    Column("active", Integer, nullable=False, default=1),
    timestamp("created_at"))
roles = Table("roles", m, pk("role_id"), Column("name", String(60), unique=True, nullable=False),
    Column("description", Text, nullable=False))
permissions = Table("permissions", m, pk("permission_id"),
    Column("code", String(80), unique=True, nullable=False), Column("description", Text, nullable=False))
user_roles = Table("user_roles", m, fk("user_id", "users.user_id", primary_key=True),
    fk("role_id", "roles.role_id", primary_key=True))
role_permissions = Table("role_permissions", m, fk("role_id", "roles.role_id", primary_key=True),
    fk("permission_id", "permissions.permission_id", primary_key=True))

cases = Table("cases", m, pk("case_id"),
    Column("case_number", String(30), unique=True, nullable=False),
    Column("title", String(180), nullable=False),
    Column("case_type", String(60), nullable=False),
    Column("priority", String(20), nullable=False),
    Column("status", String(25), nullable=False),
    Column("description", Text, nullable=False),
    timestamp("opened_at"), fk("created_by", "users.user_id"),
    CheckConstraint("priority IN ('Critical','High','Medium','Low')", name="case_priority"),
    CheckConstraint("status IN ('Open','Investigating','Closed')", name="case_status"))
assignments = Table("case_assignments", m, pk("assignment_id"),
    fk("case_id", "cases.case_id"), fk("primary_investigator_id", "users.user_id"),
    fk("assigned_by", "users.user_id"), Column("status", String(20), nullable=False),
    timestamp("assignment_date"),
    CheckConstraint("status IN ('Active','Completed','Reassigned')", name="assignment_status"))
participants = Table("assignment_participants", m,
    fk("assignment_id", "case_assignments.assignment_id", primary_key=True),
    fk("investigator_id", "users.user_id", primary_key=True),
    Column("participant_role", String(50), nullable=False), timestamp("removed_at", True))
requests = Table("assignment_reassignment_requests", m, pk("request_id"),
    fk("assignment_id", "case_assignments.assignment_id"), fk("requested_by", "users.user_id"),
    fk("reviewed_by", "users.user_id", True),
    fk("proposed_investigator_id", "users.user_id"),
    Column("status", String(20), nullable=False), Column("reason", Text, nullable=False),
    Column("review_comments", Text), timestamp("created_at"), timestamp("reviewed_at", True),
    CheckConstraint("status IN ('Pending','Approved','Rejected')", name="request_status"),
    CheckConstraint("(status = 'Pending' AND reviewed_by IS NULL AND reviewed_at IS NULL) OR "
                    "(status <> 'Pending' AND reviewed_by IS NOT NULL AND reviewed_at IS NOT NULL)", name="request_review"))
history = Table("assignment_history", m, pk("history_id"),
    fk("assignment_id", "case_assignments.assignment_id"), fk("performed_by", "users.user_id"),
    Column("action", String(80), nullable=False), Column("reason", Text, nullable=False),
    timestamp("performed_at"))

# Application extensions support the evidence and chain-of-custody modules.
evidence = Table("evidence", m, pk("evidence_id"),
    Column("evidence_number", String(30), unique=True, nullable=False),
    fk("case_id", "cases.case_id"), Column("label", String(150), nullable=False),
    Column("category", String(50), nullable=False), Column("description", Text, nullable=False),
    Column("source", String(150), nullable=False), Column("serial_number", String(100)),
    Column("sha256", String(64), nullable=False), Column("size_bytes", BigInteger, nullable=False),
    fk("acquired_by", "users.user_id"), timestamp("acquired_at"),
    CheckConstraint("length(sha256) = 64 AND size_bytes >= 0", name="evidence_metadata"))
custody = Table("custody_events", m, pk("event_id"), fk("evidence_id", "evidence.evidence_id"),
    Column("event_type", String(30), nullable=False), fk("from_user_id", "users.user_id", True),
    fk("to_user_id", "users.user_id"), fk("recorded_by", "users.user_id"),
    Column("location", String(150), nullable=False), Column("reason", Text, nullable=False),
    timestamp("event_at"),
    CheckConstraint("event_type IN ('Acquisition','Transfer','Analysis','Storage','Return','Release')", name="custody_type"),
    CheckConstraint("(event_type='Acquisition' AND from_user_id IS NULL) OR "
                    "(event_type<>'Acquisition' AND from_user_id IS NOT NULL AND from_user_id<>to_user_id)", name="custody_parties"))
integrity = Table("integrity_checks", m, pk("check_id"), fk("evidence_id", "evidence.evidence_id"),
    fk("checked_by", "users.user_id"), Column("observed_hash", String(64), nullable=False),
    Column("result", String(12), nullable=False), Column("notes", Text, nullable=False), timestamp("checked_at"),
    CheckConstraint("length(observed_hash) = 64 AND result IN ('Verified','Mismatch')", name="integrity_result"))
audit = Table("audit_logs", m, pk("audit_id"), fk("performed_by", "users.user_id"),
    Column("action", String(80), nullable=False), Column("entity", String(50), nullable=False),
    Column("entity_id", Integer, nullable=False), Column("detail", Text, nullable=False), timestamp("performed_at"))

Index("ix_case_assignments_case", assignments.c.case_id)
Index("ix_requests_assignment", requests.c.assignment_id)
Index("ix_history_assignment", history.c.assignment_id)
Index("ix_evidence_case", evidence.c.case_id)
Index("ix_custody_chain", custody.c.evidence_id, custody.c.event_id)
Index("ix_integrity_evidence", integrity.c.evidence_id, integrity.c.check_id)
Index("uq_case_active_assignment", assignments.c.case_id, unique=True,
      postgresql_where=assignments.c.status == "Active", sqlite_where=assignments.c.status == "Active")
Index("uq_assignment_pending_request", requests.c.assignment_id, unique=True,
      postgresql_where=requests.c.status == "Pending", sqlite_where=requests.c.status == "Pending")


def initialize():
    m.create_all(engine)
    if engine.dialect.name == "postgresql":
        from pathlib import Path
        statements = (Path(__file__).parent / "postgres_constraints.sql").read_text(encoding="utf-8")
        with engine.begin() as conn:
            with conn.connection.driver_connection.cursor() as cursor:
                cursor.execute(statements)
