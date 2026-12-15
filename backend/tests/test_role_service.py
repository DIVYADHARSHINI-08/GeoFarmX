"""
Unit tests for the GeoFarmX role repository
and application service.
"""

from unittest.mock import Mock
from uuid import uuid4

import pytest

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Role

from app.repositories.role_repository import (
    RoleRepository,
)

from app.services.role_service import (
    RoleService,
    RoleNotFoundError,
)


@pytest.fixture
def repository():
    """Provide a mocked role repository."""

    return Mock(spec=RoleRepository)


@pytest.fixture
def service(repository):
    """Provide the application service."""

    return RoleService(repository)


def test_normalize_role_code(service):
    """Role codes should be normalized consistently."""

    result = service.normalize_code(" FARMER ")

    assert result == "farmer"


def test_empty_role_code_rejected(service, repository):
    """Empty role codes must be rejected."""

    with pytest.raises(
        ValueError,
        match="Role code cannot be empty",
    ):
        service.find_by_code("   ")

    repository.get_by_code.assert_not_called()


def test_find_existing_role(service, repository):
    """The service should retrieve an existing role."""

    role = Role(
        code="farmer",
        name="Farmer",
    )

    repository.get_by_code.return_value = role

    result = service.find_by_code(" FARMER ")

    assert result is role

    repository.get_by_code.assert_called_once_with(
        "farmer"
    )


def test_find_missing_role(service, repository):
    """Optional role lookup should return None."""

    repository.get_by_code.return_value = None

    result = service.find_by_code("unknown")

    assert result is None


def test_require_existing_role(service, repository):
    """Required role lookup should return the role."""

    role = Role(
        code="farmer",
        name="Farmer",
    )

    repository.get_by_code.return_value = role

    result = service.require_role("farmer")

    assert result is role


def test_require_missing_role(service, repository):
    """Missing required roles should raise an error."""

    repository.get_by_code.return_value = None

    with pytest.raises(
        RoleNotFoundError,
        match="unknown",
    ):
        service.require_role("unknown")


def test_list_roles(service, repository):
    """The service should retrieve available roles."""

    roles = [
        Role(
            code="admin",
            name="Administrator",
        ),
        Role(
            code="farmer",
            name="Farmer",
        ),
    ]

    repository.list_all.return_value = roles

    result = service.list_roles()

    assert result == roles

    repository.list_all.assert_called_once()


def test_repository_get_by_id():
    """Verify repository lookup by primary key."""

    session = Mock(spec=Session)

    repository = RoleRepository(session)

    role_id = uuid4()

    role = Role(
        id=role_id,
        code="farmer",
        name="Farmer",
    )

    session.get.return_value = role

    result = repository.get_by_id(role_id)

    assert result is role

    session.get.assert_called_once_with(
        Role,
        role_id,
    )


def test_repository_get_by_code():
    """Verify repository query construction."""

    session = Mock(spec=Session)

    repository = RoleRepository(session)

    role = Role(
        code="farmer",
        name="Farmer",
    )

    session.scalar.return_value = role

    result = repository.get_by_code("farmer")

    assert result is role

    session.scalar.assert_called_once()

    actual_statement = (
        session.scalar.call_args.args[0]
    )

    expected_statement = select(Role).where(
        Role.code == "farmer"
    )

    assert actual_statement.compare(
        expected_statement
    )

    session.commit.assert_not_called()

    session.close.assert_not_called()


def test_repository_list_all():
    """Verify role listing and query ordering."""

    session = Mock(spec=Session)

    repository = RoleRepository(session)

    roles = [
        Role(
            code="admin",
            name="Administrator",
        ),
        Role(
            code="farmer",
            name="Farmer",
        ),
    ]

    session.scalars.return_value.all.return_value = roles

    result = repository.list_all()

    assert result == roles

    session.scalars.assert_called_once()

    actual_statement = (
        session.scalars.call_args.args[0]
    )

    expected_statement = select(Role).order_by(
        Role.code
    )

    assert actual_statement.compare(
        expected_statement
    )