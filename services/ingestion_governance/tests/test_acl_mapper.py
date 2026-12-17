import pytest
from ingestion_governance.acl_mapper import resolve_acl_roles


def test_explicit_front_matter_roles_win() -> None:
    roles = resolve_acl_roles({"acl_roles": ["engineering"]}, "finance/some_doc.md")
    assert roles == ["engineering"]


def test_folder_fallback_when_front_matter_omits_roles() -> None:
    assert resolve_acl_roles({}, "hr/onboarding_runbook.md") == ["employee", "hr"]
    assert resolve_acl_roles({}, "public/company_overview.md") == ["public"]


def test_invalid_role_raises() -> None:
    with pytest.raises(ValueError, match="invalid ACL role"):
        resolve_acl_roles({"acl_roles": ["contractor"]}, "hr/x.md")


def test_unknown_folder_without_front_matter_raises() -> None:
    with pytest.raises(ValueError, match="cannot resolve ACL roles"):
        resolve_acl_roles({}, "legal/x.md")
