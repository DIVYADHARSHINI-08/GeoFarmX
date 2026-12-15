"""
GeoFarmX decision support model tests.

Verifies analytical results, evidence integrity,
recommendation review and alert lifecycle constraints.
"""

from datetime import datetime, timezone
from uuid import uuid4

import pytest

from sqlalchemy import (
    Column,
    MetaData,
    Table,
    UniqueConstraint,
    Uuid,
    create_engine,
    event,
)
from sqlalchemy.dialects import postgresql
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, configure_mappers
from sqlalchemy.schema import CreateTable

from app.db.base import Base

from app.models import (
    AnalysisRun,
    DecisionResult,
    DecisionEvidence,
    Recommendation,
    Alert,
)


@pytest.fixture
def db_context():
    """Creates an isolated relational test database."""

    engine = create_engine(
        "sqlite+pysqlite:///:memory:"
    )

    @event.listens_for(engine, "connect")
    def enable_foreign_keys(
        dbapi_connection,
        connection_record,
    ):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    reference_metadata = MetaData()

    profiles = Table(
        "unified_farm_profiles",
        reference_metadata,
        Column(
            "id",
            Uuid(as_uuid=True),
            primary_key=True,
        ),
    )

    Table(
        "crops",
        reference_metadata,
        Column(
            "id",
            Uuid(as_uuid=True),
            primary_key=True,
        ),
    )

    Table(
        "users",
        reference_metadata,
        Column(
            "id",
            Uuid(as_uuid=True),
            primary_key=True,
        ),
    )

    profile_evidence = Table(
        "profile_observations",
        reference_metadata,
        Column(
            "id",
            Uuid(as_uuid=True),
            primary_key=True,
        ),
        Column(
            "profile_id",
            Uuid(as_uuid=True),
            nullable=False,
        ),
        Column(
            "observation_id",
            Uuid(as_uuid=True),
            nullable=False,
        ),
        UniqueConstraint(
            "profile_id",
            "observation_id",
        ),
    )

    profile_a = uuid4()
    profile_b = uuid4()

    observation_a = uuid4()
    observation_b = uuid4()

    try:
        reference_metadata.create_all(engine)

        with engine.begin() as connection:

            connection.execute(
                profiles.insert(),
                [
                    {"id": profile_a},
                    {"id": profile_b},
                ],
            )

            connection.execute(
                profile_evidence.insert(),
                [
                    {
                        "id": uuid4(),
                        "profile_id": profile_a,
                        "observation_id": observation_a,
                    },
                    {
                        "id": uuid4(),
                        "profile_id": profile_b,
                        "observation_id": observation_b,
                    },
                ],
            )

        Base.metadata.create_all(
            engine,
            tables=[
                AnalysisRun.__table__,
                DecisionResult.__table__,
                DecisionEvidence.__table__,
                Recommendation.__table__,
                Alert.__table__,
            ],
        )

        with Session(engine) as session:

            yield (
                session,
                profile_a,
                profile_b,
                observation_a,
                observation_b,
            )

    finally:
        engine.dispose()


def create_analysis_run(
    session,
    profile_id,
    **overrides,
):
    """Creates a synthetic analysis execution."""

    now = datetime.now(timezone.utc)

    attributes = {
        "profile_id": profile_id,
        "service_code": "crop_health",
        "method_name": "Synthetic Test Method",
        "method_type": "rule_based",
        "method_version": "1.0",
        "status": "succeeded",
        "created_at": now,
        "started_at": now,
        "finished_at": now,
    }

    attributes.update(overrides)

    run = AnalysisRun(**attributes)

    session.add(run)
    session.flush()

    return run


def create_decision_result(
    session,
    run,
    **overrides,
):
    """Creates a synthetic analytical result."""

    attributes = {
        "analysis_run_id": run.id,
        "profile_id": run.profile_id,
        "result_code": "synthetic_health_result",
        "category": "crop_health",
        "title": "Synthetic Crop Health Result",
        "status": "available",
        "score": 0.75,
        "score_label": "Health indicator",
        "summary": "Synthetic test output",
        "explanation": "Synthetic evidence explanation",
    }

    attributes.update(overrides)

    result = DecisionResult(**attributes)

    session.add(result)
    session.flush()

    return result


def test_metadata_and_postgresql_ddl():
    """Verifies analytical model registration."""

    configure_mappers()

    expected_tables = {
        "analysis_runs",
        "decision_results",
        "decision_evidence",
        "recommendations",
        "alerts",
    }

    assert expected_tables.issubset(
        Base.metadata.tables.keys()
    )

    ddl = str(
        CreateTable(
            DecisionResult.__table__
        ).compile(
            dialect=postgresql.dialect()
        )
    ).upper()

    assert "UUID" in ddl
    assert "JSONB" in ddl
    assert "FOREIGN KEY" in ddl


def test_valid_decision_evidence(db_context):
    """Verifies valid analytical evidence association."""

    session, profile_a, _, observation_a, _ = db_context

    run = create_analysis_run(
        session,
        profile_a,
    )

    result = create_decision_result(
        session,
        run,
    )

    evidence = DecisionEvidence(
        decision_result_id=result.id,
        profile_id=profile_a,
        observation_id=observation_a,
        evidence_role="supporting",
    )

    session.add(evidence)
    session.flush()

    assert evidence.id is not None
    assert result.score == 0.75


def test_cross_profile_result_rejected(db_context):
    """Prevents a result using the wrong profile."""

    session, profile_a, profile_b, _, _ = db_context

    run = create_analysis_run(
        session,
        profile_a,
    )

    with pytest.raises(IntegrityError):

        create_decision_result(
            session,
            run,
            profile_id=profile_b,
        )

    session.rollback()


def test_evidence_outside_profile_rejected(db_context):
    """Prevents unrelated observations supporting results."""

    session, profile_a, _, _, observation_b = db_context

    run = create_analysis_run(
        session,
        profile_a,
    )

    result = create_decision_result(
        session,
        run,
    )

    evidence = DecisionEvidence(
        decision_result_id=result.id,
        profile_id=profile_a,
        observation_id=observation_b,
        evidence_role="supporting",
    )

    session.add(evidence)

    with pytest.raises(IntegrityError):
        session.flush()

    session.rollback()


@pytest.mark.parametrize(
    "overrides",
    [
        {"score": 1.5},
        {"status": "insufficient_data"},
    ],
    ids=[
        "invalid_score",
        "insufficient_data_with_score",
    ],
)
def test_invalid_decision_result(
    db_context,
    overrides,
):
    """Verifies result integrity constraints."""

    session, profile_a, _, _, _ = db_context

    run = create_analysis_run(
        session,
        profile_a,
    )

    with pytest.raises(IntegrityError):

        create_decision_result(
            session,
            run,
            **overrides,
        )

    session.rollback()


def test_failed_run_requires_error_code(db_context):
    """Prevents unexplained analytical failures."""

    session, profile_a, _, _, _ = db_context

    with pytest.raises(IntegrityError):

        create_analysis_run(
            session,
            profile_a,
            status="failed",
            error_code=None,
        )

    session.rollback()


def test_recommendation_requires_review_by_default(
    db_context,
):
    """Verifies recommendation review defaults."""

    session, profile_a, _, _, _ = db_context

    run = create_analysis_run(
        session,
        profile_a,
    )

    result = create_decision_result(
        session,
        run,
    )

    recommendation = Recommendation(
        decision_result_id=result.id,
        title="Synthetic Recommendation",
        description="Synthetic advisory action",
        rationale="Synthetic analytical rationale",
    )

    session.add(recommendation)
    session.flush()

    assert recommendation.requires_review is True
    assert recommendation.review_status == "pending"


@pytest.mark.parametrize(
    "overrides",
    [
        {
            "impact_level": "high",
            "requires_review": False,
            "review_status": "not_required",
        },
        {
            "review_status": "approved",
            "reviewed_by_id": None,
            "reviewed_at": None,
        },
    ],
    ids=[
        "high_impact_without_review",
        "approval_without_reviewer",
    ],
)
def test_invalid_recommendation_review(
    db_context,
    overrides,
):
    """Verifies mandatory human review constraints."""

    session, profile_a, _, _, _ = db_context

    run = create_analysis_run(
        session,
        profile_a,
    )

    result = create_decision_result(
        session,
        run,
    )

    attributes = {
        "decision_result_id": result.id,
        "title": "Synthetic Recommendation",
        "description": "Synthetic advisory action",
        "rationale": "Synthetic rationale",
    }

    attributes.update(overrides)

    recommendation = Recommendation(
        **attributes
    )

    session.add(recommendation)

    with pytest.raises(IntegrityError):
        session.flush()

    session.rollback()


def test_valid_alert_lifecycle(db_context):
    """Verifies alert acknowledgement and resolution."""

    session, profile_a, _, _, _ = db_context

    run = create_analysis_run(
        session,
        profile_a,
    )

    result = create_decision_result(
        session,
        run,
    )

    alert = Alert(
        decision_result_id=result.id,
        alert_type="synthetic_crop_health",
        title="Synthetic Alert",
        message="Synthetic warning message",
        severity="warning",
    )

    session.add(alert)
    session.flush()

    assert alert.status == "open"

    alert.status = "acknowledged"
    alert.acknowledged_at = datetime.now(
        timezone.utc
    )

    session.flush()

    assert alert.status == "acknowledged"

    alert.status = "resolved"
    alert.resolved_at = datetime.now(
        timezone.utc
    )

    session.flush()

    assert alert.status == "resolved"


def test_invalid_alert_resolution(db_context):
    """Rejects resolution without a resolution timestamp."""

    session, profile_a, _, _, _ = db_context

    run = create_analysis_run(
        session,
        profile_a,
    )

    result = create_decision_result(
        session,
        run,
    )

    alert = Alert(
        decision_result_id=result.id,
        alert_type="synthetic_alert",
        title="Synthetic Alert",
        message="Synthetic warning",
        status="resolved",
        resolved_at=None,
    )

    session.add(alert)

    with pytest.raises(IntegrityError):
        session.flush()

    session.rollback()