"""Bind SSO users to the stable OIDC issuer and subject."""

import sqlalchemy as sa
from alembic import op

revision = "0028_user_sso_identity"
down_revision = "0027_personal_document_errors"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("users") as batch:
        batch.add_column(sa.Column("sso_issuer", sa.String(512), nullable=True))
        batch.add_column(sa.Column("sso_subject", sa.String(255), nullable=True))
        batch.create_unique_constraint("uq_users_sso_identity", ["sso_issuer", "sso_subject"])


def downgrade():
    # Keep accounts externally authenticated; downgrading must not enable passwords.
    with op.batch_alter_table("users") as batch:
        batch.drop_constraint("uq_users_sso_identity", type_="unique")
        batch.drop_column("sso_subject")
        batch.drop_column("sso_issuer")
