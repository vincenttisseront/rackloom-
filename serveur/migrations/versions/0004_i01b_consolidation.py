"""I01b : jeton anonyme à usage unique, journal bloqué contre TRUNCATE.

Revision ID: 0004_i01b_consolidation
Revises: 0003_situation_membre_fixture
Create Date: 2026-12-22

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0004_i01b_consolidation"
down_revision: Union[str, None] = "0003_situation_membre_fixture"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# Migration additive uniquement. Aucune entrée n'est effacée.
non_destructive = True


def upgrade() -> None:
    op.add_column(
        "jeton_csrf_anonyme",
        sa.Column("consomme_le", sa.DateTime(timezone=True), nullable=True),
    )
    op.execute(
        """
        CREATE TRIGGER journal_entree_truncate_seul
        BEFORE TRUNCATE ON journal_entree
        FOR EACH STATEMENT EXECUTE FUNCTION journal_ajout_seul();
        """
    )


def downgrade() -> None:
    # Une descente destructive n'est pas offerte au démarrage.
    raise RuntimeError("Migration impossible. Les données existantes n'ont pas été modifiées.")
