"""Seed default workspace and project for legacy single-user mode."""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "003"
down_revision: Union[str, None] = "002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    workspace_count = bind.execute(sa.text("SELECT COUNT(*) FROM workspace")).scalar_one()
    if workspace_count == 0:
        op.execute(
            sa.text(
                """
                INSERT INTO workspace (name, slug)
                VALUES ('Default', 'default')
                """
            )
        )
        op.execute(
            sa.text(
                """
                INSERT INTO project (workspace_id, name, slug, description)
                SELECT id, 'Personal', 'personal', '默认个人项目（阶段 8 迁移）'
                FROM workspace
                WHERE slug = 'default'
                """
            )
        )


def downgrade() -> None:
    bind = op.get_bind()
    bind.execute(sa.text("DELETE FROM project WHERE slug = 'personal'"))
    bind.execute(sa.text("DELETE FROM workspace WHERE slug = 'default'"))
