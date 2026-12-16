import sqlalchemy as sa
from alembic import op

revision = ${repr(up_revision)}
down_revision = ${repr(down_revision)}
branch_labels = None
depends_on = None


def upgrade() -> None:
    """${message}"""
    ${upgrades if upgrades else "return None"}


def downgrade() -> None:
    """${message} 되돌리기"""
    ${downgrades if downgrades else "return None"}
