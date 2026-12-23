"""Water persistence and observation/dataset reference separation."""
from datetime import date, datetime, timezone
from types import SimpleNamespace as NS
from unittest import TestCase
from unittest.mock import MagicMock, patch
from uuid import UUID, uuid4

from app.services.geo_decision import water_analysis_persistence as p
from app.services.geo_decision.water_analysis import analyze_rainfall_distribution
from app.services.geo_decision.water_profile_adapter import consolidate_water_context
from test_water_analysis import data
from test_water_profile_adapter import section, watershed_fixture, static_fixture


def context(*, rainfall=True, short=False, watershed=True, soil=True):
    dates, rows = data(start=date(2025,7,1), end=date(2025,7,2)) if short else (
        data() if rainfall else ([],[]))
    rain = analyze_rainfall_distribution(2025, dates, rows)
    soil_section,raw=static_fixture()
    # Fixture rainfall uses sequential UUIDs; assign static UUID outside them.
    raw.id=uuid4()
    soil_section.observations[0].observation_id=raw.id
    soil_section.data["indicators"]["clay"]["observation_id"]=str(raw.id)
    hydrology=watershed_fixture() if watershed else section("hydrology")
    # Fixture dataset UUIDs overlap sequential rainfall IDs; create disjoint UUIDs.
    if watershed:
        for ref, ds, level in zip(hydrology.context_references,
                                  hydrology.data["dataset_provenance"],
                                  hydrology.data["levels"]):
            ref.reference_id=uuid4()
            ds["dataset_id"]=str(ref.reference_id)
            level["basins"][0]["dataset_id"]=str(ref.reference_id)
    draft=NS(section_map=lambda:{"soil":soil_section if soil else section("soil"),
                                 "terrain":section("terrain"),"hydrology":hydrology})
    report=consolidate_water_context(draft,rain,lambda _:raw)
    session=MagicMock()
    session.in_transaction.return_value=True
    session.new=set()
    session.dirty=set()
    session.deleted=set()
    profile=NS(id=uuid4(),version=3,field_boundary_id=uuid4(),
               as_of=datetime(2026,1,2,tzinfo=timezone.utc),
               environmental_summary={"hydrology":{"context_references":[vars(x) | {
                   "reference_id":str(x.reference_id)} for x in hydrology.context_references]}})
    session.scalar.return_value=profile
    session.execute.side_effect=[NS(scalar_one=lambda:"repeatable read"),
                                 NS(scalar_one=lambda:"off")]
    report.update(profile_id=str(profile.id),profile_version=3,
                  field_boundary_id=str(profile.field_boundary_id),boundary_version=1,
                  profile_cutoff=profile.as_of.isoformat(),
                  rainfall_source_provenance={"selected_batch_id":str(uuid4())})
    session.scalars.return_value.all.return_value=[UUID(i) for i in report["observation_ids"]]
    added=[]
    def add(record):
        record.id=uuid4()
        if isinstance(record,p.AnalysisRun):
            record.created_at=datetime.now(timezone.utc)
        added.append(record)
    session.add.side_effect=add
    args=dict(owner_id=uuid4(),farm_id=uuid4(),field_id=uuid4(),
              boundary_version=1,year=2025,profile_id=profile.id)
    return NS(report=report,session=session,profile=profile,added=added,args=args)


def create(c):
    with patch.object(p,"analyze_saved_water",return_value=c.report):
        return p.WaterAnalysisPersistenceService(c.session).create(**c.args)


class TestWaterPersistence(TestCase):
    def test_complete_context(self):
        c=context()
        run=create(c)
        result=c.added[1]
        self.assertEqual(run.status,"succeeded")
        self.assertEqual(result.category,"water")
        self.assertEqual(result.status,"available")
        self.assertIsNone(result.score)
        self.assertIsNone(result.rank)
        self.assertEqual(run.execution_metadata["evidence_count"],366)
        self.assertEqual(run.execution_metadata["context_reference_count"],2)
        links=c.session.add_all.call_args.args[0]
        self.assertEqual(len(links),366)
        self.assertEqual(sum(x.evidence_role=="supporting" for x in links),365)
        self.assertEqual(sum(x.evidence_role=="contextual" for x in links),1)
        self.assertTrue(all(x.profile_id==c.profile.id for x in links))
        self.assertEqual(result.result_payload["report_sha256"],p.calculate_report_sha256(c.report))

    def test_context_only_has_available_descriptive_result(self):
        c=context(rainfall=False,soil=False)
        run=create(c)
        self.assertEqual(c.added[1].status,"available")
        self.assertEqual(run.execution_metadata["evidence_count"],0)
        self.assertEqual(run.execution_metadata["context_reference_count"],2)
        self.assertEqual(c.session.add_all.call_args.args[0],[])
        c.session.scalars.assert_not_called()

    def test_empty(self):
        c=context(rainfall=False,soil=False,watershed=False)
        run=create(c)
        self.assertEqual(c.added[1].status,"insufficient_data")
        self.assertEqual(run.execution_metadata["analysis_status"],"insufficient_data")

    def test_incomplete_rainfall_only_limiting(self):
        c=context(short=True,soil=False,watershed=False)
        create(c)
        self.assertEqual(c.added[1].status,"insufficient_data")
        self.assertTrue(all(x.evidence_role=="limiting" for x in c.session.add_all.call_args.args[0]))

    def test_owner_scope(self):
        c=context()
        create(c)
        values=list(c.session.scalar.call_args.args[0].compile().params.values())
        for key in ("owner_id","farm_id","field_id","profile_id"):
            self.assertIn(c.args[key],values)

    def test_missing_profile(self):
        c=context()
        c.session.scalar.return_value=None
        with self.assertRaises(p.WaterAnalysisPersistenceError):
            create(c)
        c.session.add.assert_not_called()

    def test_transaction_required(self):
        c=context()
        c.session.in_transaction.return_value=False
        with self.assertRaises(p.WaterAnalysisPersistenceError):
            create(c)

    def test_isolation_required(self):
        c=context()
        c.session.execute.side_effect=[NS(scalar_one=lambda:"read committed")]
        with self.assertRaises(p.WaterAnalysisPersistenceError):
            create(c)

    def test_write_required(self):
        c=context()
        c.session.execute.side_effect=[NS(scalar_one=lambda:"repeatable read"),
                                       NS(scalar_one=lambda:"on")]
        with self.assertRaises(p.WaterAnalysisPersistenceError):
            create(c)

    def test_pending_changes(self):
        c=context()
        c.session.dirty={object()}
        with self.assertRaises(p.WaterAnalysisPersistenceError):
            create(c)

    def test_identity(self):
        for key,value in (("profile_id",str(uuid4())),("profile_version",99),
                          ("boundary_version",2),("assessment_year",2024),
                          ("profile_cutoff","wrong")):
            with self.subTest(key=key):
                c=context()
                c.report[key]=value
                with self.assertRaises(p.WaterAnalysisPersistenceError):
                    create(c)

    def test_claims(self):
        for flag in p.FLAGS:
            with self.subTest(flag=flag):
                c=context()
                c.report[flag]=True
                with self.assertRaises(p.WaterAnalysisPersistenceError):
                    create(c)

    def test_nested_claim_rejected(self):
        c=context()
        c.report["rainfall"]["recommendation_generated"]=True
        with self.assertRaises(p.WaterAnalysisPersistenceError):
            create(c)

    def test_unlinked_observation(self):
        c=context()
        c.session.scalars.return_value.all.return_value.pop()
        with self.assertRaises(p.WaterAnalysisPersistenceError):
            create(c)

    def test_unlinked_context(self):
        c=context()
        c.profile.environmental_summary["hydrology"]["context_references"].pop()
        with self.assertRaises(p.WaterAnalysisPersistenceError):
            create(c)

    def test_context_checksum(self):
        c=context()
        c.report["watershed_context"]["dataset_provenance"][0]["archive_sha256"]="b"*64
        with self.assertRaises(p.WaterAnalysisPersistenceError):
            create(c)

    def test_duplicate_evidence(self):
        c=context()
        c.report["observation_ids"].append(c.report["observation_ids"][0])
        with self.assertRaises(p.WaterAnalysisPersistenceError):
            create(c)

    def test_incomplete_value_rejected(self):
        c=context()
        c.report["rainfall"]["seasonal"][0]["total_rainfall_mm"]=0
        with self.assertRaises(p.WaterAnalysisPersistenceError):
            create(c)

    def test_invalid_rainy_day_statistics(self):
        c=context()
        c.report["rainfall"]["annual"]["rainy_days"]=1
        with self.assertRaises(p.WaterAnalysisPersistenceError):
            create(c)

    def test_invalid_concentration(self):
        c=context()
        c.report["rainfall"]["rainfall_concentration"]["wettest_month"]="2026-10"
        with self.assertRaises(p.WaterAnalysisPersistenceError):
            create(c)

    def test_context_ids_are_not_observation_links(self):
        c=context()
        create(c)
        links={str(x.observation_id) for x in c.session.add_all.call_args.args[0]}
        self.assertTrue(links.isdisjoint(c.report["context_reference_ids"]))

    def test_hash_changes(self):
        c=context()
        first=p.calculate_report_sha256(c.report)
        c.report["limitations"].append("Additional limitation.")
        self.assertNotEqual(first,p.calculate_report_sha256(c.report))

    def test_savepoint_no_commit(self):
        c=context()
        create(c)
        c.session.begin_nested.assert_called_once()
        c.session.commit.assert_not_called()
        c.session.rollback.assert_not_called()

    def test_savepoint_failure(self):
        c=context()
        c.report["drought_assessed"]=True
        with self.assertRaises(p.WaterAnalysisPersistenceError):
            create(c)
        self.assertIs(c.session.begin_nested.return_value.__exit__.call_args.args[0],
                      p.WaterAnalysisPersistenceError)
