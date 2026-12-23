"""Authenticated climate analytical history, detail and evidence API regression."""
from copy import deepcopy
from types import SimpleNamespace as NS
from unittest import TestCase
from unittest.mock import MagicMock, patch
from uuid import uuid4

from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from app.api.v1 import climate_analysis_intelligence as api
from app.services.geo_decision import climate_profile_adapter as adapter
from app.services.geo_decision.climate_analysis_persistence import (
    calculate_report_sha256, collect_evidence_roles,
)
from test_climate_profile_adapter import fixture


def context(empty=False):
    c = fixture()
    if empty:
        c.section.observations.clear()
    with patch.object(adapter, "restore_saved_profile", return_value=c.draft):
        report = adapter.analyze_saved_climate_with_seasons(c.session, c.stored, 2025)
    profile = c.stored
    profile.field_boundary_id = c.draft.identity.field_boundary_id
    profile.as_of = c.draft.as_of
    roles, available = collect_evidence_roles(report)
    digest = calculate_report_sha256(report)
    run_id, result_id = uuid4(), uuid4()
    scope = {k: report[k] for k in (
        "profile_id", "profile_version", "field_boundary_id", "boundary_version", "assessment_year")}
    flags = {k: False for k in (
        "prediction_performed", "recommendation_generated", "external_acquisition_performed",
        "climate_normal_assessed", "trend_assessed")}
    status = "available" if available else "insufficient_data"
    run = NS(
        id=run_id, profile_id=profile.id, service_code=api.SERVICE_CODE,
        status="succeeded", method_version=report["analysis_version"],
        started_at=profile.as_of, finished_at=profile.as_of,
        input_parameters=scope.copy(), feature_snapshot={
            **scope, "profile_cutoff": report["profile_cutoff"],
            "analysis_version": report["analysis_version"],
            "selected_batch_id": report["source_provenance"]["selected_batch_id"]},
        execution_metadata={
            "result_type": api.SERVICE_CODE, "report_sha256": digest,
            "decision_result_id": str(result_id), "analysis_status": report["analysis_status"],
            "evidence_count": len(roles), "result_status": status, **flags,
        },
    )
    result = NS(
        id=result_id, profile_id=profile.id, analysis_run_id=run_id,
        crop_id=None, result_code=api.SERVICE_CODE, category="climate", status=status,
        confidence_level="unknown", score=None, score_label=None, rank=None, valid_until=None,
        result_payload={"result_type": api.SERVICE_CODE, "report": report, "report_sha256": digest},
        explanation_details={
            "linked_observation_count": len(roles),
            "annual_analysis_status": report["analysis_status"],
            "seasonal_summary": report["seasonal_summary"].copy(),
            "released_metric_available": available,
        },
    )
    acquisitions = {a.id: a for a in c.acquisitions}
    evidence_rows = []
    for o in c.observations:
        if o.id in roles:
            role, explanation = roles[o.id]
            link = NS(id=uuid4(), observation_id=o.id, profile_id=profile.id,
                      evidence_role=role, explanation=explanation)
            evidence_rows.append((link, o, acquisitions[o.acquisition_id]))
    run_rows = [(run, profile)]
    result_rows = [result]
    session = MagicMock()
    def execute(statement):
        r = MagicMock()
        if "decision_evidence" in str(statement):
            r.all.return_value = evidence_rows
        else:
            r.all.return_value = run_rows
            r.one_or_none.return_value = run_rows[0] if run_rows else None
        return r
    session.execute.side_effect = execute
    session.scalars.return_value.all.return_value = result_rows
    session.scalar.return_value = 1
    app = FastAPI()
    app.include_router(api.router, prefix="/farms/{farm_id}/fields/{field_id}/location")
    app.dependency_overrides[api.get_profile_boundary] = lambda: profile.field_boundary_id
    app.dependency_overrides[api.get_auth_db] = lambda: session
    base = f"/farms/{uuid4()}/fields/{uuid4()}/location/intelligence/decisions/climate-analysis/runs"
    return NS(app=app, client=TestClient(app), base=base, url=f"{base}/{run_id}",
              session=session, report=report, expected=deepcopy(report),
              run=run, result=result, profile=profile, run_rows=run_rows,
              result_rows=result_rows, evidence_rows=evidence_rows)


def refresh(c):
    digest = calculate_report_sha256(c.report)
    c.run.execution_metadata["report_sha256"] = digest
    c.result.result_payload["report_sha256"] = digest


def get(c, url=None, **kwargs):
    with patch.object(api, "analyze_saved_climate_with_seasons", return_value=deepcopy(c.expected)):
        return c.client.get(url or c.url, **kwargs)


class TestClimateAnalysisAPI(TestCase):
    def test_history(self):
        c = context()
        r = get(c, c.base)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["total"], 1)
        self.assertEqual(r.json()["items"][0]["evidence_count"], 14)
        self.assertNotIn("report", r.json()["items"][0])

    def test_profile_filter(self):
        c = context()
        r = get(c, c.base, params={"profile_id": str(c.profile.id)})
        self.assertEqual(r.status_code, 200)

    def test_unknown_profile(self):
        c = context()
        c.session.scalar.return_value = None
        self.assertEqual(get(c, c.base, params={"profile_id": str(uuid4())}).status_code, 404)

    def test_detail(self):
        c = context()
        r = get(c)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["report"], c.report)
        self.assertEqual(len(r.json()["report"]["seasonal"]), 5)
        self.assertIn("no-store", r.headers["cache-control"])
        for key in ("feature_snapshot", "execution_metadata", "input_parameters"):
            self.assertNotIn(key, r.json())

    def test_evidence(self):
        c = context()
        r = get(c, c.url + "/evidence", params={"limit": 5, "offset": 3})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["total"], 14)
        self.assertEqual(len(r.json()["items"]), 5)
        self.assertEqual(r.json()["items"][0]["evidence_type"], "reanalysis")
        self.assertEqual(r.json()["items"][0]["evidence_role"], "limiting")
        self.assertNotIn("processing_metadata", r.json()["items"][0])

    def test_empty_report(self):
        c = context(empty=True)
        self.assertEqual(get(c).status_code, 200)
        r = get(c, c.url + "/evidence")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["items"], [])
        self.assertEqual(r.json()["total"], 0)

    def test_checksum(self):
        c = context()
        c.report["limitations"].append("tampered")
        self.assertEqual(get(c).status_code, 409)

    def test_recalculation_disagreement_even_with_new_hash(self):
        c = context()
        c.report["limitations"].append("tampered")
        refresh(c)
        self.assertEqual(get(c).status_code, 409)

    def test_score_or_rank(self):
        for attr in ("score", "rank"):
            c = context()
            setattr(c.result, attr, 1)
            self.assertEqual(get(c).status_code, 409)

    def test_metadata_flags(self):
        for flag in ("prediction_performed", "recommendation_generated",
                     "external_acquisition_performed", "climate_normal_assessed", "trend_assessed"):
            c = context()
            c.run.execution_metadata[flag] = True
            self.assertEqual(get(c).status_code, 409)

    def test_report_flags(self):
        c = context()
        c.report["prediction_performed"] = True
        refresh(c)
        self.assertEqual(get(c).status_code, 409)

    def test_profile_identity(self):
        c = context()
        c.report["profile_id"] = str(uuid4())
        refresh(c)
        self.assertEqual(get(c).status_code, 409)

    def test_boundary_scope(self):
        c = context()
        c.app.dependency_overrides[api.get_profile_boundary] = lambda: uuid4()
        self.assertEqual(get(c).status_code, 404)

    def test_wrong_service(self):
        c = context()
        c.run.service_code = "crop_reference_analysis"
        self.assertEqual(get(c).status_code, 404)

    def test_unknown_run(self):
        c = context()
        c.run_rows.clear()
        self.assertEqual(get(c).status_code, 404)

    def test_missing_result(self):
        c = context()
        c.result_rows.clear()
        self.assertEqual(get(c).status_code, 409)

    def test_missing_evidence(self):
        c = context()
        c.evidence_rows.pop()
        self.assertEqual(get(c, c.url + "/evidence").status_code, 409)

    def test_evidence_role(self):
        c = context()
        c.evidence_rows[0][0].evidence_role = "supporting"
        self.assertEqual(get(c).status_code, 409)

    def test_evidence_source(self):
        c = context()
        c.evidence_rows[0][2].source_code_snapshot = "unknown"
        self.assertEqual(get(c).status_code, 409)

    def test_evidence_digest(self):
        c = context()
        c.evidence_rows[0][2].payload_sha256 = "f" * 64
        self.assertEqual(get(c).status_code, 409)

    def test_invalid_pagination(self):
        c = context()
        for url in (c.base, c.url + "/evidence"):
            for params in ({"limit": 0}, {"limit": 101}, {"offset": -1}):
                self.assertEqual(get(c, url, params=params).status_code, 422)

    def test_authorization(self):
        for code in (401, 404):
            c = context()
            def reject():
                raise HTTPException(code, "Rejected")
            c.app.dependency_overrides[api.get_profile_boundary] = reject
            self.assertEqual(get(c).status_code, code)

    def test_read_only(self):
        c = context()
        self.assertEqual(get(c).status_code, 200)
        for method in ("add", "add_all", "delete", "flush", "commit"):
            getattr(c.session, method).assert_not_called()

    def test_three_get_operations(self):
        c = context()
        paths = c.app.openapi()["paths"]
        self.assertEqual(len(paths), 3)
        self.assertTrue(all(set(operations) == {"get"} for operations in paths.values()))

    def test_global_router_registration(self):
        from app.main import app
        base = "/api/v1/farms/{farm_id}/fields/{field_id}/location/intelligence/decisions/climate-analysis/runs"
        paths = app.openapi()["paths"]
        self.assertEqual(set(paths[base]), {"get", "post"})
        self.assertEqual(set(paths[base + "/{run_id}"]), {"get"})
        self.assertEqual(set(paths[base + "/{run_id}/evidence"]), {"get"})
