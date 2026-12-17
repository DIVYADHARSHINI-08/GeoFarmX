import argparse

from sqlalchemy import text

from sqlalchemy.orm import Session

from app.services.source_registry.catalogue import (
    build_catalogue,
)

from app.services.source_registry.mapping import (
    map_source_metadata,
    map_source_variables,
)

from app.services.source_registry.registry import (
    SourceRegistryService,
)


def validate_catalogue():

    catalogue = build_catalogue()

    codes = [
        source.source_code
        for source in catalogue
    ]

    if len(codes) != len(set(codes)):

        raise ValueError(
            "Duplicate source codes in catalogue."
        )

    for metadata in catalogue:

        map_source_metadata(metadata)

        map_source_variables(metadata)

    return catalogue


def seed_catalogue(
    session: Session,
) -> tuple[int, int]:

    service = SourceRegistryService(
        session
    )

    catalogue = validate_catalogue()

    created = 0

    skipped = 0

    for metadata in catalogue:

        existing = (
            service.repository.get_by_code(
                metadata.source_code
            )
        )

        if existing is not None:

            print(
                f"SKIP: {metadata.source_code} "
                "(already registered)"
            )

            skipped += 1

            continue

        source = service.register(metadata)

        print(
            f"CREATED: {source.code}"
        )

        created += 1

    return created, skipped


def main() -> int:

    parser = argparse.ArgumentParser(
        description=(
            "GeoFarmX Source Registry "
            "Catalogue Seeder"
        )
    )

    parser.add_argument(
        "--apply",
        action="store_true",
        help=(
            "Persist catalogue candidates "
            "in the local development database."
        ),
    )

    args = parser.parse_args()

    catalogue = validate_catalogue()

    print("\nGeoFarmX Source Registry Catalogue")

    print("=" * 45)

    for source in catalogue:

        print(
            f"{source.source_code} | "
            f"{source.category.value} | "
            f"{source.access_method.value} | "
            f"{len(source.variables)} variables"
        )

    print(
        f"\nTotal dataset candidates: "
        f"{len(catalogue)}"
    )

    if not args.apply:

        print(
            "\nDry run completed successfully."
        )

        print(
            "No database changes were made."
        )

        print(
            "Use --apply to register the candidates."
        )

        return 0

    from app.db.session import get_engine

    engine = get_engine()

    if engine.dialect.name != "postgresql":

        raise RuntimeError(
            "PostgreSQL is required."
        )

    if engine.url.host not in {
        "localhost",
        "127.0.0.1",
        "::1",
    }:

        raise RuntimeError(
            "Catalogue seeding is restricted "
            "to the local development database."
        )

    with Session(engine) as session:

        with session.begin():

            database_name = session.scalar(
                text("SELECT current_database()")
            )

            database_user = session.scalar(
                text("SELECT current_user")
            )

            if database_name != "geofarmx":

                raise RuntimeError(
                    "Unexpected database name."
                )

            if database_user != "geofarmx_app":

                raise RuntimeError(
                    "Unexpected database user."
                )

            created, skipped = seed_catalogue(
                session
            )

    print("\nCatalogue registration completed.")

    print(f"Created: {created}")

    print(f"Skipped: {skipped}")

    print(
        "New sources are disabled candidates."
    )

    return 0


if __name__ == "__main__":

    raise SystemExit(main())