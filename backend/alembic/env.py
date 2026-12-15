"""
GeoFarmX Alembic migration environment.

Uses the existing GeoFarmX database configuration,
SQLAlchemy models and GeoAlchemy2 spatial helpers.
"""

from logging.config import fileConfig

from alembic import context
from geoalchemy2 import alembic_helpers

from app.db.base import Base
from app.db.session import get_engine

# Import all persistent ORM models so their
# table definitions are registered in metadata.

import app.models


config = context.config


if config.config_file_name is not None:
    fileConfig(config.config_file_name)


target_metadata = Base.metadata


def include_name(name, type_, parent_names):
    """
    Restricts reflected database tables to
    GeoFarmX-managed application tables.

    Protects unrelated database objects and
    PostGIS internal tables.
    """

    if type_ == "table":
        return name in target_metadata.tables

    return True


def get_migration_engine():
    """
    Returns the configured GeoFarmX database engine.

    The database connection is managed through
    the existing application configuration.
    """

    return get_engine()


def run_migrations_offline():
    """
    Generates SQL migration scripts without
    applying them to the PostgreSQL database.
    """

    engine = get_migration_engine()

    context.configure(
        url=engine.url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={
            "paramstyle": "named",
        },
        compare_type=True,
        include_schemas=False,
        include_name=include_name,
        include_object=alembic_helpers.include_object,
        process_revision_directives=alembic_helpers.writer,
        render_item=alembic_helpers.render_item,
        version_table="alembic_version",
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online():
    """
    Connects to PostgreSQL and executes
    the required database migrations.
    """

    engine = get_migration_engine()

    with engine.connect() as connection:

        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
            include_schemas=False,
            include_name=include_name,
            include_object=alembic_helpers.include_object,
            process_revision_directives=alembic_helpers.writer,
            render_item=alembic_helpers.render_item,
            version_table="alembic_version",
        )

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():

    run_migrations_offline()

else:

    run_migrations_online()