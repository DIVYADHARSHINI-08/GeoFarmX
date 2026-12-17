from uuid import UUID

from sqlalchemy import select

from sqlalchemy.orm import Session

from app.models.data_source import DataSource

from app.models.source_variable import SourceVariable


class SourceRegistryRepository:
    """Database operations for the source registry."""

    def __init__(
        self,
        session: Session,
    ):
        self.session = session


    def get_by_code(
        self,
        code: str,
        *,
        for_update: bool = False,
    ) -> DataSource | None:

        statement = select(DataSource).where(
            DataSource.code == code
        )

        if for_update:
            statement = statement.with_for_update()

        return self.session.scalar(
            statement
        )


    def get_by_id(
        self,
        source_id: UUID,
    ) -> DataSource | None:

        return self.session.get(
            DataSource,
            source_id,
        )


    def add_source(
        self,
        values: dict,
    ) -> DataSource:

        source = DataSource(**values)

        self.session.add(source)

        self.session.flush()

        return source


    def add_variables(
        self,
        source_id: UUID,
        variables: list[dict],
    ) -> list[SourceVariable]:

        records = []

        for values in variables:

            variable = SourceVariable(
                source_id=source_id,
                **values,
            )

            records.append(variable)

        self.session.add_all(records)

        self.session.flush()

        return records


    def list_sources(
        self,
        *,
        category: str | None = None,
        country_code: str | None = None,
        enabled: bool | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[DataSource]:

        if limit < 1 or limit > 500:
            raise ValueError(
                "Limit must be between 1 and 500."
            )

        if offset < 0:
            raise ValueError(
                "Offset must be non-negative."
            )

        statement = select(DataSource)

        if category is not None:

            statement = statement.where(
                DataSource.category == category
            )

        if country_code is not None:

            statement = statement.where(
                DataSource.country_code
                == country_code
            )

        if enabled is not None:

            statement = statement.where(
                DataSource.is_enabled == enabled
            )

        statement = (
            statement
            .order_by(
                DataSource.priority.asc(),
                DataSource.code.asc(),
            )
            .offset(offset)
            .limit(limit)
        )

        return list(
            self.session.scalars(statement).all()
        )


    def list_variables(
        self,
        source_id: UUID,
    ) -> list[SourceVariable]:

        statement = (
            select(SourceVariable)
            .where(
                SourceVariable.source_id
                == source_id
            )
            .order_by(
                SourceVariable.code.asc()
            )
        )

        return list(
            self.session.scalars(statement).all()
        )


    def set_enabled(
        self,
        source: DataSource,
        enabled: bool,
    ) -> DataSource:

        source.is_enabled = enabled

        self.session.flush()

        return source


    def list_sources_with_variables(
        self,
    ) -> list[DataSource]:
        '''
        Retrieve registered sources together
        with their source variables.

        Disabled sources remain included so
        discovery can document exclusion reasons.
        '''

        from sqlalchemy.orm import joinedload

        statement = (
            select(DataSource)
            .options(
                joinedload(DataSource.variables)
            )
            .order_by(
                DataSource.priority.asc(),
                DataSource.code.asc(),
            )
        )

        return list(
            self.session.scalars(
                statement
            ).unique().all()
        )

