"""Transactional persistence for descriptive water analysis."""

import hashlib
import json
from calendar import monthrange
from datetime import date, datetime, timezone
from math import fsum, isclose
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

from app.services.climate.climate_processing import (
    RAINY_DAY_THRESHOLD_MM, season_bounds,
)
from app.services.geo_decision.climate_analysis import validate_year
from app.services.geo_decision.water_analysis import ANALYSIS_VERSION
from app.services.geo_decision.water_profile_adapter import (
    ADAPTER_VERSION, STATIC_VARIABLES, STATIC_SOURCES, analyze_saved_water, finite,
)

SERVICE_CODE = "water_reference_analysis"
RESULT_CODE = SERVICE_CODE
FLAGS = (
    "water_availability_assessed", "irrigation_requirement_assessed",
    "water_balance_assessed", "groundwater_assessed", "drought_assessed",
    "flood_risk_assessed", "prediction_performed",
    "recommendation_generated", "external_acquisition_performed",
)
PERIOD_VALUES = (
    "total_rainfall_mm", "rainy_days", "below_threshold_days",
    "maximum_daily_rainfall_mm", "maximum_daily_rainfall_date",
    "mean_rainfall_per_rainy_day_mm", "longest_below_threshold_spell",
    "longest_rainy_spell",
)


class WaterAnalysisPersistenceError(ValueError):
    pass


def require(condition, message):
    if not condition:
        raise WaterAnalysisPersistenceError(message)


def calculate_report_sha256(report):
    return hashlib.sha256(json.dumps(
        report, sort_keys=True, separators=(",", ":"), allow_nan=False,
        ensure_ascii=True,
    ).encode("utf-8")).hexdigest()


def identifiers(values):
    require(isinstance(values, list), "Invalid evidence identifiers.")
    result = [UUID(value) for value in values if isinstance(value, str)]
    require(len(result) == len(values) == len(set(result))
            and all(str(v) == raw for v, raw in zip(result, values)),
            "Duplicate or noncanonical evidence identifier.")
    return set(result)


def claims(report):
    require(all(report.get(flag) is False for flag in FLAGS),
            "Unsupported water analytical claim.")
    require(all(report.get(key) is None for key in
                ("score", "score_label", "rank", "suitability_score")),
            "Unsupported water score or rank.")


def spell_check(spell, maximum, start, end):
    days = spell["days"]
    require(type(days) is int and 0 <= days <= maximum, "Invalid rainfall spell length.")
    if days == 0:
        require(spell["start_date"] is None and spell["end_date"] is None,
                "Empty rainfall spell has dates.")
    else:
        first = date.fromisoformat(spell["start_date"])
        last = date.fromisoformat(spell["end_date"])
        require(start <= first <= last <= end and (last-first).days+1 == days,
                "Rainfall spell dates mismatch.")


def collect_evidence_roles(report):
    """Validate report shape and assign unique observation roles.

    Rainfall observations in released metrics are supporting; incomplete-only
    observations are limiting. Static estimates are contextual. Watershed
    dataset IDs never become DecisionEvidence rows.
    """
    try:
        return _collect_evidence_roles(report)
    except WaterAnalysisPersistenceError:
        raise
    except (KeyError, TypeError, ValueError, AttributeError, OverflowError) as exc:
        raise WaterAnalysisPersistenceError("Invalid stored water report.") from exc


def _collect_evidence_roles(report):
    claims(report)
    require(report["analysis_version"] == ADAPTER_VERSION
            and report["analysis_status_scope"] == "descriptive_water_context_only",
            "Unsupported water report version.")
    rainfall = report["rainfall"]
    claims(rainfall)
    year = report["assessment_year"]
    validate_year(year)
    require(rainfall["analysis_version"] == ANALYSIS_VERSION
            and rainfall["analysis_status_scope"] == "annual_rainfall_only"
            and rainfall["assessment_year"] == year
            and rainfall["source_model"] == "era5"
            and rainfall["source_variable"] == "rain_sum"
            and rainfall["rainy_day_threshold_mm"] == RAINY_DAY_THRESHOLD_MM,
            "Rainfall analytical identity mismatch.")
    require(len(rainfall["monthly"]) == 12 and len(rainfall["seasonal"]) == 5,
            "Invalid rainfall period collection.")
    periods = [
        (rainfall["annual"], str(year), "annual", date(year,1,1), date(year,12,31)),
        *[(p, f"{year:04d}-{m:02d}", "monthly", date(year,m,1),
           date(year,m,monthrange(year,m)[1]))
          for m,p in enumerate(rainfall["monthly"],1)],
        *[(p,label,"seasonal",start,end) for p,(label,start,end) in zip(
            rainfall["seasonal"], [season_bounds(date(year,m,1)) for m in (1,3,6,9,12)]
        )],
    ]
    roles = {}
    period_ids = {"annual": [], "monthly": [], "seasonal": []}
    available = False
    for p,label,kind,start,end in periods:
        ids = identifiers(p["observation_ids"])
        days = (end-start).days+1
        count = p["valid_days"]
        expected_status = "complete" if count == days else "no_data" if count == 0 else "incomplete"
        require(p["label"]==label and p["period_type"]==kind
                and p["start_date"]==start.isoformat() and p["end_date"]==end.isoformat()
                and p["expected_days"]==days and type(count) is int and count==len(ids)
                and type(p["batch_calendar_days"]) is int
                and 0 <= count <= p["batch_calendar_days"] <= days
                and p["missing_days"]==days-count
                and p["coverage_fraction"]==count/days
                and p["status"]==expected_status,
                "Rainfall period coverage mismatch.")
        if expected_status == "complete":
            available = True
            amount, peak = p["total_rainfall_mm"], p["maximum_daily_rainfall_mm"]
            rainy, dry = p["rainy_days"], p["below_threshold_days"]
            require(finite(amount) and finite(peak) and 0<=peak<=amount
                    and type(rainy) is int and type(dry) is int
                    and rainy>=0 and dry>=0 and rainy+dry==days
                    and start<=date.fromisoformat(p["maximum_daily_rainfall_date"])<=end,
                    "Invalid released rainfall statistic.")
            mean = p["mean_rainfall_per_rainy_day_mm"]
            require((mean is None if rainy==0 else
                     finite(mean) and RAINY_DAY_THRESHOLD_MM<=mean and (mean<=peak or isclose(mean,peak,rel_tol=1e-12))),
                    "Invalid rainy-day mean.")
            spell_check(p["longest_below_threshold_spell"],dry,start,end)
            spell_check(p["longest_rainy_spell"],rainy,start,end)
            for i in ids:
                roles[i] = ("supporting", "Saved daily rainfall evidence used in a released water statistic.")
        else:
            require(all(p[key] is None for key in PERIOD_VALUES),
                    "Incomplete rainfall period released a value.")
            for i in ids:
                roles.setdefault(i, ("limiting", "Saved daily rainfall evidence in a withheld incomplete period."))
        period_ids[kind].append(ids)
    annual = period_ids["annual"][0]
    months = period_ids["monthly"]
    seasons = period_ids["seasonal"]
    seasonal = set().union(*seasons)
    require(set().union(*months)==annual and sum(map(len,months))==len(annual)
            and annual<=seasonal and sum(map(len,seasons))==len(seasonal)
            and set(roles)==identifiers(rainfall["observation_ids"])
            and rainfall["observation_count"]==len(roles)
            and rainfall["annual_observation_count"]==len(annual)
            and rainfall["seasonal_observation_count"]==len(seasonal),
            "Rainfall evidence totals mismatch.")
    expected = ("complete" if rainfall["annual"]["status"]=="complete"
                else "partial" if annual else "insufficient_data")
    require(rainfall["analysis_status"]==expected,"Rainfall status mismatch.")
    concentration = rainfall["rainfall_concentration"]
    if expected=="complete":
        total = rainfall["annual"]["total_rainfall_mm"]
        monthly = rainfall["monthly"]
        require(all(p["status"]=="complete" for p in monthly)
                and isclose(fsum(p["total_rainfall_mm"] for p in monthly),total,
                            rel_tol=1e-12,abs_tol=1e-9),"Rainfall totals disagree.")
        if total>0:
            peak=max(monthly,key=lambda p:p["total_rainfall_mm"])
            require(concentration["status"]=="available"
                    and concentration["wettest_month"]==peak["label"]
                    and concentration["wettest_month_rainfall_mm"]==peak["total_rainfall_mm"]
                    and isclose(concentration["wettest_month_share_percent"],
                                peak["total_rainfall_mm"]/total*100)
                    and concentration["monthly_shares"]==[
                        {"month":p["label"],"share_percent":p["total_rainfall_mm"]/total*100}
                        for p in monthly], "Rainfall concentration mismatch.")
        else:
            require(concentration["status"]=="undefined_zero_rainfall",
                    "Zero rainfall has an invalid concentration.")
    else:
        require(concentration["status"]=="insufficient_data",
                "Incomplete annual rainfall has a concentration.")
    if concentration["status"]!="available":
        require(all(concentration[key] is None for key in
                    ("wettest_month","wettest_month_rainfall_mm","wettest_month_share_percent"))
                and concentration["monthly_shares"]==[], "Withheld rainfall shares released.")

    for name in ("soil","terrain"):
        block=report[name+"_context"]
        require(set(block["indicators"])==set(STATIC_VARIABLES[name]),
                "Static water indicators mismatch.")
        block_ids=set()
        missing=[]
        for code in STATIC_VARIABLES[name]:
            item=block["indicators"][code]
            if item["status"]=="available":
                i=next(iter(identifiers([item["observation_id"]])))
                require(i not in roles and finite(item["value"])
                        and isinstance(item["unit"],str) and bool(item["unit"])
                        and item["source_code"]==STATIC_SOURCES[name]
                        and item["quality_status"] in ("good","warning"),
                        "Invalid contextual observation.")
                block_ids.add(i)
                roles[i]=("contextual", f"Saved {name} {code} estimate provides water context, not measured water availability.")
                available=True
            else:
                require(item["status"]=="insufficient_data"
                        and all(item[key] is None for key in ("value","unit","observation_id")),
                        "Unavailable static indicator released a value.")
                missing.append(code)
        expected_status="available" if not missing else "partial" if block_ids else "insufficient_data"
        require(block["status"]==expected_status and block["missing_variables"]==missing
                and identifiers(block["observation_ids"])==block_ids,
                "Static context evidence mismatch.")

    watershed=report["watershed_context"]
    context_ids=identifiers(watershed["context_reference_ids"])
    require(context_ids==identifiers(report["context_reference_ids"])
            and context_ids==identifiers([row["dataset_id"] for row in watershed["dataset_provenance"]])
            and context_ids.isdisjoint(roles)
            and report["context_reference_count"]==len(context_ids),
            "Watershed contexts and observations must be distinct.")
    if context_ids:
        require(watershed["status"] in ("available","partial")
                and bool(watershed["levels"]),"Invalid released watershed context.")
        available=True
    else:
        require(watershed["status"]=="insufficient_data" and watershed["levels"]==[],
                "Unlinked watershed context.")
    require(set(roles)==identifiers(report["observation_ids"])
            and report["observation_count"]==len(roles)
            and report["analysis_status"]==("partial" if roles or context_ids else "insufficient_data"),
            "Consolidated water evidence mismatch.")
    return roles, available


def verify_context_references(profile, report):
    """Validate dataset identities against saved hydrology context, not observations."""
    try:
        rows = profile.environmental_summary["hydrology"]["context_references"]
        refs = {row["reference_id"]:row for row in rows
                if row["reference_type"]=="hydrological_dataset"
                and row["source_code"]=="hydrobasins_global"}
        require(len(refs)==sum(row["reference_type"]=="hydrological_dataset"
                               and row["source_code"]=="hydrobasins_global" for row in rows),
                "Duplicate saved watershed references.")
        for item in report["watershed_context"]["dataset_provenance"]:
            ref=refs.get(item["dataset_id"])
            require(ref is not None and ref["checksum_sha256"]==item["archive_sha256"]
                    and ref["dataset_version"]==item["dataset_version"]
                    and ref["attribution"]==item["attribution"]
                    and ref["license_identifier"]==item["license_identifier"],
                    "Watershed dataset not linked to saved profile.")
    except WaterAnalysisPersistenceError:
        raise
    except (KeyError, TypeError, ValueError, AttributeError) as exc:
        raise WaterAnalysisPersistenceError("Invalid saved watershed reference.") from exc


class WaterAnalysisPersistenceService:
    def __init__(self, session):
        self.session = session

    def create(self, *, owner_id, farm_id, field_id, boundary_version, profile_id, year):
        require(self.session.in_transaction(), "An active database transaction is required.")
        require(not self.session.new and not self.session.dirty and not self.session.deleted,
                "Pending unrelated database changes detected.")
        require(all(isinstance(value, UUID) for value in (owner_id,farm_id,field_id,profile_id)),
                "Invalid analysis identity.")
        require(type(boundary_version) is int and boundary_version>=1,"Invalid boundary version.")
        validate_year(year)
        require(self.session.execute(text("SHOW transaction_isolation")).scalar_one()=="repeatable read",
                "Repeatable-read transaction required.")
        require(self.session.execute(text("SHOW transaction_read_only")).scalar_one()=="off",
                "Writable transaction required.")
        profile=self.session.scalar(
            select(UnifiedFarmProfile)
            .join(FieldBoundary, UnifiedFarmProfile.field_boundary_id==FieldBoundary.id)
            .join(Field, FieldBoundary.field_id==Field.id)
            .join(Farm, Field.farm_id==Farm.id)
            .where(UnifiedFarmProfile.id==profile_id,
                   UnifiedFarmProfile.status.in_(("partial","ready")),
                   FieldBoundary.version==boundary_version,
                   Field.id==field_id, Field.is_active.is_(True),
                   Farm.id==farm_id, Farm.owner_id==owner_id, Farm.is_active.is_(True))
        )
        require(profile is not None and profile.id==profile_id,"Owned saved farm profile unavailable.")
        with self.session.begin_nested():
            identity={"profile_id":str(profile.id),"profile_version":profile.version,
                      "field_boundary_id":str(profile.field_boundary_id),
                      "boundary_version":boundary_version,"assessment_year":year}
            run=AnalysisRun(profile_id=profile.id,service_code=SERVICE_CODE,
                            method_name="Governed descriptive water reference analysis",
                            method_type="statistical",method_version=ADAPTER_VERSION,
                            status="queued",input_parameters=identity,
                            feature_snapshot={},execution_metadata={})
            self.session.add(run)
            self.session.flush()
            run.started_at=max(datetime.now(timezone.utc),run.created_at)
            run.status="running"
            self.session.flush()
            report=analyze_saved_water(self.session,profile,year)
            require(all(report.get(key)==value for key,value in identity.items())
                    and report.get("profile_cutoff")==profile.as_of.isoformat(),
                    "Water report identity mismatch.")
            roles,available=collect_evidence_roles(report)
            verify_context_references(profile,report)
            if roles:
                linked=self.session.scalars(
                    select(ProfileObservation.observation_id).where(
                        ProfileObservation.profile_id==profile.id,
                        ProfileObservation.field_boundary_id==profile.field_boundary_id,
                        ProfileObservation.observation_id.in_(list(roles)),
                    )
                ).all()
                require(len(linked)==len(roles) and set(linked)==set(roles),
                        "Water observations not linked to the saved profile.")
            report_hash=calculate_report_sha256(report)
            limitations="\n".join(report["limitations"])
            result_status="available" if available else "insufficient_data"
            result=DecisionResult(
                analysis_run_id=run.id,profile_id=profile.id,crop_id=None,
                result_code=RESULT_CODE,category="water",
                title=f"Historical water reference analysis {year}",
                status=result_status,score=None,score_label=None,rank=None,
                confidence_level="unknown",confidence_basis=None,valid_until=None,
                summary="Descriptive water context: "+report["analysis_status"],
                explanation="Historical rainfall statistics and contextual watershed, soil and terrain evidence; not water supply or irrigation advice.",
                limitations=limitations,
                result_payload={"result_type":SERVICE_CODE,"report_sha256":report_hash,"report":report},
                explanation_details={"linked_observation_count":len(roles),
                                     "context_reference_count":report["context_reference_count"],
                                     "context_reference_ids":report["context_reference_ids"],
                                     "analysis_status":report["analysis_status"],
                                     "descriptive_evidence_available":available},
            )
            self.session.add(result)
            self.session.flush()
            self.session.add_all([
                DecisionEvidence(decision_result_id=result.id,profile_id=profile.id,
                                 observation_id=i,evidence_role=role,explanation=explanation)
                for i,(role,explanation) in sorted(roles.items(),key=lambda x:str(x[0]))
            ])
            run.execution_metadata={
                "result_type":SERVICE_CODE,"report_sha256":report_hash,
                "decision_result_id":str(result.id),"evidence_count":len(roles),
                "context_reference_count":report["context_reference_count"],
                "analysis_status":report["analysis_status"],"result_status":result_status,
                **{flag:False for flag in FLAGS},
            }
            run.feature_snapshot={**identity,"profile_cutoff":report["profile_cutoff"],
                                  "analysis_version":report["analysis_version"],
                                  "selected_batch_id":report["rainfall_source_provenance"]["selected_batch_id"],
                                  "context_reference_ids":report["context_reference_ids"]}
            run.limitations=limitations
            run.finished_at=max(datetime.now(timezone.utc),run.started_at)
            run.status="succeeded"
            self.session.flush()
        return run
