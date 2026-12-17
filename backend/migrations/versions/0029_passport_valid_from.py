"""Store the actual start date separately from historical expiry dates."""

import sqlalchemy as sa
from alembic import op

revision = "0029_passport_valid_from"
down_revision = "0028_passport_manual_status"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("passports") as batch:
        batch.add_column(sa.Column("valid_from", sa.Date(), nullable=True))


def downgrade():
    with op.batch_alter_table("passports") as batch:
        batch.drop_column("valid_from")
