"""Persist prequential diagnostics with each rolling prediction."""

import sqlalchemy as sa
from sqlalchemy.dialects import mysql

from alembic import op

revision = "0003_prequential"
down_revision = "0002_run_curve"
branch_labels = None
depends_on = None

Real = sa.Float().with_variant(mysql.DOUBLE(), "mysql")


def upgrade():
    op.add_column("predictions", sa.Column("u", Real, nullable=True))
    op.add_column("predictions", sa.Column("logpdf", Real, nullable=True))
    op.add_column(
        "experiments",
        sa.Column(
            "prequential_available",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
    )


def downgrade():
    op.drop_column("experiments", "prequential_available")
    op.drop_column("predictions", "logpdf")
    op.drop_column("predictions", "u")
