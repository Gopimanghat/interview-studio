from alembic import op
import sqlalchemy as sa


revision = "0002_account_history_fields"
down_revision = "0001_initial_schema"
branch_labels = None
depends_on = None


def _column_names(table_name: str) -> set[str]:
    return {column["name"] for column in sa.inspect(op.get_bind()).get_columns(table_name)}


def upgrade() -> None:
    candidate_columns = _column_names("candidates")
    if "user_id" not in candidate_columns:
        op.add_column("candidates", sa.Column("user_id", sa.String(), nullable=True))
    if "guest_session_id" not in candidate_columns:
        op.add_column("candidates", sa.Column("guest_session_id", sa.String(), nullable=True))

    session_columns = _column_names("interview_sessions")
    if "updated_at" not in session_columns:
        op.add_column(
            "interview_sessions",
            sa.Column("updated_at", sa.DateTime(), nullable=True),
        )
    op.execute(
        "UPDATE interview_sessions "
        "SET updated_at = created_at WHERE updated_at IS NULL"
    )


def downgrade() -> None:
    raise RuntimeError("This migration adds persisted data fields and cannot be downgraded safely.")
