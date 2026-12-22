"""Socle I01 : personnes, sessions, rôles, journal, réglages.

Revision ID: 0001_socle
Revises:
Create Date: 2026-12-22

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0001_socle"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# Migration additive uniquement.
non_destructive = True


def upgrade() -> None:
    op.create_table(
        "personne",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("identifiant", sa.String(length=320), nullable=False),
        sa.Column("nom_affiche", sa.String(length=200), nullable=False),
        sa.Column("secret_hash", sa.Text(), nullable=False),
        sa.Column("etat", sa.String(length=32), nullable=False),
        sa.Column("cree_le", sa.DateTime(timezone=True), nullable=False),
        sa.Column("retire_le", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("identifiant"),
    )
    op.create_table(
        "role_global",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("personne_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("role", sa.String(length=64), nullable=False),
        sa.Column("attribue_le", sa.DateTime(timezone=True), nullable=False),
        sa.Column("retire_le", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["personne_id"], ["personne.id"]),
    )
    op.create_table(
        "session_auth",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("jeton_hash", sa.String(length=128), nullable=False),
        sa.Column("csrf_hash", sa.String(length=128), nullable=False),
        sa.Column("personne_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("cree_le", sa.DateTime(timezone=True), nullable=False),
        sa.Column("derniere_activite", sa.DateTime(timezone=True), nullable=False),
        sa.Column("close_le", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["personne_id"], ["personne.id"]),
        sa.UniqueConstraint("jeton_hash"),
    )
    op.create_table(
        "jeton_csrf_anonyme",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("jeton_hash", sa.String(length=128), nullable=False),
        sa.Column("cree_le", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("jeton_hash"),
    )
    op.create_table(
        "journal_entree",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("horodatage", sa.DateTime(timezone=True), nullable=False),
        sa.Column("personne_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("personne_nom", sa.String(length=200), nullable=False),
        sa.Column("action_libelle", sa.String(length=200), nullable=False),
        sa.Column("objet_libelle", sa.String(length=300), nullable=False),
        sa.Column("perimetre_libelle", sa.String(length=120), nullable=False),
        sa.Column("niveau_preuve", sa.String(length=64), nullable=False),
        sa.Column("detail", sa.Text(), nullable=False),
        sa.Column("projet_nom", sa.String(length=200), nullable=True),
    )
    op.create_table(
        "reglage_appliance",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("demonstration_active", sa.Boolean(), nullable=False),
    )
    op.execute(
        """
        CREATE OR REPLACE FUNCTION journal_ajout_seul() RETURNS trigger AS $$
        BEGIN
            RAISE EXCEPTION 'journal ajout seul';
        END;
        $$ LANGUAGE plpgsql;
        """
    )
    op.execute(
        """
        CREATE TRIGGER journal_entree_ajout_seul
        BEFORE UPDATE OR DELETE ON journal_entree
        FOR EACH ROW EXECUTE FUNCTION journal_ajout_seul();
        """
    )
    op.execute(
        "INSERT INTO reglage_appliance (id, demonstration_active) VALUES (1, false)"
    )


def downgrade() -> None:
    # Une descente destructive n'est pas offerte au démarrage.
    raise RuntimeError("Migration impossible. Les données existantes n'ont pas été modifiées.")
