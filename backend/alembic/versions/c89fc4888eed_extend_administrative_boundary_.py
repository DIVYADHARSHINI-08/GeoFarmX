"""extend administrative boundary provenance and hierarchy"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "c89fc4888eed"
down_revision = "fe4215d120cb"
branch_labels = None
depends_on = None


def upgrade() -> None:

    datasets = "administrative_boundary_datasets"
    boundaries = "administrative_boundaries"

    op.add_column(
        datasets,
        sa.Column(
            "bundle_version",
            sa.String(100),
            nullable=True,
        ),
    )

    op.add_column(
        datasets,
        sa.Column(
            "license_status",
            sa.String(30),
            nullable=False,
            server_default=sa.text("'unknown'"),
        ),
    )

    op.add_column(
        datasets,
        sa.Column(
            "license_checked_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
    )

    op.add_column(
        datasets,
        sa.Column(
            "validation_status",
            sa.String(30),
            nullable=False,
            server_default=sa.text("'pending'"),
        ),
    )

    op.add_column(
        datasets,
        sa.Column(
            "provenance",
            postgresql.JSONB(),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
    )

    op.create_check_constraint(
        op.f("ck_administrative_boundary_datasets_valid_license_status"),
        datasets,
        "license_status IN "
        "('unknown', 'permitted', 'restricted', 'prohibited')",
    )

    op.create_check_constraint(
        op.f("ck_administrative_boundary_datasets_valid_validation_status"),
        datasets,
        "validation_status IN "
        "('pending', 'validated', 'rejected')",
    )

    op.create_check_constraint(
        op.f("ck_administrative_boundary_datasets_active_approved"),
        datasets,
        "NOT is_active OR ("
        "license_status = 'permitted' "
        "AND license_checked_at IS NOT NULL "
        "AND validation_status = 'validated'"
        ")",
    )

    op.create_check_constraint(
        op.f("ck_administrative_boundary_datasets_valid_provenance"),
        datasets,
        "jsonb_typeof(provenance) = 'object'",
    )

    op.add_column(
        boundaries,
        sa.Column(
            "parent_boundary_id",
            sa.Uuid(as_uuid=True),
            nullable=True,
        ),
    )

    for name, size in [
        ("source_object_id", 150),
        ("source_state_code", 50),
        ("source_district_code", 50),
    ]:

        op.add_column(
            boundaries,
            sa.Column(
                name,
                sa.String(size),
                nullable=True,
            ),
        )

    for name in [
        "source_properties",
        "feature_metadata",
    ]:

        op.add_column(
            boundaries,
            sa.Column(
                name,
                postgresql.JSONB(),
                nullable=False,
                server_default=sa.text("'{}'::jsonb"),
            ),
        )

    for name in [
        "geometry_repaired",
        "classification_review_required",
        "is_lookup_candidate",
    ]:

        op.add_column(
            boundaries,
            sa.Column(
                name,
                sa.Boolean(),
                nullable=False,
                server_default=sa.false(),
            ),
        )

    op.add_column(
        boundaries,
        sa.Column(
            "quality_status",
            sa.String(30),
            nullable=False,
            server_default=sa.text("'pending'"),
        ),
    )

    op.create_foreign_key(
        "fk_admin_boundary_parent",
        boundaries,
        boundaries,
        ["parent_boundary_id"],
        ["id"],
        ondelete="RESTRICT",
    )

    op.create_index(
        "ix_admin_boundaries_parent_id",
        boundaries,
        ["parent_boundary_id"],
        unique=False,
    )

    op.create_check_constraint(
        op.f("ck_administrative_boundaries_parent_not_self"),
        boundaries,
        "parent_boundary_id IS NULL "
        "OR parent_boundary_id <> id",
    )

    op.create_check_constraint(
        op.f("ck_administrative_boundaries_valid_quality_status"),
        boundaries,
        "quality_status IN ("
        "'pending', "
        "'validated_candidate', "
        "'validated', "
        "'classification_review', "
        "'rejected'"
        ")",
    )

    op.create_check_constraint(
        op.f("ck_administrative_boundaries_lookup_candidate_valid"),
        boundaries,
        "NOT is_lookup_candidate OR ("
        "NOT classification_review_required "
        "AND quality_status IN "
        "('validated_candidate', 'validated')"
        ")",
    )

    op.create_check_constraint(
        op.f("ck_administrative_boundaries_valid_source_properties"),
        boundaries,
        "jsonb_typeof(source_properties) = 'object'",
    )

    op.create_check_constraint(
        op.f("ck_administrative_boundaries_valid_feature_metadata"),
        boundaries,
        "jsonb_typeof(feature_metadata) = 'object'",
    )


def downgrade() -> None:

    datasets = "administrative_boundary_datasets"
    boundaries = "administrative_boundaries"

    for name in [
        "valid_feature_metadata",
        "valid_source_properties",
        "lookup_candidate_valid",
        "valid_quality_status",
        "parent_not_self",
    ]:

        op.drop_constraint(
            op.f(f"ck_administrative_boundaries_{name}"),
            boundaries,
            type_="check",
        )

    op.drop_index(
        "ix_admin_boundaries_parent_id",
        table_name=boundaries,
    )

    op.drop_constraint(
        "fk_admin_boundary_parent",
        boundaries,
        type_="foreignkey",
    )

    for name in [
        "quality_status",
        "is_lookup_candidate",
        "classification_review_required",
        "geometry_repaired",
        "feature_metadata",
        "source_properties",
        "source_district_code",
        "source_state_code",
        "source_object_id",
        "parent_boundary_id",
    ]:

        op.drop_column(boundaries, name)

    for name in [
        "valid_provenance",
        "active_approved",
        "valid_validation_status",
        "valid_license_status",
    ]:

        op.drop_constraint(
            op.f(f"ck_administrative_boundary_datasets_{name}"),
            datasets,
            type_="check",
        )

    for name in [
        "provenance",
        "validation_status",
        "license_checked_at",
        "license_status",
        "bundle_version",
    ]:

        op.drop_column(datasets, name)

