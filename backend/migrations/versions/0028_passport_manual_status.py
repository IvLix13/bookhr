"""Add two optional manual passport states."""

from alembic import op
import sqlalchemy as sa

revision = "0028_passport_manual_status"
down_revision = "0027_personal_document_errors"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("passports") as batch:
        batch.add_column(sa.Column("manual_status", sa.String(32), nullable=True))
        batch.create_check_constraint("ck_passports_manual_status", "manual_status IS NULL OR manual_status IN ('extra_1', 'extra_2')")


def downgrade():
    if op.get_bind().execute(sa.text("SELECT COUNT(*) FROM passports WHERE manual_status IS NOT NULL")).scalar():
        raise RuntimeError("Сначала верните паспорта в автоматический режим: откат удалит ручные состояния.")
    with op.batch_alter_table("passports") as batch:
        batch.drop_constraint("ck_passports_manual_status", type_="check")
        batch.drop_column("manual_status")
