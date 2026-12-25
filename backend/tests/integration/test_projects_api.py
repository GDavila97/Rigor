from collections.abc import Iterator
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from rigor.api.main import create_app
from rigor.config import Settings
from rigor.domain.accounts import UserAccount

pytestmark = pytest.mark.integration


@pytest.fixture
def client(settings: Settings) -> Iterator[TestClient]:
    with TestClient(create_app(settings), raise_server_exceptions=False) as client:
        yield client


def test_creates_and_lists_projects(client: TestClient, user: UserAccount) -> None:
    owner_id = str(user.id)

    created = client.post("/projects", json={"name": "Tesis", "owner_id": owner_id})
    listed = client.get("/projects", params={"owner_id": owner_id})

    assert created.status_code == 201
    assert created.json()["name"] == "Tesis"
    assert created.json()["status"] == "active"
    assert listed.json() == [created.json()]


def test_only_lists_the_projects_of_the_owner(client: TestClient, user: UserAccount) -> None:
    client.post("/projects", json={"name": "Tesis", "owner_id": str(user.id)})

    assert client.get("/projects", params={"owner_id": str(uuid4())}).json() == []


def test_the_owner_must_exist(client: TestClient) -> None:
    response = client.post("/projects", json={"name": "Tesis", "owner_id": str(uuid4())})

    assert response.status_code == 404
    assert response.json() == {"message": "No existe el usuario propietario", "fields": []}


def test_domain_rules_name_the_field(client: TestClient, user: UserAccount) -> None:
    response = client.post("/projects", json={"name": " ", "owner_id": str(user.id)})

    assert response.status_code == 422
    assert response.json() == {
        "message": "La petición no es válida",
        "fields": [{"field": "name", "message": "no puede estar vacío"}],
    }
