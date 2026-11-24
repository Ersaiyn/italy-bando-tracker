"""fact origin: manual vs parser

Загрузчик удаляет при повторном прогоне только свои строки (origin = 'parser'),
ручные данные (сид ACSAI и т.п.) получают 'manual' по умолчанию и не трогаются.

Revision ID: c3a1f0d2e5b7
Revises: bcb09a041c75
Create Date: 2026-11-23

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = 'c3a1f0d2e5b7'
down_revision: Union[str, Sequence[str], None] = 'bcb09a041c75'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TABLES = ("requirements", "deadlines", "fees", "quotas")


def upgrade() -> None:
    for table in TABLES:
        op.add_column(table, sa.Column("origin", sa.Text(), server_default="manual", nullable=False))
        op.create_check_constraint("origin", table, "origin IN ('manual', 'parser')")


def downgrade() -> None:
    for table in TABLES:
        op.drop_constraint(op.f(f"ck_{table}_origin"), table, type_="check")
        op.drop_column(table, "origin")
