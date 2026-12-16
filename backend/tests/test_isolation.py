import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError


def practice(owner):
    fid = owner.post("/api/firms", json={"name": "Office"}).json()["id"]
    base = "/api/firms/" + fid
    clients = [
        owner.post(base + "/clients", json={"name": name}).json()["id"]
        for name in ("One", "Two")
    ]
    return base, *clients


def invite(owner, base, user, role, client=None):
    data = {"email": user.credentials["email"], "role": role, "client_id": client}
    result = owner.post(base + "/invitations", json=data)
    assert result.status_code == 201
    return result.json()


def join(owner, base, user, role, client=None):
    token = invite(owner, base, user, role, client)
    return user.post("/api/accept", json=token).json()["id"]


def test_auth(account):
    user = account("new")
    assert user.get("/api/me").json()["firms"] == []
    assert (
        "httponly"
        in str(user.cookies.jar._cookies["testserver.local"]["/"]["desk"]._rest).lower()
    )
    old = user.cookies["desk"]
    assert user.post("/api/logout").status_code == 200
    user.cookies.set("desk", old)
    assert user.get("/api/me").status_code == 401
    user.cookies.clear()
    assert user.post("/api/login", json=user.credentials).status_code == 200
    assert user.post("/api/signup", json=user.credentials).status_code == 409
    assert (
        user.post(
            "/api/login", json={**user.credentials, "password": "invalid-password"}
        ).status_code
        == 401
    )


def test_anonymous_and_csrf(account):
    user = account("owner")
    base, a, _ = practice(user)
    user.headers.pop("X-Desk")
    assert user.post("/api/firms", json={"name": "Other"}).status_code == 403
    user.cookies.clear()
    assert user.get(base + "/clients/" + a).status_code == 401


def test_invitation_is_private_and_single_use(account):
    owner, user, other = map(account, ["owner", "invitee", "other"])
    base, a, _ = practice(owner)
    code = invite(owner, base, user, "accountant", a)
    assert other.post("/api/accept", json=code).status_code == 404
    assert user.get(base + "/clients").status_code == 404
    assert user.post("/api/accept", json=code).status_code == 200
    assert user.post("/api/accept", json=code).status_code == 404


@pytest.mark.parametrize("role", ["accountant", "client_user"])
def test_assignment_and_revocation(account, role):
    owner, user = map(account, ["owner", "staff"])
    base, a, b = practice(owner)
    mid = join(owner, base, user, role, a)
    path = base + "/clients/"
    assert [c["id"] for c in user.get(base + "/clients").json()] == [a]
    assert user.get(path + a).status_code == 200
    assert user.get(path + b).status_code == 404
    assert user.get(base + "/members").status_code == 403
    assert user.post(base + "/clients", json={"name": "Forbidden"}).status_code == 403
    assert user.put(path + a + "/members/" + mid).status_code == 403
    assert owner.put(path + b + "/members/" + mid).status_code == (
        409 if role == "client_user" else 200
    )
    assert owner.delete(path + a + "/members/" + mid).status_code == 200
    assert user.get(path + a).status_code == 404
    assert owner.put(path + b + "/members/" + mid).status_code == 200
    assert user.get(path + b).status_code == 200


def test_firm_boundaries(account):
    owner, other, user = map(account, ["owner", "other", "user"])
    base, a, _ = practice(owner)
    foreign, b, _ = practice(other)
    mid = join(other, foreign, user, "accountant", b)
    for path in [
        base + "/clients",
        base + "/clients/" + a,
        base + "/members",
        foreign + "/clients/" + a,
    ]:
        assert other.get(path).status_code == 404
    assert owner.put(base + "/clients/" + a + "/members/" + mid).status_code == 404
    assert (
        owner.post(
            base + "/invitations",
            json={
                "email": user.credentials["email"],
                "role": "accountant",
                "client_id": b,
            },
        ).status_code
        == 404
    )
    join(owner, base, user, "accountant", a)
    assert user.get(base + "/clients/" + b).status_code == 404
    assert user.get(foreign + "/clients/" + a).status_code == 404


def test_admin(account):
    owner, admin, user = map(account, ["owner", "admin", "staff"])
    base, a, b = practice(owner)
    join(owner, base, admin, "admin")
    assert len(admin.get(base + "/clients").json()) == 2
    assert admin.post(base + "/clients", json={"name": "Third"}).status_code == 201
    assert (
        admin.post(
            base + "/invitations",
            json={"email": user.credentials["email"], "role": "admin"},
        ).status_code
        == 403
    )
    join(admin, base, user, "accountant", b)
    assert user.get(base + "/clients/" + a).status_code == 404


def test_database_rejects_cross_firm_assignment(account, connection):
    owner, user = map(account, ["owner", "staff"])
    base, a, _ = practice(owner)
    _, foreign, _ = practice(owner)
    mid = join(owner, base, user, "accountant", a)
    with pytest.raises(IntegrityError), connection.begin_nested():
        connection.execute(
            text("""INSERT INTO client_assignments(firm_id,member_id,client_id,role)
            VALUES (:firm,:member,:client,'accountant')"""),
            dict(firm=base.split("/")[-1], member=mid, client=foreign),
        )


def test_expired_invitation(account, connection):
    owner, user = map(account, ["owner", "staff"])
    base, a, _ = practice(owner)
    code = invite(owner, base, user, "accountant", a)
    connection.execute(
        text("UPDATE invitations SET expires=now() WHERE email=:email"),
        {"email": user.credentials["email"]},
    )
    assert user.post("/api/accept", json=code).status_code == 404
