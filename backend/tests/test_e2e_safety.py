import pytest
from fastapi.testclient import TestClient

from e2e_server import ORIGIN, TOKEN, build_app, validate_database_url


@pytest.mark.parametrize(
    "url",
    [
        "postgresql+psycopg://user:password@localhost/volunteering",
        "postgresql+psycopg://user:password@localhost/volunteering_test",
        "sqlite:///production.db",
    ],
)
def test_stand_rejects_non_e2e_database(url):
    with pytest.raises(ValueError):
        validate_database_url(url)


def test_stand_accepts_dedicated_postgres_database():
    validate_database_url("postgresql+psycopg://test:test@localhost/volunteering_e2e_test")


def test_fixture_routes_are_absent_in_production(client):
    assert (
        client.post(
            "/api/__test__/deliver", headers={"Origin": "http://testserver", "X-Test-Token": TOKEN}
        ).status_code
        == 404
    )


def test_fixture_routes_require_token_and_reject_external_smtp(client, monkeypatch):
    with TestClient(build_app(client.app.state.engine)) as stand:
        assert stand.post("/api/__test__/deliver", headers={"Origin": ORIGIN}).status_code == 403
        monkeypatch.setenv("E2E_SMTP_HOST", "smtp.mail.ru")
        assert (
            stand.post(
                "/api/__test__/deliver", headers={"Origin": ORIGIN, "X-Test-Token": TOKEN}
            ).status_code
            == 400
        )
