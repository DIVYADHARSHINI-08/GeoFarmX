"""
GeoFarmX persistent ORM models.

Centralizes model registration for SQLAlchemy
and Alembic database migrations.
"""

from app.models.role import Role
from app.models.user import User
from app.models.auth_session import AuthSession

from app.models.farm import Farm
from app.models.field import Field
from app.models.field_boundary import FieldBoundary

from app.models.crop import Crop
from app.models.growing_season import GrowingSeason
from app.models.cultivation_record import CultivationRecord

from app.models.data_source import DataSource
from app.models.source_variable import SourceVariable
from app.models.data_acquisition import DataAcquisition

from app.models.administrative_boundary import (
    AdministrativeBoundary,
    AdministrativeBoundaryDataset,
)


from app.models.environmental_observation import (
    EnvironmentalObservation,
)
from app.models.unified_farm_profile import (
    UnifiedFarmProfile,
)
from app.models.profile_observation import (
    ProfileObservation,
)

from app.models.analysis_run import AnalysisRun
from app.models.decision_result import DecisionResult
from app.models.decision_evidence import DecisionEvidence
from app.models.recommendation import Recommendation
from app.models.alert import Alert



from app.models.hydrological_basin import (
    HydrologicalDataset,
    HydrologicalBasin,
)

__all__ = [
    "HydrologicalDataset",
    "HydrologicalBasin",
    "Role",
    "User",
    "AuthSession",
    "Farm",
    "Field",
    "FieldBoundary",
    "Crop",
    "GrowingSeason",
    "CultivationRecord",
    "DataSource",
    "SourceVariable",
    "DataAcquisition",
    "EnvironmentalObservation",
    "UnifiedFarmProfile",
    "ProfileObservation",
    "AnalysisRun",
    "DecisionResult",
    "DecisionEvidence",
    "Recommendation",
    "Alert",
    "AdministrativeBoundary",
"AdministrativeBoundaryDataset",
]
