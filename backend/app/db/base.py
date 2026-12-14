"""
Declarative ORM base for GeoFarmX database models.

All SQLAlchemy database models will inherit from Base.
"""

from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """Base class for GeoFarmX database models."""

    pass