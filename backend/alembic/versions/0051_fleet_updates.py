"""ADR-0023, vague 4b : état du parc, dérive continue, conteneurs d'infrastructure et mises à jour.

Revision ID: 0051
Revises: 0050
"""

from pathlib import Path

from alembic import op

revision = "0051"
down_revision = "0050"
branch_labels = None
depends_on = None


def upgrade() -> None:
    sql = (Path(__file__).resolve().parents[1] / "sql" / "0051_fleet_updates.sql").read_text(encoding="utf-8")
    op.execute(sql)


def downgrade() -> None:
    raise RuntimeError("pas de retour arrière du schéma : restaurer une sauvegarde")
