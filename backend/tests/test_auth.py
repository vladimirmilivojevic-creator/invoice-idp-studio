"""Login, tokens and role checks."""

from tests.conftest import login


def test_login_and_me(client, builder):
    me = client.get("/api/auth/me", headers=builder).json()
    assert me["role"] == "builder" and me["full_name"] == "Lena Hartmann"


def test_wrong_password(client):
    response = client.post("/api/auth/login", data={"username": "builder@nordhafen.example", "password": "nope"})
    assert response.status_code == 401


def test_email_is_case_insensitive(client):
    assert login(client, " Reviewer@Nordhafen.example ")


def test_bad_token(client):
    assert client.get("/api/auth/me", headers={"Authorization": "Bearer garbage"}).status_code == 401
    assert client.get("/api/documents").status_code == 401


def test_reviewer_cannot_change_templates_or_run_evals(client, reviewer):
    assert (
        client.post(
            "/api/evals", headers=reviewer, json={"template_id": 1, "model": "x", "prompt_variant": "v1-basic"}
        ).status_code
        == 403
    )
    assert client.post("/api/templates/1/versions", headers=reviewer, json={}).status_code == 403


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}
