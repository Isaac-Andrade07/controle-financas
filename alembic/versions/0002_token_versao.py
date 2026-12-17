"""Versão do token por usuário (permite encerrar todas as sessões).

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-16 23:30:00
"""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("usuarios", sa.Column("token_versao", sa.Integer(), server_default="0", nullable=False))


def downgrade() -> None:
    op.drop_column("usuarios", "token_versao")
