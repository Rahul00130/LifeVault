"""Phase 12 family management and authorization tests."""

from fastapi.testclient import TestClient

from app.api.v1.family import router
from test_zzz_vault import browser, environment
from test_zzzz_asset_lifecycle import created, request
from test_zzzzz_finance import finance_app


def test_family_group_lifecycle(finance_app):
    app, settings, auth = finance_app
    from fastapi import FastAPI

    api = app.app.app
    assert isinstance(api, FastAPI)
    registered_paths = api.openapi()["paths"]
    for expected_route in router.routes:
        for method in expected_route.methods:
            assert method.lower() in registered_paths.get(
                expected_route.path, {}
            ), f"Missing route: {method} {expected_route.path}"

    owner = browser(app, auth.mail_directory)
    stranger = browser(app, auth.mail_directory)

    root = "/family/groups"

    assert created(
        request(owner, "GET", root)
    )["items"] == []

    assert owner.client.post(
        "/api/v1/family/groups",
        json={"name": "Missing CSRF"},
    ).status_code == 403

    assert request(
        owner, "POST", root, {"name": " "}
    ).status_code == 422

    response = request(
        owner, "POST", root,
        {"name": "Synthetic Family"},
    )

    assert response.status_code == 201
    assert "no-store" in response.headers["cache-control"]

    group = response.json()
    identifier = group["id"]
    path = root + "/" + identifier

    assert group["name"] == "Synthetic Family"
    assert group["role"] == "owner"

    assert created(
        request(owner, "GET", path)
    )["id"] == identifier

    assert request(
        stranger, "GET", path
    ).status_code == 404

    assert created(
        request(stranger, "GET", root)
    )["items"] == []

    assert request(
        stranger, "PATCH", path,
        {"name": "Unauthorized"},
    ).status_code == 404

    renamed = created(
        request(owner, "PATCH", path,
                {"name": "Updated Family"})
    )

    assert renamed["name"] == "Updated Family"

    members = created(
        request(owner, "GET", path + "/members")
    )["items"]

    assert len(members) == 1
    assert members[0]["role"] == "owner"

    member_id = members[0]["id"]

    assert request(
        owner, "DELETE",
        path + "/members/" + member_id,
    ).status_code == 403

    assert request(
        owner, "POST", path + "/leave"
    ).status_code == 403

    assert request(
        stranger, "POST", path + "/archive"
    ).status_code == 404

    assert created(
        request(owner, "POST", path + "/archive")
    )["archived"]

    assert request(
        owner, "GET", path
    ).status_code == 404

    assert created(
        request(owner, "GET", root)
    )["items"] == []


def test_family_requires_authentication(finance_app):
    app, settings, auth = finance_app
    from fastapi import FastAPI

    api = app.app.app
    assert isinstance(api, FastAPI)
    registered_paths = api.openapi()["paths"]
    for expected_route in router.routes:
        for method in expected_route.methods:
            assert method.lower() in registered_paths.get(
                expected_route.path, {}
            ), f"Missing route: {method} {expected_route.path}"

    client = TestClient(app)
    try:
        response = client.get("/api/v1/family/groups")
        assert response.status_code == 401
    finally:
        client.close()

def family_test_setup(finance_app):
    from fastapi import FastAPI
    from test_z_authentication import Browser, onboard, login

    app, settings, auth = finance_app

    api = app.app.app
    assert isinstance(api, FastAPI)
    registered_paths = api.openapi()["paths"]
    for expected_route in router.routes:
        for method in expected_route.methods:
            assert method.lower() in registered_paths.get(
                expected_route.path, {}
            ), f"Missing route: {method} {expected_route.path}"

    def account():
        client = Browser(app)
        email = onboard(client, auth.mail_directory)
        assert login(client, email).status_code == 200
        return client, email

    return api, account


def test_family_invitation_security(finance_app):
    from uuid import UUID
    from app.models.family import FamilyInvitation

    api, account = family_test_setup(finance_app)

    owner, owner_email = account()
    recipient, recipient_email = account()
    stranger, stranger_email = account()

    root = "/family/groups"

    group = created(request(
        owner, "POST", root,
        {"name": "Invitation Security Family"}
    ))

    path = root + "/" + group["id"]
    invite_path = path + "/invitations"
    accept_path = "/family/invitations/accept"

    assert request(
        stranger, "GET", invite_path
    ).status_code == 404

    assert request(
        stranger, "POST", invite_path,
        {"email": recipient_email}
    ).status_code == 404

    assert request(
        owner, "POST", invite_path,
        {"email": "invalid-email"}
    ).status_code == 422

    assert request(
        owner, "POST", invite_path,
        {"email": recipient_email, "expires_hours": 169}
    ).status_code == 422

    invitation = created(request(
        owner, "POST", invite_path,
        {"email": recipient_email, "expires_hours": 48}
    ))

    token = invitation["token"]

    assert len(token) == 43
    assert invitation["delivery"] == "manual"

    rt = api.state.auth_runtime

    with rt.db() as db:
        row = db.get(
            FamilyInvitation,
            UUID(invitation["id"])
        )

        assert row is not None
        assert len(row.token_digest) == 32
        assert row.token_digest != token.encode()
        assert recipient_email.encode() not in row.invitee_ciphertext

        assert row.token_digest == rt.crypto.digest(
            "family_invitation", token
        )

        assert rt.crypto.open(
            row.owner_id,
            f"family/invitation/email/{row.id}",
            row.invitee_ciphertext,
        ) == recipient_email

    listed = created(request(
        owner, "GET", invite_path
    ))["items"]

    assert len(listed) == 1
    assert listed[0]["email"] == recipient_email
    assert listed[0]["status"] == "pending"
    assert "token" not in listed[0]
    assert "token_digest" not in listed[0]

    assert request(
        stranger, "POST", accept_path,
        {"token": token}
    ).status_code == 404

    assert request(
        recipient, "POST", accept_path,
        {"token": "invalid"}
    ).status_code == 422

    assert recipient.client.post(
        "/api/v1" + accept_path,
        json={"token": token}
    ).status_code == 403

    accepted = created(request(
        recipient, "POST", accept_path,
        {"token": token}
    ))

    assert accepted["accepted"] is True
    assert accepted["role"] == "member"
    assert accepted["family_group_id"] == group["id"]

    assert request(
        recipient, "POST", accept_path,
        {"token": token}
    ).status_code == 404

    assert created(request(
        recipient, "GET", path
    ))["role"] == "member"

    assert request(
        recipient, "GET", invite_path
    ).status_code == 403

    assert request(
        recipient, "POST", invite_path,
        {"email": stranger_email}
    ).status_code == 403

    assert request(
        recipient, "PATCH", path,
        {"name": "Unauthorized Rename"}
    ).status_code == 403

    listed = created(request(
        owner, "GET", invite_path
    ))["items"]

    assert listed[0]["status"] == "accepted"


def test_family_invitation_revocation_and_expiry(
    finance_app, monkeypatch
):
    from datetime import timedelta
    from app.services.sharing import invitations as module

    api, account = family_test_setup(finance_app)

    owner, _ = account()
    recipient, recipient_email = account()

    group = created(request(
        owner, "POST", "/family/groups",
        {"name": "Invitation Expiry Family"}
    ))

    path = "/family/groups/" + group["id"]
    invite_path = path + "/invitations"
    accept_path = "/family/invitations/accept"

    revoked = created(request(
        owner, "POST", invite_path,
        {"email": recipient_email}
    ))

    assert created(request(
        owner, "POST",
        invite_path + "/" + revoked["id"] + "/revoke"
    ))["revoked"] is True

    assert request(
        recipient, "POST", accept_path,
        {"token": revoked["token"]}
    ).status_code == 404

    expiring = created(request(
        owner, "POST", invite_path,
        {"email": recipient_email, "expires_hours": 1}
    ))

    future = module.now() + timedelta(hours=2)

    with monkeypatch.context() as patch:
        patch.setattr(module, "now", lambda: future)

        assert request(
            recipient, "POST", accept_path,
            {"token": expiring["token"]}
        ).status_code == 404

        rows = created(request(
            owner, "GET", invite_path
        ))["items"]

        statuses = {
            row["id"]: row["status"]
            for row in rows
        }

        assert statuses[revoked["id"]] == "revoked"
        assert statuses[expiring["id"]] == "expired"

    assert request(
        recipient, "GET", path
    ).status_code == 404


def test_family_membership_permissions(finance_app):
    api, account = family_test_setup(finance_app)

    owner, _ = account()
    manager, manager_email = account()
    member, member_email = account()
    outsider, outsider_email = account()

    group = created(request(
        owner, "POST", "/family/groups",
        {"name": "Membership Security Family"}
    ))

    path = "/family/groups/" + group["id"]
    invite_path = path + "/invitations"
    members_path = path + "/members"

    def invite_and_accept(sender, receiver, email):
        invitation = created(request(
            sender, "POST", invite_path,
            {"email": email}
        ))

        assert created(request(
            receiver, "POST",
            "/family/invitations/accept",
            {"token": invitation["token"]}
        ))["accepted"]

        rows = created(request(
            receiver, "GET", members_path
        ))["items"]

        return next(
            row["id"] for row in rows
            if row["is_current_user"]
        )

    manager_id = invite_and_accept(
        owner, manager, manager_email
    )

    assert created(request(
        owner, "PATCH",
        members_path + "/" + manager_id + "/role",
        {"role": "manager"}
    ))["role"] == "manager"

    assert created(request(
        manager, "PATCH", path,
        {"name": "Manager Updated Family"}
    ))["name"] == "Manager Updated Family"

    member_id = invite_and_accept(
        manager, member, member_email
    )

    rows = created(request(
        owner, "GET", members_path
    ))["items"]

    owner_id = next(
        row["id"] for row in rows
        if row["role"] == "owner"
    )

    assert len(rows) == 3

    assert request(
        manager, "PATCH",
        members_path + "/" + member_id + "/role",
        {"role": "manager"}
    ).status_code == 403

    assert request(
        manager, "DELETE",
        members_path + "/" + owner_id
    ).status_code == 403

    assert request(
        member, "DELETE",
        members_path + "/" + manager_id
    ).status_code == 403

    assert request(
        outsider, "GET", members_path
    ).status_code == 404

    assert request(
        manager, "POST", path + "/archive"
    ).status_code == 403

    pending = created(request(
        owner, "POST", invite_path,
        {"email": outsider_email}
    ))

    assert created(request(
        manager, "DELETE",
        members_path + "/" + member_id
    ))["removed"]

    assert request(
        member, "GET", path
    ).status_code == 404

    assert request(
        outsider, "POST",
        "/family/invitations/accept",
        {"token": pending["token"]}
    ).status_code == 404

    assert created(request(
        owner, "PATCH",
        members_path + "/" + manager_id + "/role",
        {"role": "member"}
    ))["role"] == "member"

    assert request(
        manager, "POST", invite_path,
        {"email": outsider_email}
    ).status_code == 403

    assert created(request(
        manager, "POST", path + "/leave"
    ))["left"]

    assert request(
        manager, "GET", path
    ).status_code == 404

    rows = created(request(
        owner, "GET", members_path
    ))["items"]

    assert len(rows) == 1
    assert rows[0]["role"] == "owner"

def profile_test_setup(finance_app):
    api, account = family_test_setup(finance_app)

    owner, _ = account()
    member, email = account()
    outsider, _ = account()

    group = created(request(
        owner, "POST", "/family/groups",
        {"name": "Synthetic Profile Family"}
    ))

    base = "/family/groups/" + group["id"]

    invitation = created(request(
        owner, "POST", base + "/invitations",
        {"email": email}
    ))

    created(request(
        member, "POST", "/family/invitations/accept",
        {"token": invitation["token"]}
    ))

    rows = created(request(
        owner, "GET", base + "/members"
    ))["items"]

    member_row = next(
        row for row in rows
        if row["role"] == "member"
    )

    owner_row = next(
        row for row in rows
        if row["role"] == "owner"
    )

    return (
        api, owner, member, outsider,
        email, base, owner_row, member_row
    )


def test_family_managed_profile_security(finance_app):
    from uuid import UUID
    from app.models.family import FamilyProfile

    (
        api, owner, member, outsider,
        email, base, owner_row, member_row
    ) = profile_test_setup(finance_app)

    root = base + "/profiles"

    assert request(
        member, "POST", root,
        {"display_name": "Unauthorized"}
    ).status_code == 403

    assert request(
        owner, "POST", root,
        {"display_name": " "}
    ).status_code == 422

    profile = created(request(
        owner, "POST", root,
        {"display_name": "Synthetic Managed Profile"}
    ))

    assert profile["profile_type"] == "managed"
    assert profile["is_controller"] is True

    path = root + "/" + profile["id"]

    rt = api.state.auth_runtime

    with rt.db() as db:
        row = db.get(
            FamilyProfile, UUID(profile["id"])
        )

        assert row is not None

        assert (
            b"Synthetic Managed Profile"
            not in row.display_name_ciphertext
        )

        assert rt.crypto.open(
            row.owner_id,
            f"family/profile/name/{row.id}",
            row.display_name_ciphertext,
        ) == "Synthetic Managed Profile"

    assert request(
        member, "GET", path
    ).status_code == 404

    assert request(
        outsider, "GET", path
    ).status_code == 404

    assert created(request(
        member, "GET", root
    ))["items"] == []

    grant = created(request(
        owner, "POST", path + "/permissions",
        {
            "grantee_user_id": member_row["user_id"],
            "scope": "view_profile",
            "expires_hours": 24,
        }
    ))

    assert grant["status"] == "active"

    assert created(request(
        member, "GET", path
    ))["display_name"] == "Synthetic Managed Profile"

    assert len(created(request(
        member, "GET", root
    ))["items"]) == 1

    assert request(
        member, "PATCH", path,
        {"display_name": "Unauthorized Rename"}
    ).status_code == 404

    assert request(
        member, "GET", path + "/permissions"
    ).status_code == 403

    assert request(
        member, "POST", path + "/permissions",
        {
            "grantee_user_id": owner_row["user_id"],
            "scope": "manage_profile",
        }
    ).status_code == 403

    assert request(
        owner, "POST", path + "/permissions",
        {
            "grantee_user_id": member_row["user_id"],
            "scope": "view_profile",
        }
    ).status_code == 409

    manage = created(request(
        owner, "POST", path + "/permissions",
        {
            "grantee_user_id": member_row["user_id"],
            "scope": "manage_profile",
        }
    ))

    assert created(request(
        member, "PATCH", path,
        {"display_name": "Updated Managed Profile"}
    ))["display_name"] == "Updated Managed Profile"

    assert request(
        member, "POST", path + "/archive"
    ).status_code == 403

    assert created(request(
        owner, "DELETE",
        path + "/permissions/" + manage["id"]
    ))["revoked"]

    assert request(
        member, "PATCH", path,
        {"display_name": "Blocked Rename"}
    ).status_code == 404

    assert request(
        member, "GET", path
    ).status_code == 200

    assert created(request(
        owner, "DELETE",
        path + "/permissions/" + grant["id"]
    ))["revoked"]

    assert request(
        member, "GET", path
    ).status_code == 404

    assert created(request(
        owner, "POST", path + "/archive"
    ))["archived"]

    assert request(
        owner, "GET", path
    ).status_code == 404


def test_family_linked_profile_consent(finance_app):
    (
        api, owner, member, outsider,
        email, base, owner_row, member_row
    ) = profile_test_setup(finance_app)

    root = base + "/profiles"

    profile = created(request(
        owner, "POST", root,
        {"display_name": "Synthetic Linked Profile"}
    ))

    path = root + "/" + profile["id"]

    assert created(request(
        owner, "POST", path + "/link",
        {"linked_user_id": member_row["user_id"]}
    ))["consent_pending"]

    assert request(
        owner, "GET", path
    ).status_code == 404

    assert created(request(
        member, "GET", path
    ))["is_controller"]

    assert request(
        owner, "POST", path + "/consent",
        {"consent": True}
    ).status_code == 403

    payload = {
        "grantee_user_id": owner_row["user_id"],
        "scope": "view_profile",
    }

    assert request(
        member, "POST",
        path + "/permissions", payload
    ).status_code == 409

    assert created(request(
        member, "POST", path + "/consent",
        {"consent": True}
    ))["consent"]

    # Consent alone must not grant access.
    assert request(
        owner, "GET", path
    ).status_code == 404

    created(request(
        member, "POST",
        path + "/permissions", payload
    ))

    assert request(
        owner, "GET", path
    ).status_code == 200

    assert request(
        outsider, "GET", path
    ).status_code == 404

    assert created(request(
        member, "POST", path + "/consent",
        {"consent": False}
    ))["consent"] is False

    assert request(
        owner, "GET", path
    ).status_code == 404

    rows = created(request(
        member, "GET", path + "/permissions"
    ))["items"]

    assert all(
        row["status"] == "revoked"
        for row in rows
    )

    created(request(
        member, "POST", path + "/consent",
        {"consent": True}
    ))

    # Fresh consent must not restore revoked grants.
    assert request(
        owner, "GET", path
    ).status_code == 404

    created(request(
        member, "POST",
        path + "/permissions", payload
    ))

    assert request(
        owner, "GET", path
    ).status_code == 200

    assert created(request(
        owner, "DELETE",
        base + "/members/" + member_row["id"]
    ))["removed"]

    assert request(
        member, "GET", path
    ).status_code == 404

    assert request(
        owner, "GET", path
    ).status_code == 404

    invitation = created(request(
        owner, "POST", base + "/invitations",
        {"email": email}
    ))

    created(request(
        member, "POST",
        "/family/invitations/accept",
        {"token": invitation["token"]}
    ))

    restored = created(request(
        member, "GET", path
    ))

    assert restored["consent_recorded_at"] is None

    assert request(
        owner, "GET", path
    ).status_code == 404

    assert request(
        member, "POST",
        path + "/permissions", payload
    ).status_code == 409

    assert created(request(
        member, "POST", path + "/archive"
    ))["archived"]


def test_family_profile_permission_expiry(
    finance_app, monkeypatch
):
    from datetime import timedelta
    from app.services.sharing import profiles as module

    (
        api, owner, member, outsider,
        email, base, owner_row, member_row
    ) = profile_test_setup(finance_app)

    profile = created(request(
        owner, "POST", base + "/profiles",
        {"display_name": "Temporary Access Profile"}
    ))

    path = base + "/profiles/" + profile["id"]

    payload = {
        "grantee_user_id": member_row["user_id"],
        "scope": "view_profile",
        "expires_hours": 1,
    }

    first = created(request(
        owner, "POST",
        path + "/permissions", payload
    ))

    assert request(
        member, "GET", path
    ).status_code == 200

    future = module.now() + timedelta(hours=2)

    with monkeypatch.context() as patch:
        patch.setattr(module, "now", lambda: future)

        assert request(
            member, "GET", path
        ).status_code == 404

        assert created(request(
            member, "GET", base + "/profiles"
        ))["items"] == []

        rows = created(request(
            owner, "GET", path + "/permissions"
        ))["items"]

        assert rows[0]["status"] == "expired"

        renewed = created(request(
            owner, "POST",
            path + "/permissions", payload
        ))

        assert renewed["id"] != first["id"]
        assert renewed["status"] == "active"

        assert request(
            member, "GET", path
        ).status_code == 200

def test_family_concurrent_invitation_acceptance(finance_app):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    from test_z_authentication import Browser, login

    api, account = family_test_setup(finance_app)

    owner, _ = account()
    recipient, email = account()

    app, settings, auth = finance_app

    second_session = Browser(app)

    assert login(
        second_session, email
    ).status_code == 200

    group = created(request(
        owner, "POST", "/family/groups",
        {"name": "Concurrent Invitation Family"}
    ))

    base = "/family/groups/" + group["id"]

    invitation = created(request(
        owner, "POST", base + "/invitations",
        {"email": email}
    ))

    barrier = Barrier(2)

    def accept(client):
        barrier.wait(timeout=10)

        response = request(
            client,
            "POST",
            "/family/invitations/accept",
            {"token": invitation["token"]}
        )

        return response.status_code

    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            first = pool.submit(accept, recipient)
            second = pool.submit(accept, second_session)

            statuses = [
                first.result(timeout=30),
                second.result(timeout=30),
            ]

        assert sorted(statuses) == [200, 404], statuses

        rows = created(request(
            owner, "GET", base + "/members"
        ))["items"]

        assert len(rows) == 2

        assert len({
            row["user_id"] for row in rows
        }) == 2

        invitations = created(request(
            owner, "GET", base + "/invitations"
        ))["items"]

        assert invitations[0]["status"] == "accepted"

    finally:
        second_session.client.close()


def test_family_cross_group_isolation(finance_app):

    (
        api, owner, member, outsider,
        email, base, owner_row, member_row
    ) = profile_test_setup(finance_app)

    second_group = created(request(
        owner, "POST", "/family/groups",
        {"name": "Separate Synthetic Family"}
    ))

    second_base = (
        "/family/groups/" + second_group["id"]
    )

    first_profile = created(request(
        owner, "POST", base + "/profiles",
        {"display_name": "First Family Profile"}
    ))

    second_profile = created(request(
        owner, "POST", second_base + "/profiles",
        {"display_name": "Second Family Profile"}
    ))

    first_path = (
        base + "/profiles/" + first_profile["id"]
    )

    second_path = (
        second_base + "/profiles/" + second_profile["id"]
    )

    wrong_path = (
        second_base + "/profiles/" + first_profile["id"]
    )

    permission = created(request(
        owner, "POST", first_path + "/permissions",
        {
            "grantee_user_id": member_row["user_id"],
            "scope": "view_profile",
        }
    ))

    assert request(
        owner, "GET", wrong_path
    ).status_code == 404

    assert request(
        owner, "PATCH", wrong_path,
        {"display_name": "Cross Group Rename"}
    ).status_code == 404

    assert request(
        owner, "POST", wrong_path + "/archive"
    ).status_code == 404

    assert request(
        owner, "GET", wrong_path + "/permissions"
    ).status_code == 404

    assert request(
        owner, "DELETE",
        second_path + "/permissions/" + permission["id"]
    ).status_code == 404

    assert request(
        owner, "POST", second_path + "/permissions",
        {
            "grantee_user_id": member_row["user_id"],
            "scope": "view_profile",
        }
    ).status_code == 404

    assert request(
        member, "GET", second_path
    ).status_code == 404

    assert request(
        owner, "POST", second_path + "/link",
        {"linked_user_id": member_row["user_id"]}
    ).status_code == 404

    assert request(
        owner, "DELETE",
        second_base + "/members/" + member_row["id"]
    ).status_code == 404

    assert request(
        member, "GET", first_path
    ).status_code == 200

    assert created(request(
        owner, "GET", first_path
    ))["display_name"] == "First Family Profile"

    assert created(request(
        owner, "GET", second_path
    ))["display_name"] == "Second Family Profile"
