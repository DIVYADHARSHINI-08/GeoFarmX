"""Climate report persistence tests using mocked transaction and real report engine."""
from datetime import date, datetime, timezone
from types import SimpleNamespace as NS
from unittest import TestCase
from unittest.mock import MagicMock, patch
from uuid import UUID, uuid4

from app.services.geo_decision import climate_analysis_persistence as p
from app.services.geo_decision.climate_analysis import summarize_climate_with_seasons
from test_climate_analysis import dataset


def report_for(start=None, end=None, no_data=False):
    dates, rows = ([], []) if no_data else dataset(start=start, end=end)
    return summarize_climate_with_seasons(2025, dates, rows)


def context(report=None):
    report = report if report is not None else report_for()
    session = MagicMock()
    session.in_transaction.return_value = True
    session.new = set()
    session.dirty = set()
    session.deleted = set()
    profile = NS(id=uuid4(), version=3, field_boundary_id=uuid4(),
                 as_of=datetime(2026, 1, 2, tzinfo=timezone.utc))
    session.scalar.return_value = profile
    session.execute.side_effect = [NS(scalar_one=lambda: "repeatable read"),
                                   NS(scalar_one=lambda: "off")]
    report.update({
        "profile_id": str(profile.id), "profile_version": profile.version,
        "field_boundary_id": str(profile.field_boundary_id), "boundary_version": 1,
        "profile_cutoff": profile.as_of.isoformat(),
        "source_provenance": {"selected_batch_id": str(uuid4())},
    })
    session.scalars.return_value.all.return_value = [UUID(i) for i in report["observation_ids"]]
    added = []

    def add(record):
        record.id = uuid4()
        if isinstance(record, p.AnalysisRun):
            record.created_at = datetime.now(timezone.utc)
        added.append(record)

    session.add.side_effect = add
    arguments = dict(owner_id=uuid4(), farm_id=uuid4(), field_id=uuid4(),
                     boundary_version=1, year=2025, profile_id=profile.id)
    return NS(session=session, profile=profile, report=report, added=added, arguments=arguments)


def create(c):
    with patch.object(p, "analyze_saved_climate_with_seasons", return_value=c.report):
        return p.ClimateAnalysisPersistenceService(c.session).create(**c.arguments)


class TestClimatePersistence(TestCase):
    def test_complete_report(self):
        c = context()
        run = create(c)
        result = c.added[1]
        self.assertEqual(run.service_code, p.SERVICE_CODE)
        self.assertEqual(run.status, "succeeded")
        self.assertEqual(result.status, "available")
        self.assertEqual(result.category, "climate")
        self.assertIsNone(result.crop_id)
        self.assertIsNone(result.score)
        self.assertIsNone(result.rank)
        self.assertEqual(run.execution_metadata["evidence_count"], 2555)
        links = c.session.add_all.call_args.args[0]
        self.assertEqual(len(links), 2555)
        self.assertEqual(len({link.observation_id for link in links}), 2555)
        self.assertTrue(all(link.evidence_role == "supporting" for link in links))
        self.assertTrue(all(link.profile_id == c.profile.id for link in links))
        self.assertEqual(result.result_payload["report_sha256"], p.calculate_report_sha256(c.report))
        self.assertEqual(run.execution_metadata["report_sha256"], p.calculate_report_sha256(c.report))

    def test_empty_report(self):
        c = context(report_for(no_data=True))
        run = create(c)
        self.assertEqual(run.status, "succeeded")
        self.assertEqual(c.added[1].status, "insufficient_data")
        self.assertEqual(run.execution_metadata["evidence_count"], 0)
        self.assertEqual(c.session.add_all.call_args.args[0], [])
        c.session.scalars.assert_not_called()

    def test_partial_with_complete_month(self):
        c = context(report_for(date(2025, 7, 1), date(2025, 7, 31)))
        create(c)
        self.assertEqual(c.added[1].status, "available")
        self.assertEqual(c.report["analysis_status"], "partial")

    def test_partial_only_withheld(self):
        c = context(report_for(date(2025, 7, 1), date(2025, 7, 2)))
        create(c)
        self.assertEqual(c.added[1].status, "insufficient_data")
        self.assertTrue(all(link.evidence_role == "limiting"
                            for link in c.session.add_all.call_args.args[0]))

    def test_cross_year_links(self):
        c = context(report_for(date(2024, 12, 1), date(2025, 2, 28)))
        run = create(c)
        self.assertEqual(run.execution_metadata["evidence_count"], 630)
        self.assertEqual(c.report["annual_observation_count"], 413)

    def test_owner_scope(self):
        c = context()
        create(c)
        query = c.session.scalar.call_args.args[0]
        values = list(query.compile().params.values())
        for key in ("owner_id", "farm_id", "field_id", "profile_id"):
            self.assertIn(c.arguments[key], values)

    def test_missing_profile(self):
        c = context()
        c.session.scalar.return_value = None
        with self.assertRaises(p.ClimateAnalysisPersistenceError):
            create(c)
        c.session.add.assert_not_called()

    def test_no_transaction(self):
        c = context()
        c.session.in_transaction.return_value = False
        with self.assertRaises(p.ClimateAnalysisPersistenceError):
            create(c)
        c.session.add.assert_not_called()

    def test_bad_isolation(self):
        c = context()
        c.session.execute.side_effect = [NS(scalar_one=lambda: "read committed")]
        with self.assertRaises(p.ClimateAnalysisPersistenceError):
            create(c)

    def test_read_only(self):
        c = context()
        c.session.execute.side_effect = [NS(scalar_one=lambda: "repeatable read"),
                                         NS(scalar_one=lambda: "on")]
        with self.assertRaises(p.ClimateAnalysisPersistenceError):
            create(c)

    def test_pending_changes(self):
        c = context()
        c.session.dirty = {object()}
        with self.assertRaises(p.ClimateAnalysisPersistenceError):
            create(c)

    def test_invalid_boundary(self):
        c = context()
        c.arguments["boundary_version"] = True
        with self.assertRaises(p.ClimateAnalysisPersistenceError):
            create(c)

    def test_report_identity_mismatch(self):
        for key, value in (("profile_id", str(uuid4())), ("profile_version", 4),
                           ("boundary_version", 2), ("assessment_year", 2024),
                           ("profile_cutoff", "wrong")):
            with self.subTest(key=key):
                c = context()
                c.report[key] = value
                with self.assertRaises(p.ClimateAnalysisPersistenceError):
                    create(c)

    def test_unsupported_claim(self):
        for flag in ("prediction_performed", "recommendation_generated",
                     "external_acquisition_performed", "climate_normal_assessed", "trend_assessed"):
            with self.subTest(flag=flag):
                c = context()
                c.report[flag] = True
                with self.assertRaises(p.ClimateAnalysisPersistenceError):
                    create(c)

    def test_duplicate_top_level_evidence(self):
        c = context()
        c.report["observation_ids"].append(c.report["observation_ids"][0])
        with self.assertRaises(p.ClimateAnalysisPersistenceError):
            create(c)

    def test_unlinked_evidence(self):
        c = context()
        c.session.scalars.return_value.all.return_value.pop()
        with self.assertRaises(p.ClimateAnalysisPersistenceError):
            create(c)

    def test_missing_metric(self):
        c = context()
        del c.report["annual"]["metrics"]["rainy_days"]
        with self.assertRaises(p.ClimateAnalysisPersistenceError):
            create(c)

    def test_incomplete_value_rejected(self):
        c = context()
        c.report["seasonal"][0]["metrics"]["total_rainfall_mm"]["value"] = 10
        with self.assertRaises(p.ClimateAnalysisPersistenceError):
            create(c)

    def test_invalid_season_summary(self):
        c = context()
        c.report["seasonal_summary"]["complete_periods"] = 5
        with self.assertRaises(p.ClimateAnalysisPersistenceError):
            create(c)

    def test_shared_metric_ids_must_match(self):
        c = context()
        metric = c.report["annual"]["metrics"]["rainy_days"]
        metric["observation_ids"][0] = str(uuid4())
        with self.assertRaises(p.ClimateAnalysisPersistenceError):
            create(c)

    def test_no_commit_and_savepoint(self):
        c = context()
        create(c)
        c.session.begin_nested.assert_called_once()
        c.session.commit.assert_not_called()
        c.session.rollback.assert_not_called()

    def test_failed_analysis_uses_savepoint(self):
        c = context()
        c.report["prediction_performed"] = True
        with self.assertRaises(p.ClimateAnalysisPersistenceError):
            create(c)
        exit_args = c.session.begin_nested.return_value.__exit__.call_args.args
        self.assertIs(exit_args[0], p.ClimateAnalysisPersistenceError)
        c.session.commit.assert_not_called()

    def test_hash_detects_change(self):
        c = context()
        digest = p.calculate_report_sha256(c.report)
        c.report["limitations"].append("new limitation")
        self.assertNotEqual(p.calculate_report_sha256(c.report), digest)
