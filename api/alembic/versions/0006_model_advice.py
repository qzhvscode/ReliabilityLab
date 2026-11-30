"""Store model provenance and visibility."""

import sqlalchemy as sa

from alembic import op

revision = "0006_model_advice"
down_revision = "0004_custom_models"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Backfill existing formulas as active, user-authored library models."""
    op.add_column(
        "custom_models", sa.Column("display_name", sa.String(120), nullable=True)
    )
    op.add_column(
        "custom_models",
        sa.Column("scope", sa.String(16), server_default="library", nullable=False),
    )
    op.add_column(
        "custom_models",
        sa.Column("source", sa.String(16), server_default="user", nullable=False),
    )
    op.add_column("custom_models", sa.Column("source_detail", sa.JSON(), nullable=True))
    op.add_column(
        "custom_models", sa.Column("retired_at", sa.DateTime(), nullable=True)
    )
    models = sa.table("custom_models", sa.column("key"), sa.column("display_name"))
    op.execute(
        models.update()
        .where(models.c.display_name.is_(None))
        .values(display_name=models.c.key)
    )
    with op.batch_alter_table("custom_models") as batch:
        batch.alter_column("display_name", existing_type=sa.String(120), nullable=False)
        batch.create_check_constraint(
            "ck_custom_models_scope", "scope IN ('library', 'experiment')"
        )
        batch.create_check_constraint(
            "ck_custom_models_source", "source IN ('user', 'catalog', 'ai')"
        )


def downgrade() -> None:
    """Restore the prior schema when all models can stay visible."""
    models = sa.table("custom_models", sa.column("scope"), sa.column("retired_at"))
    incompatible = (
        sa.select(sa.literal(1))
        .where(sa.or_(models.c.scope == "experiment", models.c.retired_at.is_not(None)))
        .limit(1)
    )
    if op.get_bind().execute(incompatible).scalar() is not None:
        raise RuntimeError("Downgrade would expose hidden models to the old registry.")
    with op.batch_alter_table("custom_models") as batch:
        batch.drop_constraint("ck_custom_models_scope", type_="check")
        batch.drop_constraint("ck_custom_models_source", type_="check")
        for column in (
            "retired_at",
            "source_detail",
            "source",
            "scope",
            "display_name",
        ):
            batch.drop_column(column)
