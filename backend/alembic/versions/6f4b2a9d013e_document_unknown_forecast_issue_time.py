"""Document unknown forecast issue time.

Revision ID: 6f4b2a9d013e
Revises: c89fc4888eed
"""

from alembic import op
from sqlalchemy import text


revision = "6f4b2a9d013e"

down_revision = "c89fc4888eed"

branch_labels = None

depends_on = None


CONSTRAINT_NAME = (
    "ck_environmental_observations_"
    "forecast_requires_issue_time"
)


def upgrade():

    op.drop_constraint(
        op.f(CONSTRAINT_NAME),
        "environmental_observations",
        type_="check",
    )

    op.create_check_constraint(
        op.f(CONSTRAINT_NAME),
        "environmental_observations",
        (
            "temporal_kind <> 'forecast' "
            "OR issued_at IS NOT NULL "
            "OR COALESCE("
            "processing_metadata ->> "
            "'forecast_issue_time_status', "
            "''"
            ") = 'not_provided'"
        ),
    )


def downgrade():

    connection = op.get_bind()

    count = connection.scalar(
        text("""
            SELECT COUNT(*)
            FROM environmental_observations
            WHERE temporal_kind = 'forecast'
              AND issued_at IS NULL
        """)
    )

    if count:

        raise RuntimeError(
            "Cannot restore the previous constraint "
            "while forecasts without known issue "
            "timestamps exist."
        )

    op.drop_constraint(
        op.f(CONSTRAINT_NAME),
        "environmental_observations",
        type_="check",
    )

    op.create_check_constraint(
        op.f(CONSTRAINT_NAME),
        "environmental_observations",
        (
            "temporal_kind <> 'forecast' "
            "OR issued_at IS NOT NULL"
        ),
    )
