"""Rôles de projet : distinction globale / projet dès I01.

Revision ID: 0002_role_projet
Revises: 0001_socle
Create Date: 2026-12-22

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0002_role_projet"
down_revision: Union[str, None] = "0001_socle"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# Migration additive uniquement. I01 n'attribue aucun rôle de projet.
non_destructive = True


def upgrade() -> None:
    op.create_table(
        "role_projet",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("personne_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("projet_nom", sa.String(length=200), nullable=False),
        sa.Column("role", sa.String(length=64), nullable=False),
        sa.Column("attribue_le", sa.DateTime(timezone=True), nullable=False),
        sa.Column("retire_le", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["personne_id"], ["personne.id"]),
    )


def downgrade() -> None:
    # Une descente destructive n'est pas offerte au démarrage.
    raise RuntimeError("Migration impossible. Les données existantes n'ont pas été modifiées.")
