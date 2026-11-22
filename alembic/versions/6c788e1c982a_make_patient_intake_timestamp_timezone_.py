
"""Make patient intake timestamp timezone aware

Revision ID: 6c788e1c982a
Revises: e4adf005a58a
"""

from alembic import op
import sqlalchemy as sa


revision = "6c788e1c982a"
down_revision = "e4adf005a58a"
branch_labels = None
depends_on = None


def upgrade():
    op.alter_column(
        "patient_intakes",
        "created_at",
        existing_type=sa.DateTime(timezone=False),
        type_=sa.DateTime(timezone=True),
        existing_nullable=False,
        postgresql_using="created_at AT TIME ZONE 'UTC'",
    )


def downgrade():
    op.alter_column(
        "patient_intakes",
        "created_at",
        existing_type=sa.DateTime(timezone=True),
        type_=sa.DateTime(timezone=False),
        existing_nullable=False,
        postgresql_using="created_at AT TIME ZONE 'UTC'",
    )
