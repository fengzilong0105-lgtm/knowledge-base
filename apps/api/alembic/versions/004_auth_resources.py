"""Add project_id and ownership columns to knowledge resources."""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "004"
down_revision: Union[str, None] = "003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("knowledge_source", sa.Column("project_id", sa.Integer(), nullable=True))
    op.add_column("knowledge_source", sa.Column("created_by_user_id", sa.Integer(), nullable=True))
    op.add_column(
        "knowledge_source",
        sa.Column("sensitivity", sa.String(length=16), nullable=False, server_default="public"),
    )

    op.execute(
        sa.text(
            """
            UPDATE knowledge_source
            SET project_id = (
                SELECT p.id
                FROM project p
                JOIN workspace w ON w.id = p.workspace_id
                WHERE w.slug = 'default' AND p.slug = 'personal'
                LIMIT 1
            )
            WHERE project_id IS NULL
            """
        )
    )

    op.alter_column("knowledge_source", "project_id", nullable=False)
    op.create_index("ix_knowledge_source_project_id", "knowledge_source", ["project_id"])
    op.create_foreign_key(
        "fk_knowledge_source_project_id",
        "knowledge_source",
        "project",
        ["project_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.create_foreign_key(
        "fk_knowledge_source_created_by_user_id",
        "knowledge_source",
        "user",
        ["created_by_user_id"],
        ["id"],
        ondelete="SET NULL",
    )

    op.add_column("ingestion_task", sa.Column("created_by_user_id", sa.Integer(), nullable=True))
    op.create_foreign_key(
        "fk_ingestion_task_created_by_user_id",
        "ingestion_task",
        "user",
        ["created_by_user_id"],
        ["id"],
        ondelete="SET NULL",
    )

    op.add_column("advice_report", sa.Column("project_id", sa.Integer(), nullable=True))
    op.add_column("advice_report", sa.Column("created_by_user_id", sa.Integer(), nullable=True))
    op.add_column(
        "advice_report",
        sa.Column("visibility", sa.String(length=16), nullable=False, server_default="private"),
    )

    op.execute(
        sa.text(
            """
            UPDATE advice_report
            SET project_id = (
                SELECT p.id
                FROM project p
                JOIN workspace w ON w.id = p.workspace_id
                WHERE w.slug = 'default' AND p.slug = 'personal'
                LIMIT 1
            )
            WHERE project_id IS NULL
            """
        )
    )

    op.alter_column("advice_report", "project_id", nullable=False)
    op.create_index("ix_advice_report_project_id", "advice_report", ["project_id"])
    op.create_foreign_key(
        "fk_advice_report_project_id",
        "advice_report",
        "project",
        ["project_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.create_foreign_key(
        "fk_advice_report_created_by_user_id",
        "advice_report",
        "user",
        ["created_by_user_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_constraint("fk_advice_report_created_by_user_id", "advice_report", type_="foreignkey")
    op.drop_constraint("fk_advice_report_project_id", "advice_report", type_="foreignkey")
    op.drop_index("ix_advice_report_project_id", table_name="advice_report")
    op.drop_column("advice_report", "visibility")
    op.drop_column("advice_report", "created_by_user_id")
    op.drop_column("advice_report", "project_id")

    op.drop_constraint("fk_ingestion_task_created_by_user_id", "ingestion_task", type_="foreignkey")
    op.drop_column("ingestion_task", "created_by_user_id")

    op.drop_constraint("fk_knowledge_source_created_by_user_id", "knowledge_source", type_="foreignkey")
    op.drop_constraint("fk_knowledge_source_project_id", "knowledge_source", type_="foreignkey")
    op.drop_index("ix_knowledge_source_project_id", table_name="knowledge_source")
    op.drop_column("knowledge_source", "sensitivity")
    op.drop_column("knowledge_source", "created_by_user_id")
    op.drop_column("knowledge_source", "project_id")
