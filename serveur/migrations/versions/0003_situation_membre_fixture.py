"""Fixture de test : situation du membre de projet. Aucun projet réel.

Revision ID: 0003_situation_membre_fixture
Revises: 0002_role_projet
Create Date: 2026-12-22

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0003_situation_membre_fixture"
down_revision: Union[str, None] = "0002_role_projet"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# Migration additive uniquement. Aucune API produit n'écrit cette table.
non_destructive = True


def upgrade() -> None:
    op.create_table(
        "situation_membre_fixture",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("personne_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("cas", sa.String(length=32), nullable=False),
        sa.Column("action_suivante", sa.String(length=300), nullable=True),
        sa.Column("autre_nom", sa.String(length=200), nullable=True),
        sa.Column("autre_role_libelle", sa.String(length=120), nullable=True),
        sa.Column("posee_le", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["personne_id"], ["personne.id"]),
        sa.UniqueConstraint("personne_id"),
    )


def downgrade() -> None:
    # Une descente destructive n'est pas offerte au démarrage.
    raise RuntimeError("Migration impossible. Les données existantes n'ont pas été modifiées.")
