# src/enterprise_rag/core/roles.py
from enum import StrEnum


class Role(StrEnum):
    VIEWER = "viewer"
    EDITOR = "editor"
    ADMIN = "admin"


_RANK = {Role.VIEWER: 1, Role.EDITOR: 2, Role.ADMIN: 3}


def has_at_least(role: Role | str, minimum: Role) -> bool:
    """True if `role` is the same as or higher than `minimum`."""
    return _RANK[Role(role)] >= _RANK[minimum]
