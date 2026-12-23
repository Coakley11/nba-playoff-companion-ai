"""Nobody gets an administrator's rights, profile or data by registering a look-alike email address."""

import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))
import suite_auth  # noqa: E402
import suite_storage_config  # noqa: E402
import suite_storage_supabase  # noqa: E402
from suite_workspace import can_show_developer_tools  # noqa: E402
from suite_workspace_registry import is_admin_user, workspace_access_allowed  # noqa: E402

OWNER = ("uid-owner", "coakley11@owner.example")
DANIEL = ("uid-daniel", "daniel.cohen11@owner.example")


@pytest.fixture(autouse=True)
def cloud(monkeypatch):
    """Sign-in on, with an in-memory stand-in for the profile binding table (first claim wins)."""
    bound: dict[str, str] = {}

    def claim(external_id, *, auth_user_id, email=""):
        return bound.setdefault(external_id, auth_user_id) == auth_user_id

    monkeypatch.delenv("SUITE_ADMIN_EMAILS", raising=False)
    monkeypatch.delenv("SUITE_PROFILE_EMAILS", raising=False)
    monkeypatch.setattr(suite_auth, "is_auth_enabled", lambda: True)
    monkeypatch.setattr(suite_storage_config, "get_cloud_config", lambda: object())
    monkeypatch.setattr(suite_storage_supabase, "claim_profile_binding", claim)
    return bound


def sign_in(uid, email):
    session: dict = {}
    suite_auth._apply_authenticated_user(session, {"id": uid, "email": email})
    return session


class St:
    def __init__(self, session):
        self.session_state, self.query_params = session, {"dev": "1"}


def test_the_real_accounts_are_administrators():
    for who in (OWNER, DANIEL):
        s = sign_in(*who)
        assert is_admin_user(session_state=s) and can_show_developer_tools(st=St(s))


@pytest.mark.parametrize("email", [
    "coakley11@evil.example", "COAKLEY11@evil.example", "daniel.cohen11@evil.example", "coakley11@owner.example.evil.example"])
def test_the_same_name_at_another_domain_is_an_ordinary_user(email):
    sign_in(*OWNER)
    sign_in(*DANIEL)
    s = sign_in("uid-attacker", email)
    assert not is_admin_user(session_state=s)
    assert not can_show_developer_tools(st=St(s))
    profile = suite_auth.resolve_auth_external_id(s)
    assert profile not in ("coakley11", "daniel")
    for private in ("coakley11", "daniel", "ariel", "guest"):
        assert not workspace_access_allowed(private, session_state=s)
    assert workspace_access_allowed(profile, session_state=s)


@pytest.mark.parametrize("email", ["danielle@fan.example", "mcdaniels@fan.example", "daniel@fan.example", "ariel@fan.example",
                                   "gabrielariel@fan.example", "guest@fan.example"])
def test_names_that_contain_daniel_or_ariel_do_not_open_their_profiles(email):
    s = sign_in("uid-fan", email)
    assert suite_auth.resolve_auth_external_id(s) not in ("daniel", "ariel", "guest", "coakley11")
    assert not is_admin_user(session_state=s) and not workspace_access_allowed("daniel", session_state=s)


def test_two_people_with_the_same_name_never_share_a_profile():
    a, b = sign_in("uid-a", "sam@one.example"), sign_in("uid-b", "sam@two.example")
    pa, pb = (suite_auth.resolve_auth_external_id(s) for s in (a, b))
    assert pa != pb
    assert not workspace_access_allowed(pa, session_state=b) and not workspace_access_allowed(pb, session_state=a)


def test_an_exact_address_list_blocks_even_a_first_claim(monkeypatch):
    monkeypatch.setenv("SUITE_ADMIN_EMAILS", "coakley11@owner.example, daniel.cohen11@owner.example")
    early = sign_in("uid-attacker", "coakley11@evil.example")  # signs in before the owner ever has
    assert not is_admin_user(session_state=early)


def test_forged_session_values_do_not_grant_admin():
    s = sign_in("uid-fan", "fan@fan.example")
    assert not is_admin_user(session_state=s, email="coakley11@owner.example", external_id="coakley11")
    s["_suite_active_workspace_id"] = "daniel"
    assert not is_admin_user(session_state=s)
    assert not is_admin_user(session_state={}) and not is_admin_user(session_state={"_suite_auth_user_email": OWNER[1]})


def test_the_next_person_on_the_same_browser_starts_clean():
    s = sign_in(*OWNER)
    s["_suite_owned_workspace_id"] = "coakley11"
    suite_auth._apply_authenticated_user(s, {"id": "uid-fan", "email": "fan@fan.example"})
    assert not is_admin_user(session_state=s) and s.get("_suite_owned_workspace_id") != "coakley11"


def test_basketball_state_does_not_pass_to_the_next_account():
    from nba_persistent_state import build_nba_disk_state, start_clean_for_new_account

    s = sign_in("uid-a", "ann@fan.example")
    st = St(s)
    assert not start_clean_for_new_account(st)
    s.update(companion_profile={"team": "BOS"}, fantasy_saved_drafts=[1], fantasy_mock_draft={"x": 1}, ami_said=("q", []),
             companion_team="BOS", unrelated="keep", fantasy_strategies={"my-x": {}},
             fantasy_preferred_strategy="my-x", lab_result={"rows": []})
    assert build_nba_disk_state(st)["fantasy_strategies"] == {"my-x": {}}  # kept with the account
    assert not start_clean_for_new_account(st) and s["companion_team"] == "BOS"
    suite_auth._apply_authenticated_user(s, {"id": "uid-b", "email": "bob@fan.example"})
    assert start_clean_for_new_account(st)
    assert not {"companion_profile", "fantasy_saved_drafts", "fantasy_mock_draft", "ami_said", "companion_team",
                "fantasy_strategies", "fantasy_preferred_strategy", "lab_result"} & set(s)
    assert s["unrelated"] == "keep" and "companion_profile" not in build_nba_disk_state(st)
