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


__all__ = [
    "Role",
    "User",
    "AuthSession",
    "Farm",
    "Field",
    "FieldBoundary",
    "Crop",
    "GrowingSeason",
    "CultivationRecord",
]