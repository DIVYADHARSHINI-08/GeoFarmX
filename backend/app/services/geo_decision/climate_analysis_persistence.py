"""Governed persistence of descriptive annual, monthly and seasonal climate reports."""

import hashlib
import json
from datetime import date, datetime, timezone
from calendar import monthrange
from uuid import UUID

from sqlalchemy import select, text

from app.models.analysis_run import AnalysisRun
from app.models.decision_result import DecisionResult
from app.models.decision_evidence import DecisionEvidence
from app.models.farm import Farm
from app.models.field import Field
from app.models.field_boundary import FieldBoundary
from app.models.unified_farm_profile import UnifiedFarmProfile
from app.models.profile_observation import ProfileObservation

from app.services.climate.climate_processing import METRICS, season_bounds
from app.services.geo_decision.climate_analysis import (
    SEASONAL_ANALYSIS_VERSION, finite_number, validate_year,
)
from app.services.geo_decision.climate_profile_adapter import analyze_saved_climate_with_seasons


SERVICE_CODE = "climate_reference_analysis"
RESULT_CODE = SERVICE_CODE


class ClimateAnalysisPersistenceError(ValueError):
    pass


def require(condition, message):
    if not condition:
        raise ClimateAnalysisPersistenceError(message)


def calculate_report_sha256(report):
    return hashlib.sha256(json.dumps(
        report, sort_keys=True, separators=(",", ":"), allow_nan=False,
        ensure_ascii=True,
    ).encode("utf-8")).hexdigest()


def identifiers(values):
    require(isinstance(values, list), "Invalid observation IDs.")
    try:
        result = [UUID(value) for value in values if isinstance(value, str)]
    except (ValueError, AttributeError, TypeError) as exc:
        raise ClimateAnalysisPersistenceError("Invalid evidence identifier.") from exc
    require(len(result) == len(values) == len(set(result))
            and all(str(item) == value for item, value in zip(result, values)),
            "Duplicate or noncanonical evidence identifier.")
    return set(result)


def collect_evidence_roles(report):
    """Validate report period/metric coverage and assign one role per observation.

    Supporting = contributes to at least one released statistic.
    Limiting = only appears in withheld statistics. A single observation may
    participate in several metrics and periods but is linked just once.
    """
    require(report["analysis_version"] == SEASONAL_ANALYSIS_VERSION
            and report["analysis_status_scope"] == "calendar_year"
            and report["season_definition"] == "meteorological_three_month_seasons"
            and report["season_year_convention"] == "DJF_label_is_ending_year"
            and report["season_selection"] == "all_seasons_intersecting_assessment_year",
            "Unsupported climate report method.")
    for flag in ("prediction_performed", "recommendation_generated",
                 "external_acquisition_performed", "climate_normal_assessed", "trend_assessed"):
        require(report.get(flag) is False, "Unsupported analytical claim.")
    require(not any(report.get(key) is not None for key in ("score", "rank", "suitability_score")),
            "Unsupported climate score or rank.")

    year = report["assessment_year"]
    validate_year(year)
    require(isinstance(report["monthly"], list) and len(report["monthly"]) == 12
            and isinstance(report["seasonal"], list) and len(report["seasonal"]) == 5,
            "Invalid climate period collection.")
    specifications = [
        (report["annual"], str(year), "annual", date(year, 1, 1), date(year, 12, 31)),
        *[(p, f"{year:04d}-{m:02d}", "monthly", date(year, m, 1),
           date(year, m, monthrange(year, m)[1])) for m, p in enumerate(report["monthly"], 1)],
        *[(p, label, "seasonal", start, end) for p, (label, start, end) in zip(
            report["seasonal"], [season_bounds(date(year, m, 1)) for m in (1, 3, 6, 9, 12)]
        )],
    ]
    roles = {}
    period_sets = {"annual": set(), "monthly": set(), "seasonal": set()}
    period_variables = {}
    global_variable = {}
    has_released_metric = False

    for p, label, kind, start, end in specifications:
        days = (end-start).days+1
        require(p["label"] == label and p["period_type"] == kind
                and p["start_date"] == start.isoformat() and p["end_date"] == end.isoformat()
                and p["expected_days"] == days
                and type(p["batch_calendar_days"]) is int
                and 0 <= p["batch_calendar_days"] <= days
                and set(p["metrics"]) == set(METRICS),
                "Invalid climate period coverage.")
        statuses = []
        by_variable = {}
        for code, (model, variable, method, unit) in METRICS.items():
            metric = p["metrics"][code]
            ids = identifiers(metric["observation_ids"])
            count = metric["valid_days"]
            require(type(count) is int and count == len(ids)
                    and 0 <= count <= p["batch_calendar_days"]
                    and metric["expected_days"] == days
                    and metric["batch_calendar_days"] == p["batch_calendar_days"]
                    and metric["source_variable"] == variable and metric["model"] == model
                    and metric["aggregation_method"] == method and metric["unit"] == unit,
                    "Invalid climate metric evidence metadata.")
            expected_status = "complete" if count == days else "no_data" if count == 0 else "incomplete"
            value = metric["value"]
            require(metric["status"] == expected_status
                    and (finite_number(value) if expected_status == "complete" else value is None),
                    "Incomplete or invalid climate metric value.")
            if expected_status == "complete":
                require(variable.startswith("temperature_") or value >= 0,
                        "Invalid negative climate metric.")
                if method == "rainy_days":
                    require(type(value) is int and value <= days, "Invalid rainy-day total.")
                has_released_metric = True
            key = (model, variable)
            require(key not in by_variable or by_variable[key] == ids,
                    "Shared climate metric sources disagree.")
            by_variable[key] = ids
            for identifier in ids:
                require(identifier not in global_variable or global_variable[identifier] == key,
                        "Observation reused across different climate variables.")
                global_variable[identifier] = key
                if expected_status == "complete":
                    roles[identifier] = ("supporting", "Daily saved reanalysis observation used in a released climate statistic.")
                elif identifier not in roles:
                    roles[identifier] = ("limiting", "Daily saved reanalysis observation in an incomplete climate period; statistic withheld.")
            period_sets[kind].update(ids)
            statuses.append(expected_status)

        period_variables[label] = by_variable
        expected_period = "complete" if all(s == "complete" for s in statuses) else (
            "no_data" if all(s == "no_data" for s in statuses) else "partial")
        require(p["status"] == expected_period, "Inconsistent climate period status.")

    for key, annual_ids in period_variables[str(year)].items():
        monthly = [period_variables[f"{year:04d}-{m:02d}"][key] for m in range(1, 13)]
        require(set().union(*monthly) == annual_ids
                and sum(map(len, monthly)) == len(annual_ids),
                "Annual/monthly climate evidence mismatch.")
        seasonal = [period_variables[p["label"]][key] for p in report["seasonal"]]
        require(annual_ids <= set().union(*seasonal)
                and sum(map(len, seasonal)) == len(set().union(*seasonal)),
                "Annual/seasonal climate evidence mismatch.")

    annual = period_sets["annual"]
    seasonal = period_sets["seasonal"]
    require(annual == period_sets["monthly"]
            and annual == identifiers(report["annual_observation_ids"])
            and set(roles) == identifiers(report["observation_ids"])
            and type(report["observation_count"]) is int and report["observation_count"] == len(roles)
            and report["annual_observation_count"] == len(annual)
            and report["seasonal_observation_count"] == len(seasonal),
            "Climate report evidence totals mismatch.")
    expected_summary = {status + "_periods": sum(p["status"] == status for p in report["seasonal"])
                        for status in ("complete", "partial", "no_data")}
    require(report["seasonal_summary"] == expected_summary, "Seasonal summary mismatch.")
    expected_annual = "complete" if report["annual"]["status"] == "complete" else (
        "partial" if annual else "insufficient_data")
    require(report["analysis_status"] == expected_annual, "Annual analysis status mismatch.")
    return roles, has_released_metric


class ClimateAnalysisPersistenceService:
    def __init__(self, session):
        self.session = session

    def create(self, *, owner_id, farm_id, field_id, boundary_version, profile_id, year):
        require(self.session.in_transaction(), "An active database transaction is required.")
        require(not self.session.new and not self.session.dirty and not self.session.deleted,
                "Pending unrelated database changes detected.")
        require(all(isinstance(value, UUID) for value in (owner_id, farm_id, field_id, profile_id)),
                "Invalid analysis identity.")
        require(type(boundary_version) is int and boundary_version >= 1, "Invalid boundary version.")
        validate_year(year)
        require(self.session.execute(text("SHOW transaction_isolation")).scalar_one() == "repeatable read",
                "Repeatable-read transaction required.")
        require(self.session.execute(text("SHOW transaction_read_only")).scalar_one() == "off",
                "Writable transaction required.")
        profile = self.session.scalar(
            select(UnifiedFarmProfile)
            .join(FieldBoundary, UnifiedFarmProfile.field_boundary_id == FieldBoundary.id)
            .join(Field, FieldBoundary.field_id == Field.id)
            .join(Farm, Field.farm_id == Farm.id)
            .where(UnifiedFarmProfile.id == profile_id,
                   UnifiedFarmProfile.status.in_(("partial", "ready")),
                   FieldBoundary.version == boundary_version,
                   Field.id == field_id, Field.is_active.is_(True),
                   Farm.id == farm_id, Farm.owner_id == owner_id, Farm.is_active.is_(True))
        )
        require(profile is not None and profile.id == profile_id, "Owned saved farm profile unavailable.")

        with self.session.begin_nested():
            identity = {
                "profile_id": str(profile.id), "profile_version": profile.version,
                "field_boundary_id": str(profile.field_boundary_id),
                "boundary_version": boundary_version, "assessment_year": year,
            }
            run = AnalysisRun(
                profile_id=profile.id, service_code=SERVICE_CODE,
                method_name="Governed descriptive climate reference analysis",
                method_type="statistical", method_version=SEASONAL_ANALYSIS_VERSION,
                status="queued", input_parameters=identity, feature_snapshot={}, execution_metadata={},
            )
            self.session.add(run)
            self.session.flush()
            run.started_at = max(datetime.now(timezone.utc), run.created_at)
            run.status = "running"
            self.session.flush()

            report = analyze_saved_climate_with_seasons(self.session, profile, year)
            require(all(report.get(key) == value for key, value in identity.items())
                    and report.get("profile_cutoff") == profile.as_of.isoformat(),
                    "Climate report identity mismatch.")
            roles, available = collect_evidence_roles(report)
            if roles:
                linked = self.session.scalars(
                    select(ProfileObservation.observation_id).where(
                        ProfileObservation.profile_id == profile.id,
                        ProfileObservation.field_boundary_id == profile.field_boundary_id,
                        ProfileObservation.observation_id.in_(list(roles)),
                    )
                ).all()
                require(len(linked) == len(roles) and set(linked) == set(roles),
                        "Climate evidence is not linked to the saved profile.")

            report_hash = calculate_report_sha256(report)
            limitations = "\n".join(report["limitations"])
            result_status = "available" if available else "insufficient_data"
            result = DecisionResult(
                analysis_run_id=run.id, profile_id=profile.id, crop_id=None,
                result_code=RESULT_CODE, category="climate",
                title=f"Historical climate reference analysis {year}",
                status=result_status, score=None, score_label=None, rank=None,
                confidence_level="unknown", confidence_basis=None, valid_until=None,
                summary="Annual climate coverage: " + report["analysis_status"],
                explanation="Descriptive calendar and meteorological seasonal statistics from saved reanalysis. No predictions or recommendations.",
                limitations=limitations,
                result_payload={"result_type": SERVICE_CODE, "report_sha256": report_hash, "report": report},
                explanation_details={"linked_observation_count": len(roles),
                                     "annual_analysis_status": report["analysis_status"],
                                     "seasonal_summary": report["seasonal_summary"],
                                     "released_metric_available": available},
            )
            self.session.add(result)
            self.session.flush()
            self.session.add_all([
                DecisionEvidence(decision_result_id=result.id, profile_id=profile.id,
                                 observation_id=identifier, evidence_role=role, explanation=explanation)
                for identifier, (role, explanation) in sorted(roles.items(), key=lambda item: str(item[0]))
            ])
            run.execution_metadata = {
                "result_type": SERVICE_CODE, "report_sha256": report_hash,
                "decision_result_id": str(result.id), "evidence_count": len(roles),
                "analysis_status": report["analysis_status"], "result_status": result_status,
                "prediction_performed": False, "recommendation_generated": False,
                "external_acquisition_performed": False, "climate_normal_assessed": False,
                "trend_assessed": False,
            }
            run.feature_snapshot = {**identity, "profile_cutoff": report["profile_cutoff"],
                                    "analysis_version": report["analysis_version"],
                                    "selected_batch_id": report["source_provenance"]["selected_batch_id"]}
            run.limitations = limitations
            run.finished_at = max(datetime.now(timezone.utc), run.started_at)
            run.status = "succeeded"
            self.session.flush()
        return run
