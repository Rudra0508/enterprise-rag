# tests/unit/test_roles.py
import pytest

from enterprise_rag.core.roles import Role, has_at_least
from enterprise_rag.services.workspaces import slugify


@pytest.mark.parametrize(
    ("role", "minimum", "expected"),
    [
        ("admin", Role.ADMIN, True),
        ("admin", Role.EDITOR, True),
        ("admin", Role.VIEWER, True),
        ("editor", Role.ADMIN, False),
        ("editor", Role.EDITOR, True),
        ("editor", Role.VIEWER, True),
        ("viewer", Role.ADMIN, False),
        ("viewer", Role.EDITOR, False),
        ("viewer", Role.VIEWER, True),
    ],
)
def test_role_hierarchy(role, minimum, expected):
    assert has_at_least(role, minimum) is expected


def test_unknown_role_is_rejected():
    with pytest.raises(ValueError):
        has_at_least("owner", Role.VIEWER)


def test_slugify():
    assert slugify("Acme Corp!") == "acme-corp"
    assert slugify("  --  ") == "workspace"
    assert slugify("Ünïcode Name") == "n-code-name"
