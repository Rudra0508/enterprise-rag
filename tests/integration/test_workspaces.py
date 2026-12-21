# tests/integration/test_workspaces.py
import uuid

import pytest

from enterprise_rag.core.config import settings
from enterprise_rag.main import app
from enterprise_rag.rag.vector_store import get_vector_store

BASE = "/api/v1"
PASSWORD = "Tr1cky-Horse-Battery"


def register(client, outbox, email, verify=True):
    """Sign up (and optionally verify and log in). Returns auth headers or None."""
    r = client.post(
        f"{BASE}/auth/signup",
        json={"email": email, "password": PASSWORD, "display_name": email.split("@")[0]},
    )
    assert r.status_code == 202
    if not verify:
        return None
    sent_to, code = outbox["otp"][-1]
    assert sent_to == email
    r = client.post(f"{BASE}/auth/verify-email", json={"email": email, "otp": code})
    assert r.status_code == 200
    r = client.post(f"{BASE}/auth/login", json={"email": email, "password": PASSWORD})
    assert r.status_code == 200
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture
def alice(client, outbox):
    return register(client, outbox, "alice@example.com")


@pytest.fixture
def bob(client, outbox):
    return register(client, outbox, "bob@example.com")


def create_workspace(client, headers, name="Acme"):
    r = client.post(f"{BASE}/workspaces", json={"name": name}, headers=headers)
    assert r.status_code == 201, r.text
    return r.json()


def add_member(client, headers, workspace_id, email, role="viewer"):
    return client.post(
        f"{BASE}/workspaces/{workspace_id}/members",
        json={"email": email, "role": role},
        headers=headers,
    )


def user_id_of(client, headers):
    return client.get(f"{BASE}/users/me", headers=headers).json()["id"]


def create_kb(client, headers, workspace_id, name="Policies"):
    return client.post(
        f"{BASE}/workspaces/{workspace_id}/knowledge-bases",
        json={"name": name, "description": "HR documents"},
        headers=headers,
    )


# ------------------------------------------------------------------ basics


def test_creator_becomes_admin_and_sees_workspace(client, alice):
    ws = create_workspace(client, alice, "Alice Co")
    assert ws["role"] == "admin"
    assert ws["slug"].startswith("alice-co-")

    listed = client.get(f"{BASE}/workspaces", headers=alice).json()
    assert [(w["name"], w["role"]) for w in listed] == [("Alice Co", "admin")]

    members = client.get(f"{BASE}/workspaces/{ws['id']}/members", headers=alice).json()
    assert len(members) == 1
    assert members[0]["email"] == "alice@example.com"
    assert members[0]["role"] == "admin"
    assert "password" not in str(members)


def test_endpoints_require_login(client):
    assert client.get(f"{BASE}/workspaces").status_code == 401
    assert client.post(f"{BASE}/workspaces", json={"name": "x"}).status_code == 401


def test_workspace_creation_limit(client, alice, monkeypatch):
    monkeypatch.setattr(settings, "max_workspaces_per_user", 2)
    create_workspace(client, alice, "One")
    create_workspace(client, alice, "Two")
    r = client.post(f"{BASE}/workspaces", json={"name": "Three"}, headers=alice)
    assert r.status_code == 403


# --------------------------------------------------------------- isolation


def test_users_cannot_touch_each_others_workspaces(client, alice, bob):
    ws_a = create_workspace(client, alice, "Alice Co")
    ws_b = create_workspace(client, bob, "Bob Co")

    for path in ("", "/members", "/knowledge-bases"):
        assert client.get(f"{BASE}/workspaces/{ws_a['id']}{path}", headers=bob).status_code == 403
        assert client.get(f"{BASE}/workspaces/{ws_b['id']}{path}", headers=alice).status_code == 403

    assert create_kb(client, bob, ws_a["id"]).status_code == 403
    assert add_member(client, bob, ws_a["id"], "bob@example.com", "admin").status_code == 403

    # each user only ever sees their own workspace in the list
    assert [w["name"] for w in client.get(f"{BASE}/workspaces", headers=alice).json()] == [
        "Alice Co"
    ]
    assert [w["name"] for w in client.get(f"{BASE}/workspaces", headers=bob).json()] == ["Bob Co"]


def test_unknown_workspace_gives_same_403(client, alice):
    r = client.get(f"{BASE}/workspaces/{uuid.uuid4()}", headers=alice)
    assert r.status_code == 403


def test_knowledge_base_id_from_another_workspace_is_not_found(client, alice):
    ws1 = create_workspace(client, alice, "First")
    ws2 = create_workspace(client, alice, "Second")
    kb = create_kb(client, alice, ws1["id"]).json()
    r = client.get(f"{BASE}/workspaces/{ws2['id']}/knowledge-bases/{kb['id']}", headers=alice)
    assert r.status_code == 404


# ------------------------------------------------------------------- roles


def test_role_permissions(client, outbox, alice, bob):
    ws = create_workspace(client, alice)
    wid = ws["id"]
    bob_id = user_id_of(client, bob)
    carol = register(client, outbox, "carol@example.com")

    r = add_member(client, alice, wid, "bob@example.com", "viewer")
    assert r.status_code == 201
    assert r.json()["role"] == "viewer"

    # viewer: can read, cannot write or manage
    assert client.get(f"{BASE}/workspaces/{wid}/knowledge-bases", headers=bob).status_code == 200
    assert create_kb(client, bob, wid).status_code == 403
    assert add_member(client, bob, wid, "carol@example.com").status_code == 403
    r = client.patch(
        f"{BASE}/workspaces/{wid}/members/{bob_id}", json={"role": "admin"}, headers=bob
    )
    assert r.status_code == 403

    # promote to editor: can write knowledge bases, still cannot manage members
    r = client.patch(
        f"{BASE}/workspaces/{wid}/members/{bob_id}", json={"role": "editor"}, headers=alice
    )
    assert r.status_code == 200
    assert create_kb(client, bob, wid).status_code == 201
    assert add_member(client, bob, wid, "carol@example.com").status_code == 403

    # promote to admin: can manage members
    client.patch(f"{BASE}/workspaces/{wid}/members/{bob_id}", json={"role": "admin"}, headers=alice)
    assert add_member(client, bob, wid, "carol@example.com").status_code == 201
    assert client.get(f"{BASE}/workspaces/{wid}", headers=carol).json()["role"] == "viewer"


def test_cannot_remove_or_demote_the_last_admin(client, alice, bob):
    ws = create_workspace(client, alice)
    wid = ws["id"]
    alice_id = user_id_of(client, alice)

    r = client.patch(
        f"{BASE}/workspaces/{wid}/members/{alice_id}", json={"role": "viewer"}, headers=alice
    )
    assert r.status_code == 409
    r = client.delete(f"{BASE}/workspaces/{wid}/members/{alice_id}", headers=alice)
    assert r.status_code == 409

    # once there is a second admin, the first can step down
    add_member(client, alice, wid, "bob@example.com", "admin")
    r = client.patch(
        f"{BASE}/workspaces/{wid}/members/{alice_id}", json={"role": "viewer"}, headers=alice
    )
    assert r.status_code == 200


def test_members_can_leave_but_not_remove_others(client, alice, bob):
    ws = create_workspace(client, alice)
    wid = ws["id"]
    alice_id = user_id_of(client, alice)
    bob_id = user_id_of(client, bob)
    add_member(client, alice, wid, "bob@example.com", "viewer")

    r = client.delete(f"{BASE}/workspaces/{wid}/members/{alice_id}", headers=bob)
    assert r.status_code == 403

    r = client.delete(f"{BASE}/workspaces/{wid}/members/{bob_id}", headers=bob)
    assert r.status_code == 200
    assert client.get(f"{BASE}/workspaces/{wid}", headers=bob).status_code == 403


def test_admin_can_remove_a_member(client, alice, bob):
    ws = create_workspace(client, alice)
    wid = ws["id"]
    bob_id = user_id_of(client, bob)
    add_member(client, alice, wid, "bob@example.com", "editor")

    r = client.delete(f"{BASE}/workspaces/{wid}/members/{bob_id}", headers=alice)
    assert r.status_code == 200
    assert client.get(f"{BASE}/workspaces/{wid}/members", headers=bob).status_code == 403


def test_add_member_errors(client, outbox, alice, bob):
    ws = create_workspace(client, alice)
    wid = ws["id"]

    assert add_member(client, alice, wid, "nobody@example.com").status_code == 404

    register(client, outbox, "unverified@example.com", verify=False)
    assert add_member(client, alice, wid, "unverified@example.com").status_code == 404

    assert add_member(client, alice, wid, "bob@example.com").status_code == 201
    assert add_member(client, alice, wid, "bob@example.com").status_code == 409

    assert add_member(client, alice, wid, "bob@example.com", "owner").status_code == 422


# ---------------------------------------------------------- knowledge bases


def test_knowledge_base_lifecycle(client, alice):
    ws = create_workspace(client, alice)
    wid = ws["id"]

    r = create_kb(client, alice, wid, "Policies")
    assert r.status_code == 201
    kb = r.json()
    assert kb["archived"] is False
    assert kb["workspace_id"] == wid

    assert create_kb(client, alice, wid, "Policies").status_code == 409

    r = client.patch(
        f"{BASE}/workspaces/{wid}/knowledge-bases/{kb['id']}",
        json={"name": "HR Policies"},
        headers=alice,
    )
    assert r.status_code == 200
    assert r.json()["name"] == "HR Policies"

    r = client.post(f"{BASE}/workspaces/{wid}/knowledge-bases/{kb['id']}/archive", headers=alice)
    assert r.status_code == 200
    assert r.json()["archived"] is True

    default_list = client.get(f"{BASE}/workspaces/{wid}/knowledge-bases", headers=alice).json()
    assert default_list == []
    with_archived = client.get(
        f"{BASE}/workspaces/{wid}/knowledge-bases?include_archived=true", headers=alice
    ).json()
    assert [k["name"] for k in with_archived] == ["HR Policies"]

    r = client.patch(
        f"{BASE}/workspaces/{wid}/knowledge-bases/{kb['id']}",
        json={"name": "Renamed"},
        headers=alice,
    )
    assert r.status_code == 409


def test_admin_can_rename_and_delete_workspace(client, alice):
    ws = create_workspace(client, alice, "Old name")
    renamed = client.patch(
        f"{BASE}/workspaces/{ws['id']}", json={"name": "New name"}, headers=alice
    )
    assert renamed.status_code == 200, renamed.text
    assert renamed.json()["name"] == "New name"

    class EmptyStore:
        def delete_document(self, _document_id):
            pass

    app.dependency_overrides[get_vector_store] = lambda: EmptyStore()
    removed = client.delete(f"{BASE}/workspaces/{ws['id']}", headers=alice)
    assert removed.status_code == 200, removed.text
    assert client.get(f"{BASE}/workspaces/{ws['id']}", headers=alice).status_code == 403


def test_non_admin_cannot_rename_or_delete_workspace(client, alice, bob):
    ws = create_workspace(client, alice)
    add_member(client, alice, ws["id"], "bob@example.com", "editor")
    assert (
        client.patch(
            f"{BASE}/workspaces/{ws['id']}", json={"name": "Changed"}, headers=bob
        ).status_code
        == 403
    )
    assert client.delete(f"{BASE}/workspaces/{ws['id']}", headers=bob).status_code == 403


def test_knowledge_base_can_be_deleted(client, alice):
    ws = create_workspace(client, alice)
    kb = create_kb(client, alice, ws["id"]).json()
    removed = client.delete(
        f"{BASE}/workspaces/{ws['id']}/knowledge-bases/{kb['id']}", headers=alice
    )
    assert removed.status_code == 200, removed.text
    assert (
        client.get(
            f"{BASE}/workspaces/{ws['id']}/knowledge-bases/{kb['id']}", headers=alice
        ).status_code
        == 404
    )


def test_same_knowledge_base_name_allowed_in_different_workspaces(client, alice, bob):
    ws_a = create_workspace(client, alice, "A")
    ws_b = create_workspace(client, bob, "B")
    assert create_kb(client, alice, ws_a["id"], "Policies").status_code == 201
    assert create_kb(client, bob, ws_b["id"], "Policies").status_code == 201
