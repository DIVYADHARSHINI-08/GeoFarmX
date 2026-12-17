from datetime import datetime

from sqlalchemy.exc import IntegrityError

from sqlalchemy.orm import Session

from app.models.data_source import DataSource

from app.models.source_variable import SourceVariable

from app.repositories.source_registry_repository import (
    SourceRegistryRepository,
)

from app.services.source_registry.metadata import (
    SourceCategory,
    SourceMetadata,
)

from app.services.source_registry.mapping import (
    database_category,
    map_source_metadata,
    map_source_variables,
)


class SourceRegistryError(Exception):
    """Base source registry exception."""


class DuplicateSourceError(SourceRegistryError):
    """A source with this identifier already exists."""


class SourceNotFoundError(SourceRegistryError):
    """The requested source does not exist."""


class SourceActivationError(SourceRegistryError):
    """The source cannot be safely activated."""


class SourceRegistryService:

    def __init__(
        self,
        session: Session,
    ):

        self.session = session

        self.repository = SourceRegistryRepository(
            session
        )


    def register(
        self,
        metadata: SourceMetadata,
        *,
        region_name: str | None = None,
        priority: int = 100,
        license_checked_at: datetime | None = None,
        last_verified_at: datetime | None = None,
    ) -> DataSource:

        source_values = map_source_metadata(
            metadata,
            region_name=region_name,
            priority=priority,
            license_checked_at=license_checked_at,
            last_verified_at=last_verified_at,
        )

        variable_values = map_source_variables(
            metadata
        )

        existing = self.repository.get_by_code(
            metadata.source_code
        )

        if existing is not None:

            raise DuplicateSourceError(
                f"Source '{metadata.source_code}' "
                "already exists."
            )

        try:

            with self.session.begin_nested():

                source = self.repository.add_source(
                    source_values
                )

                self.repository.add_variables(
                    source.id,
                    variable_values,
                )

        except IntegrityError as error:

            diagnostics = getattr(
                error.orig,
                "diag",
                None,
            )

            constraint = getattr(
                diagnostics,
                "constraint_name",
                None,
            )

            if constraint == "uq_data_sources_code":

                raise DuplicateSourceError(
                    f"Source '{metadata.source_code}' "
                    "already exists."
                ) from error

            raise

        return source


    def get_source(
        self,
        code: str,
    ) -> DataSource:

        source = self.repository.get_by_code(
            code
        )

        if source is None:

            raise SourceNotFoundError(
                f"Source '{code}' was not found."
            )

        return source


    def list_sources(
        self,
        *,
        category: SourceCategory | None = None,
        country_code: str | None = None,
        enabled: bool | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[DataSource]:

        mapped_category = (
            database_category(category)
            if category is not None
            else None
        )

        normalized_country = (
            country_code.strip().upper()
            if country_code is not None
            else None
        )

        return self.repository.list_sources(
            category=mapped_category,
            country_code=normalized_country,
            enabled=enabled,
            limit=limit,
            offset=offset,
        )


    def get_variables(
        self,
        source_code: str,
    ) -> list[SourceVariable]:

        source = self.get_source(
            source_code
        )

        return self.repository.list_variables(
            source.id
        )


    def activate(
        self,
        code: str,
    ) -> DataSource:

        with self.session.begin_nested():

            source = self.repository.get_by_code(
                code,
                for_update=True,
            )

            if source is None:

                raise SourceNotFoundError(
                    f"Source '{code}' was not found."
                )

            if source.access_status != "available":

                raise SourceActivationError(
                    "Source access has not been verified."
                )

            if source.last_verified_at is None:

                raise SourceActivationError(
                    "Access verification timestamp "
                    "is missing."
                )

            if source.license_status != "permitted":

                raise SourceActivationError(
                    "Source licensing is not permitted."
                )

            if (
                not source.license_identifier
                or not source.license_identifier.strip()
                or not source.license_url
                or source.license_checked_at is None
            ):

                raise SourceActivationError(
                    "License verification information "
                    "is incomplete."
                )

            if (
                source.access_method != "manual"
                and not source.endpoint_url
            ):

                raise SourceActivationError(
                    "Automated access requires "
                    "an endpoint URL."
                )

            variables = self.repository.list_variables(
                source.id
            )

            if not any(
                variable.is_enabled
                for variable in variables
            ):

                raise SourceActivationError(
                    "The source requires at least "
                    "one enabled variable."
                )

            self.repository.set_enabled(
                source,
                True,
            )

        return source


    def deactivate(
        self,
        code: str,
    ) -> DataSource:

        with self.session.begin_nested():

            source = self.repository.get_by_code(
                code,
                for_update=True,
            )

            if source is None:

                raise SourceNotFoundError(
                    f"Source '{code}' was not found."
                )

            self.repository.set_enabled(
                source,
                False,
            )

        return source