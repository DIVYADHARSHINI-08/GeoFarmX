"""Saved-climate adapter tests; no database or provider calls."""
from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace as NS
from unittest import TestCase
from unittest.mock import MagicMock, patch
from uuid import uuid4

from app.services.geo_decision import climate_profile_adapter as adapter
from app.services.geo_decision.climate_analysis import ClimateAnalysisError


def fixture(days=2):
    boundary_id, batch_id = uuid4(), str(uuid4())
    identity = NS(field_boundary_id=boundary_id, boundary_version=1,
                  geometry_sha256="a" * 64)
    cutoff = datetime(2026, 1, 2, tzinfo=timezone.utc)
    created = cutoff - timedelta(hours=1)
    start = date(2025, 1, 1)
    end = start + timedelta(days=days-1)
    zone = "Asia/Kolkata"
    acquisitions, observations, references, provenance = [], [], [], []
    model_provenance = {}
    for model, config in adapter.MODEL_CONFIGURATIONS.items():
        source = adapter.MODEL_SOURCES[model]
        asset_digest = "b" * 64 if model == "era5" else "c" * 64
        original_digest = "d" * 64 if model == "era5" else "e" * 64
        acquisition = NS(
            id=uuid4(), source_id=uuid4(), field_boundary_id=boundary_id,
            source_code_snapshot=source, provider_snapshot="Open-Meteo",
            dataset_version_snapshot="historical_v1",
            license_identifier_snapshot="CC-BY-4.0",
            attribution_snapshot="Source attribution",
            payload_sha256=asset_digest, status="succeeded",
            finished_at=created,
            requested_start_at=adapter.daily_interval(start, zone)[0],
            requested_end_at=adapter.daily_interval(end, zone)[1],
            request_parameters={
                "model": model, "climate_batch_id": batch_id,
                "start_date": start.isoformat(), "end_date": end.isoformat(),
                "timezone": zone, "boundary_id": str(boundary_id),
                "boundary_version": 1, "geometry_sha256": identity.geometry_sha256,
                "coordinate_sharing_confirmed": True,
                "date_interval_semantics": "start_inclusive_end_exclusive",
                "variables": list(config["variables"]),
                "adapter_version": adapter.ADAPTER_VERSION,
            },
        )
        acquisitions.append(acquisition)
        provenance.append({
            "acquisition_id": str(acquisition.id), "source_code": source,
            "provider": acquisition.provider_snapshot,
            "dataset_version": acquisition.dataset_version_snapshot,
            "license_identifier": acquisition.license_identifier_snapshot,
            "attribution": acquisition.attribution_snapshot,
            "payload_sha256": asset_digest,
        })
        model_provenance[model] = {
            "model": model, "evidence_type": "reanalysis",
            "nominal_resolution_degrees": config["resolution_degrees"],
            "payload_sha256": original_digest,
        }
        for index in range(days):
            day = start + timedelta(days=index)
            valid_from, valid_to = adapter.daily_interval(day, zone)
            for variable, native_unit in config["variables"].items():
                unit = adapter.CANONICAL_UNITS[native_unit]
                o = NS(
                    id=uuid4(), acquisition_id=acquisition.id,
                    field_boundary_id=boundary_id, source_id=acquisition.source_id,
                    variable_code_snapshot=variable, unit=unit,
                    aggregation_method=adapter.AGGREGATION_METHODS[variable],
                    processing_version=adapter.PROCESSING_VERSION, data_kind="numeric",
                    value_status="present", quality_status="warning",
                    evidence_type="reanalysis", temporal_kind="observation",
                    spatial_support="grid_cell", issued_at=None, created_at=created,
                    valid_from=valid_from, valid_to=valid_to,
                    numeric_value=20 if variable.startswith("temperature_") else 2,
                    processing_metadata={
                        "model": model, "climate_batch_id": batch_id,
                        "local_date": day.isoformat(), "timezone": zone,
                        "interval_semantics": "start_inclusive_end_exclusive",
                        "boundary_version": 1, "geometry_sha256": identity.geometry_sha256,
                        "adapter_version": adapter.ADAPTER_VERSION,
                        "nominal_resolution_degrees": config["resolution_degrees"],
                        "asset_sha256": asset_digest,
                        "original_payload_sha256": original_digest,
                    },
                )
                observations.append(o)
                references.append(NS(
                    observation_id=o.id, acquisition_id=acquisition.id,
                    field_boundary_id=boundary_id, source_code=source,
                    variable_code=variable, unit=unit, value_status=o.value_status,
                    quality_status=o.quality_status, evidence_type=o.evidence_type,
                    temporal_kind=o.temporal_kind, spatial_support=o.spatial_support,
                    issued_at=None, available_at=created, valid_from=valid_from,
                    valid_to=valid_to, disposition="usable",
                ))
    section = NS(name="climate", observations=references, data={
        "selected_batch_id": batch_id, "provenance": provenance,
        "summary": {"source_provenance": model_provenance},
    })
    draft = NS(as_of=cutoff, identity=identity, sections=[section])
    stored = NS(id=uuid4(), version=3)
    session = MagicMock()
    session.scalars.side_effect = [NS(all=lambda: acquisitions), NS(all=lambda: observations)]
    return NS(session=session, draft=draft, stored=stored, section=section,
              acquisitions=acquisitions, observations=observations, references=references)


class TestClimateProfileAdapter(TestCase):
    def extract(self, ctx):
        return adapter.extract_saved_climate(ctx.session, ctx.draft)

    def report(self, ctx, year=2025):
        with patch.object(adapter, "restore_saved_profile", return_value=ctx.draft):
            return adapter.analyze_saved_climate(ctx.session, ctx.stored, year)

    def test_complete_year(self):
        ctx = fixture(365)
        report = self.report(ctx)
        self.assertEqual(report["analysis_status"], "complete")
        self.assertEqual(report["observation_count"], 2555)
        self.assertEqual(report["profile_id"], str(ctx.stored.id))
        self.assertEqual(report["profile_version"], 3)
        self.assertEqual(report["field_boundary_id"], str(ctx.draft.identity.field_boundary_id))
        self.assertEqual(report["source_provenance"]["timezone"], "Asia/Kolkata")
        self.assertEqual(len(report["source_provenance"]["sources"]), 2)
        self.assertTrue(all(not s["asset_bytes_verified"]
                            for s in report["source_provenance"]["sources"]))
        for method in ("add", "add_all", "flush", "commit", "delete", "rollback"):
            getattr(ctx.session, method).assert_not_called()

    def test_partial_year_withheld(self):
        report = self.report(fixture())
        self.assertEqual(report["analysis_status"], "partial")
        self.assertEqual(report["observation_count"], 14)
        self.assertTrue(all(m["value"] is None for m in report["annual"]["metrics"].values()))

    def test_no_usable_observations_no_reads(self):
        ctx = fixture()
        for ref in ctx.references:
            ref.disposition = "reference_only"
        report = self.report(ctx)
        self.assertEqual(report["analysis_status"], "insufficient_data")
        self.assertEqual(report["observation_count"], 0)
        ctx.session.scalars.assert_not_called()

    def test_deterministic(self):
        ctx = fixture()
        first = self.report(ctx)
        ctx.acquisitions.reverse()
        ctx.observations.reverse()
        ctx.references.reverse()
        ctx.session.scalars.side_effect = [NS(all=lambda: ctx.acquisitions),
                                           NS(all=lambda: ctx.observations)]
        self.assertEqual(first, self.report(ctx))

    def test_future_year(self):
        with self.assertRaises(ClimateAnalysisError):
            self.report(fixture(), 2027)

    def test_acquisition_identity_mismatch(self):
        for field, value in (
            ("field_boundary_id", uuid4()), ("source_code_snapshot", "wrong"),
            ("payload_sha256", "f"*64), ("status", "failed"),
            ("provider_snapshot", "wrong"),
        ):
            with self.subTest(field=field):
                ctx = fixture()
                setattr(ctx.acquisitions[0], field, value)
                with self.assertRaises(ClimateAnalysisError):
                    self.extract(ctx)

    def test_request_provenance_mismatch(self):
        for field, value in (
            ("climate_batch_id", str(uuid4())), ("boundary_version", True),
            ("geometry_sha256", "f"*64), ("timezone", "bad"),
            ("date_interval_semantics", "unknown"), ("variables", []),
            ("coordinate_sharing_confirmed", False), ("adapter_version", "wrong"),
        ):
            with self.subTest(field=field):
                ctx = fixture()
                ctx.acquisitions[0].request_parameters[field] = value
                with self.assertRaises(ClimateAnalysisError):
                    self.extract(ctx)

    def test_missing_acquisition(self):
        ctx = fixture()
        ctx.acquisitions.pop()
        with self.assertRaises(ClimateAnalysisError):
            self.extract(ctx)

    def test_missing_observation(self):
        ctx = fixture()
        ctx.observations.pop()
        with self.assertRaises(ClimateAnalysisError):
            self.extract(ctx)

    def test_invalid_observation(self):
        for field, value in (
            ("field_boundary_id", uuid4()), ("source_id", uuid4()),
            ("acquisition_id", uuid4()), ("unit", "wrong"), ("quality_status", "poor"),
            ("numeric_value", float("nan")), ("processing_version", "wrong"),
            ("valid_from", datetime(2025, 1, 2, tzinfo=timezone.utc)),
            ("created_at", datetime(2026, 1, 3, tzinfo=timezone.utc)),
        ):
            with self.subTest(field=field):
                ctx = fixture()
                setattr(ctx.observations[0], field, value)
                with self.assertRaises(ClimateAnalysisError):
                    self.extract(ctx)

    def test_invalid_processing_metadata(self):
        for field, value in (
            ("local_date", "2025-01-02"), ("model", "wrong"),
            ("timezone", "UTC"), ("original_payload_sha256", "f"*64),
            ("asset_sha256", "f"*64), ("boundary_version", 2),
            ("geometry_sha256", "f"*64), ("nominal_resolution_degrees", 1.0),
        ):
            with self.subTest(field=field):
                ctx = fixture()
                ctx.observations[0].processing_metadata[field] = value
                with self.assertRaises(ClimateAnalysisError):
                    self.extract(ctx)

    def test_duplicate_reference(self):
        ctx = fixture()
        ctx.references.append(ctx.references[0])
        with self.assertRaises(ClimateAnalysisError):
            self.extract(ctx)

    def test_unknown_reference_source(self):
        ctx = fixture()
        ctx.references[0].source_code = "wrong"
        with self.assertRaises(ClimateAnalysisError):
            self.extract(ctx)
