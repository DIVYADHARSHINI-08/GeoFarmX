"""
FastAPI database integration tests for GeoFarmX.

Verifies:
- Database dependency injection
- Independent request sessions
- Session cleanup
- Transaction rollback
- Application lifespan cleanup
- Optional live database API connectivity
"""
'''
import os

from unittest.mock import MagicMock, patch

import pytest

from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.api.dependencies import DatabaseSession
from app.main import app


# Isolated test application.
# These endpoints are not exposed by GeoFarmX itself.
test_app = FastAPI()


@test_app.get("/session-test")
def session_test(db: DatabaseSession):

    result = db.execute(
        text("SELECT 1")
    ).scalar_one()

    return {
        "database_result": result,
    }


@test_app.get("/rollback-test")
def rollback_test(db: DatabaseSession):

    raise HTTPException(
        status_code=409,
        detail="Intentional transaction failure.",
    )


def test_request_database_sessions() -> None:
    """Verify independent sessions for different requests."""

    first_session = MagicMock()
    second_session = MagicMock()

    first_session.execute.return_value.scalar_one.return_value = 1

    second_session.execute.return_value.scalar_one.return_value = 1

    session_factory = MagicMock()

    session_factory.side_effect = [
        first_session,
        second_session,
    ]

    with patch(
        "app.db.session.get_session_factory",
        return_value=session_factory,
    ):

        with TestClient(test_app) as client:

            first_response = client.get("/session-test")

            second_response = client.get("/session-test")

    assert first_response.status_code == 200

    assert second_response.status_code == 200

    assert first_response.json() == {
        "database_result": 1,
    }

    assert second_response.json() == {
        "database_result": 1,
    }

    assert session_factory.call_count == 2

    first_session.close.assert_called_once()
    second_session.close.assert_called_once()


def test_failed_request_rolls_back() -> None:
    """Verify rollback and cleanup when an endpoint fails."""

    mock_session = MagicMock()

    session_factory = MagicMock(
        return_value=mock_session,
    )

    with patch(
        "app.db.session.get_session_factory",
        return_value=session_factory,
    ):

        with TestClient(test_app) as client:

            response = client.get("/rollback-test")

    assert response.status_code == 409

    mock_session.rollback.assert_called_once()

    mock_session.close.assert_called_once()


def test_application_shutdown_cleanup() -> None:
    """Verify database cleanup during application shutdown."""

    with patch(
        "app.core.lifespan.dispose_database",
    ) as cleanup:

        with TestClient(app) as client:

            response = client.get(
                "/api/v1/system/health"
            )

            assert response.status_code == 200

            cleanup.assert_not_called()

        cleanup.assert_called_once()


@pytest.mark.skipif(
    os.getenv("RUN_DATABASE_TESTS") != "1",
    reason="Live database integration tests are opt-in.",
)
def test_live_fastapi_database_request() -> None:
    """Verify a FastAPI request using the real database."""

    with TestClient(test_app) as client:

        response = client.get("/session-test")

    assert response.status_code == 200

    assert response.json() == {
        "database_result": 1,
    }
'''

"""
GeoFarmX PostgreSQL and PostGIS integration tests.

These tests verify the migrated application schema using
synthetic records and rollback-protected transactions.
"""

import os

from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest

from geoalchemy2.elements import WKTElement

from sqlalchemy import func, inspect, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.base import Base
from app.db.session import get_engine

from app.models import (
    Role,
    User,
    Farm,
    Field,
    FieldBoundary,
    DataSource,
    SourceVariable,
    DataAcquisition,
    EnvironmentalObservation,
    UnifiedFarmProfile,
    ProfileObservation,
    AnalysisRun,
    DecisionResult,
    DecisionEvidence,
    Recommendation,
    Alert,
)


pytestmark = pytest.mark.skipif(
    os.getenv("RUN_DATABASE_TESTS") != "1",
    reason="Real database integration tests are disabled.",
)


TEST_GEOMETRY = (
    "MULTIPOLYGON((("
    "80.270 13.080,"
    "80.271 13.080,"
    "80.271 13.081,"
    "80.270 13.081,"
    "80.270 13.080"
    ")))"
)


def verify_database_target(connection):
    """Ensure tests are connected to the development database."""

    database_name = connection.scalar(
        text("SELECT current_database()")
    )

    database_user = connection.scalar(
        text("SELECT current_user")
    )

    assert database_name == "geofarmx"
    assert database_user == "geofarmx_app"


@pytest.fixture
def db_session():
    """Provide a session protected by an external transaction."""

    engine = get_engine()

    assert engine.dialect.name == "postgresql"

    with engine.connect() as connection:

        transaction = connection.begin()

        try:
            verify_database_target(connection)

            with Session(
                bind=connection,
                join_transaction_mode="create_savepoint",
            ) as session:

                yield session

        finally:
            if transaction.is_active:
                transaction.rollback()


def persist(session, instance):
    """Insert a record and retrieve generated values."""

    session.add(instance)
    session.flush()

    return instance


def create_test_farm(session):
    """Create a synthetic user, farm, field and boundary."""

    suffix = uuid4().hex[:12]

    role = persist(
        session,
        Role(
            code=f"test_{suffix}",
            name="Integration Test Role",
        ),
    )

    user = persist(
        session,
        User(
            full_name="GeoFarmX Test User",
            email=f"test-{suffix}@example.com",
            password_hash="synthetic-test-hash",
            role=role,
            is_active=True,
        ),
    )

    farm = persist(
        session,
        Farm(
            owner=user,
            name="Synthetic Integration Farm",
        ),
    )

    field = persist(
        session,
        Field(
            farm=farm,
            name="Synthetic Test Field",
        ),
    )

    boundary = persist(
        session,
        FieldBoundary(
            field=field,
            version=1,
            geometry=WKTElement(
                TEST_GEOMETRY,
                srid=4326,
            ),
            source="drawn",
            created_by_id=user.id,
        ),
    )

    return role, user, farm, field, boundary


def create_test_observation(session, boundary):
    """Create synthetic source and environmental records."""

    suffix = uuid4().hex[:12]
    now = datetime.now(timezone.utc)

    source = persist(
        session,
        DataSource(
            code=f"test_weather_{suffix}",
            provider="Synthetic Test Provider",
            dataset_name="Integration Test Weather",
            dataset_version="1.0",
            category="weather",
            coverage_scope="global",
            access_method="api",
        ),
    )

    variable = persist(
        session,
        SourceVariable(
            source=source,
            code="precipitation",
            display_name="Precipitation",
            native_unit="mm",
            canonical_unit="mm",
            data_kind="numeric",
            evidence_type="gridded_model",
        ),
    )

    acquisition = persist(
        session,
        DataAcquisition(
            source=source,
            field_boundary_id=boundary.id,
            status="succeeded",
            created_at=now,
            started_at=now,
            finished_at=now,
            source_code_snapshot=source.code,
            provider_snapshot=source.provider,
            dataset_version_snapshot="1.0",
            asset_reference="synthetic/weather.json",
            request_parameters={},
        ),
    )

    observation = persist(
        session,
        EnvironmentalObservation(
            field_boundary_id=boundary.id,
            source_id=source.id,
            source_variable_id=variable.id,
            acquisition_id=acquisition.id,
            variable_code_snapshot="precipitation",
            data_kind="numeric",
            numeric_value=12.5,
            native_unit="mm",
            unit="mm",
            value_status="present",
            evidence_type="gridded_model",
            temporal_kind="observation",
            valid_from=now - timedelta(days=1),
            valid_to=now,
            spatial_support="grid_cell",
            quality_status="good",
            processing_version="test-1.0",
        ),
    )

    return observation


def create_test_profile(session, boundary):
    """Create a synthetic integrated farm profile."""

    observation = create_test_observation(
        session,
        boundary,
    )

    profile = persist(
        session,
        UnifiedFarmProfile(
            field_boundary_id=boundary.id,
            version=1,
            as_of=datetime.now(timezone.utc),
            schema_version="1.0",
            generation_version="test-1.0",
            status="ready",
            location_context={
                "country_code": "IN",
            },
            agricultural_context={},
            environmental_summary={
                "precipitation_mm": 12.5,
            },
            quality_summary={
                "synthetic": True,
            },
        ),
    )

    membership = persist(
        session,
        ProfileObservation(
            profile_id=profile.id,
            observation_id=observation.id,
            field_boundary_id=boundary.id,
            evidence_role="primary",
        ),
    )

    return profile, observation, membership


def test_postgresql_schema_available(db_session):
    """Verify all registered model tables exist."""

    expected_tables = set(Base.metadata.tables.keys())

    actual_tables = set(
        inspect(
            db_session.connection()
        ).get_table_names(schema="public")
    )

    missing_tables = expected_tables - actual_tables

    assert not missing_tables, (
        f"Missing application tables: {missing_tables}"
    )

    assert "alembic_version" in actual_tables

    postgis_version = db_session.scalar(
        text("SELECT PostGIS_Version()")
    )

    assert postgis_version


def test_farm_and_boundary_persistence(db_session):
    """Verify farm persistence and spatial calculations."""

    role, user, farm, field, boundary = create_test_farm(
        db_session
    )

    db_session.refresh(boundary)

    assert user.role_id == role.id
    assert farm.owner_id == user.id
    assert field.farm_id == farm.id

    assert boundary.field_id == field.id
    assert boundary.area_m2 is not None

    area = float(boundary.area_m2)

    assert 11000 < area < 13000

    result = db_session.execute(
        select(
            func.ST_SRID(FieldBoundary.geometry),
            func.ST_IsValid(FieldBoundary.geometry),
            func.ST_Intersects(
                FieldBoundary.geometry,
                func.ST_SetSRID(
                    func.ST_MakePoint(
                        80.2705,
                        13.0805,
                    ),
                    4326,
                ),
            ),
        ).where(
            FieldBoundary.id == boundary.id
        )
    ).one()

    srid, is_valid, intersects = result

    assert srid == 4326
    assert is_valid is True
    assert intersects is True


def test_unique_role_constraint(db_session):
    """Verify duplicate role codes are rejected."""

    code = f"test_{uuid4().hex[:12]}"

    persist(
        db_session,
        Role(
            code=code,
            name="Original Test Role",
        ),
    )

    with pytest.raises(IntegrityError):

        with db_session.begin_nested():

            persist(
                db_session,
                Role(
                    code=code,
                    name="Duplicate Test Role",
                ),
            )


def test_unified_farm_profile_integration(db_session):
    """Verify observation and profile relationships."""

    _, _, _, _, boundary = create_test_farm(
        db_session
    )

    profile, observation, membership = create_test_profile(
        db_session,
        boundary,
    )

    db_session.expire_all()

    stored_profile = db_session.get(
        UnifiedFarmProfile,
        profile.id,
    )

    stored_observation = db_session.get(
        EnvironmentalObservation,
        observation.id,
    )

    assert stored_profile is not None
    assert stored_observation is not None

    assert stored_profile.field_boundary_id == boundary.id

    assert float(
        stored_observation.numeric_value
    ) == pytest.approx(12.5)

    assert stored_observation.unit == "mm"

    assert (
        stored_observation.evidence_type
        == "gridded_model"
    )

    assert membership.profile_id == stored_profile.id

    assert (
        membership.observation_id
        == stored_observation.id
    )


def test_cross_boundary_evidence_rejected(db_session):
    """Prevent attaching another boundary's observation."""

    _, _, _, _, boundary_one = create_test_farm(
        db_session
    )

    _, _, _, _, boundary_two = create_test_farm(
        db_session
    )

    profile, _, _ = create_test_profile(
        db_session,
        boundary_one,
    )

    unrelated_observation = create_test_observation(
        db_session,
        boundary_two,
    )

    with pytest.raises(IntegrityError):

        with db_session.begin_nested():

            persist(
                db_session,
                ProfileObservation(
                    profile_id=profile.id,
                    observation_id=unrelated_observation.id,
                    field_boundary_id=boundary_one.id,
                    evidence_role="primary",
                ),
            )


def test_decision_intelligence_integration(db_session):
    """Verify analysis, evidence and decision outputs."""

    _, _, _, _, boundary = create_test_farm(
        db_session
    )

    profile, observation, _ = create_test_profile(
        db_session,
        boundary,
    )

    now = datetime.now(timezone.utc)

    analysis = persist(
        db_session,
        AnalysisRun(
            profile_id=profile.id,
            service_code="crop_health",
            method_name="Synthetic Integration Method",
            method_type="rule_based",
            method_version="1.0",
            status="succeeded",
            created_at=now,
            started_at=now,
            finished_at=now,
            feature_snapshot={
                "synthetic": True,
            },
            input_parameters={},
        ),
    )

    result = persist(
        db_session,
        DecisionResult(
            analysis_run_id=analysis.id,
            profile_id=profile.id,
            result_code="synthetic_health_indicator",
            category="crop_health",
            title="Synthetic Health Indicator",
            status="available",
            score=0.75,
            score_label="Test indicator",
            summary="Synthetic database integration result.",
            explanation="Not a real agricultural assessment.",
        ),
    )

    evidence = persist(
        db_session,
        DecisionEvidence(
            decision_result_id=result.id,
            profile_id=profile.id,
            observation_id=observation.id,
            evidence_role="supporting",
        ),
    )

    recommendation = persist(
        db_session,
        Recommendation(
            decision_result_id=result.id,
            title="Synthetic Recommendation",
            description="Integration testing only.",
            rationale="Verify persistence of recommendations.",
            requires_review=True,
            review_status="pending",
        ),
    )

    alert = persist(
        db_session,
        Alert(
            decision_result_id=result.id,
            alert_type="crop_health",
            title="Synthetic Test Alert",
            message="Integration testing only.",
            severity="warning",
            status="open",
        ),
    )

    db_session.expire_all()

    assert evidence.decision_result_id == result.id

    assert evidence.observation_id == observation.id

    assert recommendation.decision_result_id == result.id

    assert recommendation.requires_review is True

    assert alert.decision_result_id == result.id

    assert alert.status == "open"

    assert float(result.score) == pytest.approx(0.75)


def test_transaction_rollback():
    """Verify synthetic records do not persist after rollback."""

    engine = get_engine()

    assert engine.dialect.name == "postgresql"

    code = f"rollback_{uuid4().hex[:12]}"

    with engine.connect() as connection:

        transaction = connection.begin()

        try:
            verify_database_target(connection)

            with Session(
                bind=connection,
                join_transaction_mode="create_savepoint",
            ) as session:

                role = persist(
                    session,
                    Role(
                        code=code,
                        name="Rollback Test Role",
                    ),
                )

                assert role.id is not None

                session.commit()

                stored_role = connection.execute(
                    select(Role.id).where(
                        Role.code == code
                    )
                ).scalar_one_or_none()

                assert stored_role is not None

        finally:
            if transaction.is_active:
                transaction.rollback()

    with Session(engine) as verification_session:

        stored_role = verification_session.scalar(
            select(Role.id).where(
                Role.code == code
            )
        )

        assert stored_role is None