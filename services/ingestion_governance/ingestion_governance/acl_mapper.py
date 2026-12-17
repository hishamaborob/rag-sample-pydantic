"""Resolves a document's ACL roles from front matter, with a folder-based fallback.

Front matter's explicit `acl_roles` always wins. The folder fallback exists
so a file that omits it (or a future doc under a new path) still gets a
sane, auditable default instead of silently becoming unreadable or
world-readable.
"""

from __future__ import annotations

from typing import Any, get_args

from contracts import Role

_FOLDER_ROLE_DEFAULTS: dict[str, list[Role]] = {
    "public": ["public"],
    "hr": ["employee", "hr"],
    "finance": ["employee", "finance"],
    "engineering": ["employee", "engineering"],
}

_VALID_ROLES = set(get_args(Role))


def resolve_acl_roles(front_matter: dict[str, Any], relative_path: str) -> list[Role]:
    raw_roles = front_matter.get("acl_roles")
    if raw_roles:
        return [_validate_role(role, relative_path) for role in raw_roles]

    folder = relative_path.split("/", 1)[0]
    default = _FOLDER_ROLE_DEFAULTS.get(folder)
    if default is None:
        raise ValueError(
            f"cannot resolve ACL roles for '{relative_path}': no front-matter acl_roles "
            f"and no folder default for '{folder}'"
        )
    return default


def _validate_role(value: str, relative_path: str) -> Role:
    if value not in _VALID_ROLES:
        raise ValueError(f"invalid ACL role {value!r} in front matter of '{relative_path}'")
    return value  # type: ignore[return-value]
