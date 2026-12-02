"""Add email index without downgrade rollback (branched from 0001)."""

revision = "0003"
down_revision = "0001"


def upgrade() -> None:
    op.create_index("ix_users_email", "users", ["email"])
