"""Climate generation route tests with genuine read-side integrity checks."""
from contextlib import ExitStack
from copy import deepcopy
from types import SimpleNamespace as NS
from unittest import TestCase
from unittest.mock import MagicMock, patch
from uuid import UUID, uuid4

from fastapi import HTTPException
from sqlalchemy.exc import OperationalError

from app.api.v1 import climate_analysis_generation as api
from app.api.v1 import climate_analysis_intelligence as read_api
from test_climate_analysis_api import context, refresh


def generation(empty=False):
    c = context(empty=empty)
    c.farmer_id = uuid4()
    parts = c.base.split("/")
    c.farm_id, c.field_id = UUID(parts[2]), UUID(parts[4])
    c.app.include_router(api.router, prefix="/farms/{farm_id}/fields/{field_id}/location")
    c.app.dependency_overrides[api.require_farmer] = lambda: NS(id=c.farmer_id)
    c.session.scalar.return_value = c.profile
    c.transaction = MagicMock()
    c.transaction.__enter__.return_value = c.session
    c.transaction.__exit__.return_value = False
    c.factory = MagicMock()
    c.factory.begin.return_value = c.transaction
    c.fields = MagicMock()
    c.fields.get_owned.return_value = NS(id=c.field_id)
    c.boundaries = MagicMock()
    c.boundaries.get_by_version.return_value = NS(
        id=c.profile.field_boundary_id, field_id=c.field_id, version=1)
    c.service = MagicMock()
    c.service.create.return_value = c.run
    return c


def body(c):
    return {"profile_id": str(c.profile.id), "assessment_year": 2025,
            "generation_confirmed": True}


def post(c, payload=None, version=1):
    with ExitStack() as stack:
        for name, value in (
            ("get_session_factory", lambda: c.factory),
            ("FieldRepository", lambda session: c.fields),
            ("BoundaryRepository", lambda session: c.boundaries),
            ("ClimateAnalysisPersistenceService", lambda session: c.service),
        ):
            stack.enter_context(patch.object(api, name, value))
        stack.enter_context(patch.object(read_api, "analyze_saved_climate_with_seasons",
                                   return_value=deepcopy(c.expected)))
        return c.client.post(c.base, params={} if version is None else {"boundary_version": version},
                             json=body(c) if payload is None else payload)


class TestClimateGeneration(TestCase):
    def test_generate(self):
        c = generation()
        r = post(c)
        self.assertEqual(r.status_code, 201, r.text)
        data = r.json()
        self.assertEqual(data["id"], str(c.run.id))
        self.assertEqual(data["report_sha256"], c.run.execution_metadata["report_sha256"])
        self.assertEqual(data["evidence_count"], 14)
        self.assertEqual(data["analysis_status"], "partial")
        self.assertEqual(data["result_status"], "insufficient_data")
        self.assertTrue(data["previous_runs_preserved"])
        for flag in ("prediction_performed", "recommendation_generated",
                     "external_acquisition_performed", "climate_normal_assessed", "trend_assessed"):
            self.assertIs(data[flag], False)
        self.assertIn("no-store", r.headers["cache-control"])
        self.assertNotIn("report", data)
        self.assertNotIn("execution_metadata", data)
        c.service.create.assert_called_once_with(
            owner_id=c.farmer_id, farm_id=c.farm_id, field_id=c.field_id,
            boundary_version=1, profile_id=c.profile.id, year=2025)
        c.fields.get_owned.assert_called_once_with(
            owner_id=c.farmer_id, farm_id=c.farm_id, field_id=c.field_id)
        c.boundaries.get_by_version.assert_called_once_with(c.field_id, 1)
        self.assertIn("REPEATABLE READ", str(c.session.execute.call_args_list[0].args[0]))
        c.transaction.__exit__.assert_called_once_with(None, None, None)
        c.session.commit.assert_not_called()
        c.session.delete.assert_not_called()

    def test_empty_success(self):
        c = generation(empty=True)
        r = post(c)
        self.assertEqual(r.status_code, 201, r.text)
        self.assertEqual(r.json()["evidence_count"], 0)
        self.assertEqual(r.json()["analysis_status"], "insufficient_data")

    def test_confirmation_strict(self):
        for value in (False, "true", 1, None):
            c = generation()
            data = body(c)
            data["generation_confirmed"] = value
            self.assertEqual(post(c, data).status_code, 422)
            c.factory.begin.assert_not_called()
            c.service.create.assert_not_called()

    def test_year_strict(self):
        for year in (True, "2025", 2025.5, 1949, 9999):
            c = generation()
            data = body(c)
            data["assessment_year"] = year
            self.assertEqual(post(c, data).status_code, 422)
            c.factory.begin.assert_not_called()

    def test_invalid_profile_uuid(self):
        c = generation()
        data = body(c)
        data["profile_id"] = "invalid"
        self.assertEqual(post(c, data).status_code, 422)
        c.factory.begin.assert_not_called()

    def test_extra_fields(self):
        for field in ("owner_id", "crop_code", "prediction_performed"):
            c = generation()
            data = body(c)
            data[field] = str(uuid4())
            self.assertEqual(post(c, data).status_code, 422)
            c.factory.begin.assert_not_called()

    def test_missing_field(self):
        for key in ("profile_id", "assessment_year", "generation_confirmed"):
            c = generation()
            data = body(c)
            del data[key]
            self.assertEqual(post(c, data).status_code, 422)
            c.service.create.assert_not_called()

    def test_invalid_boundary(self):
        for version in (None, 0, -1, "invalid"):
            c = generation()
            self.assertEqual(post(c, version=version).status_code, 422)
            c.factory.begin.assert_not_called()

    def test_future_year(self):
        c = generation()
        data = body(c)
        data["assessment_year"] = 2027
        self.assertEqual(post(c, data).status_code, 422)
        c.service.create.assert_not_called()

    def test_unauthenticated(self):
        c = generation()
        def reject():
            raise HTTPException(401, "Authentication required")
        c.app.dependency_overrides[api.require_farmer] = reject
        self.assertEqual(post(c).status_code, 401)
        c.factory.begin.assert_not_called()

    def test_unowned_field(self):
        c = generation()
        c.fields.get_owned.return_value = None
        self.assertEqual(post(c).status_code, 404)
        c.service.create.assert_not_called()

    def test_unknown_boundary(self):
        c = generation()
        c.boundaries.get_by_version.return_value = None
        self.assertEqual(post(c).status_code, 404)
        c.service.create.assert_not_called()

    def test_wrong_boundary(self):
        c = generation()
        c.boundaries.get_by_version.return_value.field_id = uuid4()
        self.assertEqual(post(c).status_code, 404)
        c.service.create.assert_not_called()

    def test_unknown_profile(self):
        c = generation()
        c.session.scalar.return_value = None
        self.assertEqual(post(c).status_code, 404)
        c.service.create.assert_not_called()

    def test_cross_profile(self):
        c = generation()
        data = body(c)
        data["profile_id"] = str(uuid4())
        self.assertEqual(post(c, data).status_code, 404)
        c.service.create.assert_not_called()

    def test_wrong_run_identity(self):
        for key, value in (("profile_id", uuid4()), ("service_code", "crop_reference_analysis"),
                           ("status", "failed")):
            c = generation()
            setattr(c.run, key, value)
            self.assertEqual(post(c).status_code, 409)
            self.assertIs(c.transaction.__exit__.call_args.args[0], HTTPException)

    def test_checksum_mismatch(self):
        c = generation()
        c.report["limitations"].append("tampered")
        self.assertEqual(post(c).status_code, 409)
        self.assertIs(c.transaction.__exit__.call_args.args[0], HTTPException)

    def test_reanalysis_mismatch(self):
        c = generation()
        c.report["limitations"].append("tampered")
        refresh(c)
        self.assertEqual(post(c).status_code, 409)

    def test_missing_result(self):
        c = generation()
        c.result_rows.clear()
        self.assertEqual(post(c).status_code, 409)

    def test_missing_evidence(self):
        c = generation()
        c.evidence_rows.pop()
        self.assertEqual(post(c).status_code, 409)

    def test_unsupported_claim(self):
        for flag in ("prediction_performed", "recommendation_generated",
                     "external_acquisition_performed", "climate_normal_assessed", "trend_assessed"):
            c = generation()
            c.report[flag] = True
            refresh(c)
            self.assertEqual(post(c).status_code, 409)

    def test_service_failure(self):
        c = generation()
        c.service.create.side_effect = ValueError("private internal detail")
        r = post(c)
        self.assertEqual(r.status_code, 409)
        self.assertNotIn("private internal detail", r.text)
        self.assertIs(c.transaction.__exit__.call_args.args[0], ValueError)

    def test_database_conflict(self):
        for code in ("40001", "40P01", "23505"):
            c = generation()
            original = Exception("private database detail")
            original.sqlstate = code
            c.service.create.side_effect = OperationalError("private statement", {}, original)
            r = post(c)
            self.assertEqual(r.status_code, 409)
            self.assertNotIn("private database detail", r.text)

    def test_commit_failure(self):
        c = generation()
        c.transaction.__exit__.side_effect = OperationalError(
            "private statement", {}, Exception("private error"))
        self.assertEqual(post(c).status_code, 503)

    def test_operations(self):
        c = generation()
        paths = c.app.openapi()["paths"]
        self.assertEqual(len(paths), 3)
        self.assertEqual(sorted(len(v) for v in paths.values()), [1, 1, 2])

    def test_global_registration(self):
        from app.main import app
        base = "/api/v1/farms/{farm_id}/fields/{field_id}/location/intelligence/decisions/climate-analysis/runs"
        paths = app.openapi()["paths"]
        self.assertEqual(set(paths[base]), {"get", "post"})
        self.assertEqual(set(paths[base + "/{run_id}"]), {"get"})
        self.assertEqual(set(paths[base + "/{run_id}/evidence"]), {"get"})
