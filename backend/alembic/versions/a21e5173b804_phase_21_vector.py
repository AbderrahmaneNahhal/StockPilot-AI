"""Active pgvector sur la base qualifiée (configuration Alembic opt-in)."""

from alembic import op


revision = "a21e5173b804"
down_revision = "c3dd31a7f104"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA public")


def downgrade():
    # L'extension peut préexister ou être utilisée par des données ultérieures.
    # Le rollback de l'image se fait par bascule vers le cluster historique.
    pass
