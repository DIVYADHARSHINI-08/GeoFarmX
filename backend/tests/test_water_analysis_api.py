"""Read-only water report API regression with saved-report fixtures."""
from copy import deepcopy
from datetime import datetime, timezone
from types import SimpleNamespace as NS
from unittest import TestCase
from unittest.mock import MagicMock, patch
from uuid import UUID, uuid4

from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from app.api.v1 import water_analysis_intelligence as api
from app.services.geo_decision.water_analysis_persistence import (
    calculate_report_sha256, collect_evidence_roles, FLAGS,
)
from test_water_analysis_persistence import context as persistence_context


def context(empty=False, context_only=False):
    c = persistence_context(rainfall=not (empty or context_only),
                            soil=not (empty or context_only), watershed=not empty)
    profile = c.profile
    report = c.report
    rainfall_acquisition = uuid4()
    report["rainfall_source_provenance"]["sources"] = [] if empty or context_only else [{
        "acquisition_id": str(rainfall_acquisition), "model": "era5",
        "source_code": "open_meteo_era5_daily", "asset_sha256": "a"*64,
    }]
    roles, available = collect_evidence_roles(report)
    digest = calculate_report_sha256(report)
    run_id, result_id = uuid4(), uuid4()
    scope = {k: report[k] for k in (
        "profile_id","profile_version","field_boundary_id","boundary_version","assessment_year")}
    flags = {k: False for k in FLAGS}
    status = "available" if available else "insufficient_data"
    run = NS(
        id=run_id, profile_id=profile.id, service_code=api.SERVICE_CODE,
        status="succeeded", method_version=report["analysis_version"],
        started_at=profile.as_of, finished_at=profile.as_of,
        input_parameters=scope.copy(), feature_snapshot={
            **scope,"profile_cutoff":report["profile_cutoff"],
            "analysis_version":report["analysis_version"],
            "selected_batch_id":report["rainfall_source_provenance"]["selected_batch_id"],
            "context_reference_ids":deepcopy(report["context_reference_ids"]),
        },
        execution_metadata={
            "result_type":api.SERVICE_CODE,"report_sha256":digest,
            "decision_result_id":str(result_id),"analysis_status":report["analysis_status"],
            "evidence_count":len(roles),"context_reference_count":report["context_reference_count"],
            "result_status":status,**flags,
        })
    result = NS(
        id=result_id,profile_id=profile.id,analysis_run_id=run_id,
        crop_id=None,result_code=api.SERVICE_CODE,category="water",status=status,
        confidence_level="unknown",score=None,score_label=None,rank=None,valid_until=None,
        result_payload={"result_type":api.SERVICE_CODE,"report":report,"report_sha256":digest},
        explanation_details={
            "linked_observation_count":len(roles),"analysis_status":report["analysis_status"],
            "context_reference_count":report["context_reference_count"],
            "context_reference_ids":deepcopy(report["context_reference_ids"]),
            "descriptive_evidence_available":available,
        })
    static = {item["observation_id"]:(code,item)
              for name in ("soil","terrain")
              for code,item in report[name+"_context"]["indicators"].items()
              if item["status"]=="available"}
    evidence_rows = []
    for identity,(role,explanation) in sorted(roles.items(),key=lambda x:str(x[0])):
        link=NS(id=uuid4(),observation_id=identity,profile_id=profile.id,
                decision_result_id=result.id,evidence_role=role,explanation=explanation)
        if str(identity) in static:
            code,item=static[str(identity)]
            acq=NS(id=UUID(item["acquisition_id"]),field_boundary_id=profile.field_boundary_id,
                   source_code_snapshot=item["source_code"])
            obs=NS(id=identity,acquisition_id=acq.id,field_boundary_id=profile.field_boundary_id,
                   variable_code_snapshot=code,value_status="present",
                   quality_status=item["quality_status"],numeric_value=item["value"],
                   unit=item["unit"],temporal_kind="static",evidence_type=item["evidence_type"],
                   spatial_support=item["spatial_support"],processing_metadata={},
                   valid_from=None,valid_to=None)
        else:
            acq=NS(id=rainfall_acquisition,field_boundary_id=profile.field_boundary_id,
                   source_code_snapshot="open_meteo_era5_daily",payload_sha256="a"*64)
            obs=NS(id=identity,acquisition_id=acq.id,field_boundary_id=profile.field_boundary_id,
                   variable_code_snapshot="rain_sum",value_status="present",
                   quality_status="good",numeric_value=2.0,unit="mm",
                   temporal_kind="observation",evidence_type="reanalysis",spatial_support="grid_cell",
                   processing_metadata={"model":"era5","local_date":"2025-01-01",
                                        "climate_batch_id":report["rainfall_source_provenance"]["selected_batch_id"]},
                   valid_from=datetime(2025,1,1,tzinfo=timezone.utc),
                   valid_to=datetime(2025,1,2,tzinfo=timezone.utc))
        evidence_rows.append((link,obs,acq))
    run_rows=[(run,profile)]
    result_rows=[result]
    session=MagicMock()
    def execute(statement):
        response=MagicMock()
        if "decision_evidence" in str(statement):
            response.all.return_value=evidence_rows
        else:
            response.all.return_value=run_rows
            response.one_or_none.return_value=run_rows[0] if run_rows else None
        return response
    session.execute.side_effect=execute
    session.scalars.return_value.all.return_value=result_rows
    session.scalar.return_value=1
    app=FastAPI()
    app.include_router(api.router,prefix="/farms/{farm_id}/fields/{field_id}/location")
    app.dependency_overrides[api.get_profile_boundary]=lambda:profile.field_boundary_id
    app.dependency_overrides[api.get_auth_db]=lambda:session
    base=f"/farms/{uuid4()}/fields/{uuid4()}/location/intelligence/decisions/water-analysis/runs"
    return NS(app=app,client=TestClient(app),base=base,url=f"{base}/{run_id}",
              report=report,expected=deepcopy(report),session=session,run=run,
              result=result,profile=profile,evidence_rows=evidence_rows,
              run_rows=run_rows,result_rows=result_rows)


def refresh(c):
    digest=calculate_report_sha256(c.report)
    c.run.execution_metadata["report_sha256"]=digest
    c.result.result_payload["report_sha256"]=digest


def get(c,url=None,**kwargs):
    with patch.object(api,"analyze_saved_water",return_value=deepcopy(c.expected)):
        return c.client.get(url or c.url,**kwargs)


class TestWaterAnalysisAPI(TestCase):
    def test_history(self):
        c=context()
        r=get(c,c.base)
        self.assertEqual(r.status_code,200,r.text)
        self.assertEqual(r.json()["items"][0]["evidence_count"],366)
        self.assertEqual(r.json()["items"][0]["context_reference_count"],2)
        self.assertNotIn("report",r.json()["items"][0])

    def test_profile_filter(self):
        c=context()
        self.assertEqual(get(c,c.base,params={"profile_id":str(c.profile.id)}).status_code,200)

    def test_unknown_profile(self):
        c=context()
        c.session.scalar.return_value=None
        self.assertEqual(get(c,c.base,params={"profile_id":str(uuid4())}).status_code,404)

    def test_detail(self):
        c=context()
        r=get(c)
        self.assertEqual(r.status_code,200,r.text)
        self.assertEqual(r.json()["report"],c.report)
        self.assertEqual(r.json()["rainfall_status"],"complete")
        self.assertIn("no-store",r.headers["cache-control"])
        for key in ("feature_snapshot","execution_metadata","input_parameters"):
            self.assertNotIn(key,r.json())

    def test_paginated_evidence(self):
        c=context()
        r=get(c,c.url+"/evidence",params={"limit":5,"offset":3})
        self.assertEqual(r.status_code,200,r.text)
        self.assertEqual(r.json()["total"],366)
        self.assertEqual(len(r.json()["items"]),5)
        self.assertNotIn("processing_metadata",r.json()["items"][0])

    def test_static_evidence_without_daily_metadata(self):
        c=context()
        index=next(i for i,(_,o,_) in enumerate(c.evidence_rows) if o.temporal_kind=="static")
        r=get(c,c.url+"/evidence",params={"limit":1,"offset":index})
        self.assertEqual(r.status_code,200,r.text)
        item=r.json()["items"][0]
        self.assertEqual(item["evidence_role"],"contextual")
        self.assertIsNone(item["model"])
        self.assertIsNone(item["local_date"])

    def test_context_only_preserved_without_observation_links(self):
        c=context(context_only=True)
        r=get(c)
        self.assertEqual(r.status_code,200,r.text)
        self.assertEqual(r.json()["result_status"],"available")
        self.assertEqual(r.json()["context_reference_count"],2)
        self.assertEqual(r.json()["report"]["rainfall"]["analysis_status"],"insufficient_data")
        r=get(c,c.url+"/evidence")
        self.assertEqual(r.status_code,200,r.text)
        self.assertEqual(r.json()["total"],0)

    def test_empty_report(self):
        c=context(empty=True)
        r=get(c)
        self.assertEqual(r.status_code,200,r.text)
        self.assertEqual(r.json()["result_status"],"insufficient_data")

    def test_checksum(self):
        c=context()
        c.report["limitations"].append("changed")
        self.assertEqual(get(c).status_code,409)

    def test_recalculation_even_with_new_hash(self):
        c=context()
        c.report["limitations"].append("changed")
        refresh(c)
        self.assertEqual(get(c).status_code,409)

    def test_context_count_mismatch(self):
        c=context()
        c.run.execution_metadata["context_reference_count"]=0
        self.assertEqual(get(c).status_code,409)

    def test_missing_context_reference(self):
        c=context()
        c.profile.environmental_summary["hydrology"]["context_references"].pop()
        self.assertEqual(get(c).status_code,409)

    def test_score_rank(self):
        for attr in ("score","rank"):
            c=context()
            setattr(c.result,attr,1)
            self.assertEqual(get(c).status_code,409)

    def test_claims(self):
        for flag in FLAGS:
            c=context()
            c.run.execution_metadata[flag]=True
            self.assertEqual(get(c).status_code,409)

    def test_report_claim(self):
        c=context()
        c.report["irrigation_requirement_assessed"]=True
        refresh(c)
        self.assertEqual(get(c).status_code,409)

    def test_boundary_scope(self):
        c=context()
        c.app.dependency_overrides[api.get_profile_boundary]=lambda:uuid4()
        self.assertEqual(get(c).status_code,404)

    def test_wrong_service(self):
        c=context()
        c.run.service_code="climate_reference_analysis"
        self.assertEqual(get(c).status_code,404)

    def test_unknown_run(self):
        c=context()
        c.run_rows.clear()
        self.assertEqual(get(c).status_code,404)

    def test_missing_result(self):
        c=context()
        c.result_rows.clear()
        self.assertEqual(get(c).status_code,409)

    def test_missing_evidence(self):
        c=context()
        c.evidence_rows.pop()
        self.assertEqual(get(c).status_code,409)

    def test_evidence_role(self):
        c=context()
        c.evidence_rows[0][0].evidence_role="limiting"
        self.assertEqual(get(c).status_code,409)

    def test_evidence_scope(self):
        c=context()
        c.evidence_rows[0][1].field_boundary_id=uuid4()
        self.assertEqual(get(c).status_code,409)

    def test_evidence_source(self):
        c=context()
        c.evidence_rows[0][2].source_code_snapshot="unknown"
        self.assertEqual(get(c).status_code,409)

    def test_static_evidence_value(self):
        c=context()
        static=next(o for _,o,_ in c.evidence_rows if o.temporal_kind=="static")
        static.numeric_value+=1
        self.assertEqual(get(c).status_code,409)

    def test_pagination_validation(self):
        c=context()
        for url in (c.base,c.url+"/evidence"):
            for params in ({"limit":0},{"limit":101},{"offset":-1}):
                self.assertEqual(get(c,url,params=params).status_code,422)

    def test_authorization(self):
        for code in (401,404):
            c=context()
            def reject():
                raise HTTPException(code,"Rejected")
            c.app.dependency_overrides[api.get_profile_boundary]=reject
            self.assertEqual(get(c).status_code,code)

    def test_read_only(self):
        c=context()
        self.assertEqual(get(c).status_code,200)
        for method in ("add","add_all","delete","flush","commit"):
            getattr(c.session,method).assert_not_called()

    def test_three_get_routes(self):
        c=context()
        paths=c.app.openapi()["paths"]
        self.assertEqual(len(paths),3)
        self.assertTrue(all(set(operations)=={"get"} for operations in paths.values()))

    def test_global_registration(self):
        from app.main import app
        base="/api/v1/farms/{farm_id}/fields/{field_id}/location/intelligence/decisions/water-analysis/runs"
        paths=app.openapi()["paths"]
        self.assertIn("get",paths[base])
        self.assertEqual(set(paths[base+"/{run_id}"]),{"get"})
        self.assertEqual(set(paths[base+"/{run_id}/evidence"]),{"get"})
