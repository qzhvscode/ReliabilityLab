"""Store user formulas that passed the admission tests."""

import sqlalchemy as sa

from alembic import op

revision = "0004_custom_models"
down_revision = "0003_prequential"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "custom_models",
        sa.Column("key", sa.String(16), primary_key=True),
        sa.Column("expression", sa.String(200), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        mysql_charset="utf8mb4",
    )


def downgrade():
    op.drop_table("custom_models")
