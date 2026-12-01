"""Create users table."""

revision = "0001"
down_revision = None


def upgrade() -> None:
    op.create_table("users")
