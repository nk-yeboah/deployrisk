"""Drop legacy table."""

revision = "0002"
down_revision = "0001"


def upgrade() -> None:
    op.drop_table("legacy_sessions")
