"""Store the fitted mean curve with each model run."""

import sqlalchemy as sa

from alembic import op

revision = "0002_run_curve"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("model_runs", sa.Column("curve_json", sa.JSON(), nullable=True))


def downgrade():
    op.drop_column("model_runs", "curve_json")
