"""SQLAlchemy-модели. Перевод sql/schema_v2.sql один в один (+ индексы на FK)."""

from datetime import date, datetime, time
from decimal import Decimal

from sqlalchemy import (
    BigInteger, Boolean, CheckConstraint, Date, DateTime, ForeignKey,
    ForeignKeyConstraint, Identity, Integer, Numeric, SmallInteger, Text,
    Time, UniqueConstraint, false, func,
)
from sqlalchemy.dialects.postgresql import DOMAIN
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


# ===== Общие типы (DOMAIN) =====
# create_type=False: домены создаём в миграции вручную, SQLAlchemy их только использует
APPLICANT_GROUP = DOMAIN(
    "applicant_group_t", Text,
    check="VALUE IN ('all', 'eu_and_equivalent', 'non_eu_abroad', 'unknown')",
    create_type=False,
)
PAYER_CATEGORY = DOMAIN(
    "payer_category_t", Text,
    check="VALUE IN ('all', 'italy_tax_resident', 'foreign_tax_resident', 'unknown')",
    create_type=False,
)
VERIFICATION_STATUS = DOMAIN(
    "verification_status_t", Text,
    check="VALUE IN ('draft', 'verified', 'needs_review', 'rejected')",
    create_type=False,
)


ORIGIN_CHECK = "origin IN ('manual', 'parser')"


# ===== Блок доказательств: один раз вместо четырёх копий =====
class EvidenceMixin:
    source_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("sources.id"), index=True)
    quote: Mapped[str] = mapped_column(Text)
    locator: Mapped[str | None] = mapped_column(Text)
    raw_text: Mapped[str] = mapped_column(Text)
    verification_status: Mapped[str] = mapped_column(VERIFICATION_STATUS, server_default="draft")
    # 'manual' — внесено человеком (сиды), 'parser' — загрузчиком; загрузчик удаляет только свои
    origin: Mapped[str] = mapped_column(Text, server_default="manual")
    checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


# ===== Каталог =====
class University(Base):
    __tablename__ = "universities"
    __table_args__ = (
        CheckConstraint("type IN ('public', 'private')", name="type"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    name: Mapped[str] = mapped_column(Text, unique=True)
    city: Mapped[str] = mapped_column(Text)
    type: Mapped[str] = mapped_column(Text)
    website: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Program(Base):
    __tablename__ = "programs"
    __table_args__ = (
        CheckConstraint("level IN ('bachelor', 'master', 'single_cycle')", name="level"),
        CheckConstraint("language IN ('en', 'it', 'mixed')", name="language"),
        CheckConstraint("status IN ('active', 'closed')", name="status"),
        UniqueConstraint("university_id", "name", "level", "city"),
        UniqueConstraint("university_id", "official_code"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    university_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("universities.id"), index=True)
    name: Mapped[str] = mapped_column(Text)
    level: Mapped[str] = mapped_column(Text)
    language: Mapped[str] = mapped_column(Text, server_default="en")
    city: Mapped[str] = mapped_column(Text)
    official_code: Mapped[str | None] = mapped_column(Text)
    degree_class: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text, server_default="active")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class AdmissionCycle(Base):
    __tablename__ = "admission_cycles"
    __table_args__ = (
        CheckConstraint("start_year BETWEEN 2020 AND 2100", name="start_year"),
        CheckConstraint("intake IN ('fall', 'spring')", name="intake"),
        CheckConstraint("access_type IN ('open', 'restricted', 'unknown')", name="access_type"),
        CheckConstraint(
            "cycle_status IN ('not_published', 'open', 'closed', 'unknown')", name="cycle_status"
        ),
        CheckConstraint(
            "english_status IN ('required', 'not_required', 'unknown')", name="english_status"
        ),
        CheckConstraint(
            "admission_test_status IN ('required', 'not_required', 'unknown')",
            name="admission_test_status",
        ),
        UniqueConstraint("program_id", "start_year", "intake"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    program_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("programs.id"), index=True)
    start_year: Mapped[int] = mapped_column(SmallInteger)
    intake: Mapped[str] = mapped_column(Text, server_default="fall")
    access_type: Mapped[str] = mapped_column(Text, server_default="unknown")
    cycle_status: Mapped[str] = mapped_column(Text, server_default="unknown")
    english_status: Mapped[str] = mapped_column(Text, server_default="unknown")
    admission_test_status: Mapped[str] = mapped_column(Text, server_default="unknown")
    note: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


# ===== Источники =====
class Source(Base):
    __tablename__ = "sources"
    __table_args__ = (
        CheckConstraint(
            "source_type IN ('bando', 'program_page', 'fees_page', 'call_listing', 'other')",
            name="source_type",
        ),
        CheckConstraint("doc_language IN ('it', 'en')", name="doc_language"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    university_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("universities.id"), index=True)
    url: Mapped[str] = mapped_column(Text, unique=True)
    source_type: Mapped[str] = mapped_column(Text)
    title: Mapped[str | None] = mapped_column(Text)
    doc_language: Mapped[str | None] = mapped_column(Text)
    last_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


# ===== Справочники =====
class RequirementType(Base):
    __tablename__ = "requirement_types"

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    code: Mapped[str] = mapped_column(Text, unique=True)
    name: Mapped[str] = mapped_column(Text)


class Test(Base):
    __tablename__ = "tests"
    __table_args__ = (
        CheckConstraint("category IN ('english', 'admission')", name="category"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    code: Mapped[str] = mapped_column(Text, unique=True)
    name: Mapped[str] = mapped_column(Text)
    category: Mapped[str] = mapped_column(Text)


# ===== Требования =====
class Requirement(EvidenceMixin, Base):
    __tablename__ = "requirements"
    __table_args__ = (
        CheckConstraint("option_group > 0", name="option_group"),
        CheckConstraint("min_score >= 0", name="min_score"),
        CheckConstraint("score_max > 0", name="score_max"),
        CheckConstraint("min_cefr IN ('A1', 'A2', 'B1', 'B2', 'C1', 'C2')", name="min_cefr"),
        CheckConstraint("min_score <= score_max", name="score_range"),
        CheckConstraint("taken_until >= taken_from", name="taken_range"),
        # нужен для составного FK из deadlines: дедлайн не сошлётся на требование чужого года
        UniqueConstraint("id", "cycle_id"),
        CheckConstraint(ORIGIN_CHECK, name="origin"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    cycle_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("admission_cycles.id"), index=True)
    type_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("requirement_types.id"), index=True)
    test_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("tests.id"), index=True)
    raw_test_name: Mapped[str | None] = mapped_column(Text)
    applicant_group: Mapped[str] = mapped_column(APPLICANT_GROUP, server_default="unknown")
    option_group: Mapped[int | None] = mapped_column(SmallInteger)
    is_conditional: Mapped[bool] = mapped_column(Boolean, server_default=false())
    min_score: Mapped[Decimal | None] = mapped_column(Numeric(7, 2))
    score_max: Mapped[Decimal | None] = mapped_column(Numeric(7, 2))
    min_cefr: Mapped[str | None] = mapped_column(Text)
    taken_from: Mapped[date | None] = mapped_column(Date)
    taken_until: Mapped[date | None] = mapped_column(Date)
    note: Mapped[str | None] = mapped_column(Text)


# ===== Дедлайны =====
class Deadline(EvidenceMixin, Base):
    __tablename__ = "deadlines"
    __table_args__ = (
        CheckConstraint(
            "deadline_type IN ('pre_selection', 'application', 'pre_enrollment', "
            "'admission_test', 'requirement_submission', 'ranking_publication', "
            "'enrollment', 'deposit', 'scholarship', 'other')",
            name="deadline_type",
        ),
        CheckConstraint("round > 0", name="round"),
        CheckConstraint("closes_date >= opens_date", name="date_range"),
        CheckConstraint("closes_time IS NULL OR closes_date IS NOT NULL", name="time_needs_date"),
        ForeignKeyConstraint(
            ["requirement_id", "cycle_id"], ["requirements.id", "requirements.cycle_id"]
        ),
        CheckConstraint(ORIGIN_CHECK, name="origin"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    cycle_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("admission_cycles.id"), index=True)
    requirement_id: Mapped[int | None] = mapped_column(BigInteger)
    deadline_type: Mapped[str] = mapped_column(Text)
    round: Mapped[int | None] = mapped_column(SmallInteger)
    applicant_group: Mapped[str] = mapped_column(APPLICANT_GROUP, server_default="unknown")
    opens_date: Mapped[date | None] = mapped_column(Date)
    closes_date: Mapped[date | None] = mapped_column(Date)
    closes_time: Mapped[time | None] = mapped_column(Time)
    timezone: Mapped[str] = mapped_column(Text, server_default="Europe/Rome")


# ===== Стоимость =====
class Fee(EvidenceMixin, Base):
    __tablename__ = "fees"
    __table_args__ = (
        CheckConstraint(
            "fee_type IN ('tuition', 'application_fee', 'preselection_fee', 'other')",
            name="fee_type",
        ),
        CheckConstraint("amount_min >= 0", name="amount_min"),
        CheckConstraint("period IN ('per_year', 'one_time', 'per_round', 'total')", name="period"),
        CheckConstraint("amount_max >= amount_min", name="amount_range"),
        CheckConstraint(ORIGIN_CHECK, name="origin"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    cycle_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("admission_cycles.id"), index=True)
    fee_type: Mapped[str] = mapped_column(Text, server_default="tuition")
    applicant_group: Mapped[str] = mapped_column(APPLICANT_GROUP, server_default="all")
    payer_category: Mapped[str] = mapped_column(PAYER_CATEGORY, server_default="all")
    amount_min: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    amount_max: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    currency: Mapped[str] = mapped_column(Text, server_default="EUR")
    period: Mapped[str] = mapped_column(Text)
    note: Mapped[str | None] = mapped_column(Text)


# ===== Места =====
class Quota(EvidenceMixin, Base):
    __tablename__ = "quotas"
    __table_args__ = (
        CheckConstraint("round > 0", name="round"),
        CheckConstraint("seats >= 0", name="seats"),
        # NULLS NOT DISTINCT: две строки с round = NULL теперь тоже считаются дублем
        UniqueConstraint(
            "cycle_id", "applicant_group", "round", postgresql_nulls_not_distinct=True
        ),
        CheckConstraint(ORIGIN_CHECK, name="origin"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    cycle_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("admission_cycles.id"), index=True)
    applicant_group: Mapped[str] = mapped_column(APPLICANT_GROUP)
    round: Mapped[int | None] = mapped_column(SmallInteger)
    seats: Mapped[int] = mapped_column(Integer)
    note: Mapped[str | None] = mapped_column(Text)