from collections.abc import Iterator
from uuid import uuid4

import pytest
from fastapi import FastAPI

from rigor.application.projects import DeleteProject, UpdateProject
from rigor.bootstrap import Container
from rigor.domain.accounts import UserAccount
from rigor.domain.errors import NotFoundError
from rigor.domain.projects import ProjectStatus
from support.api import Browser, open_browser
from support.database import APP_ROLE, TestDatabase

pytestmark = pytest.mark.integration


@pytest.fixture
def owner(app: FastAPI, member: UserAccount) -> Iterator[Browser]:
    with open_browser(app) as browser:
        browser.log_in(member.email.value)
        yield browser


@pytest.fixture
def administrator(app: FastAPI, admin: UserAccount) -> Iterator[Browser]:
    with open_browser(app) as browser:
        browser.log_in(admin.email.value)
        yield browser


def test_creates_reads_and_updates_a_project(owner: Browser) -> None:
    created = owner.post("/projects", {"name": "Tesis"})
    path = f"/projects/{created.json()['id']}"

    assert created.status_code == 201
    assert created.json()["status"] == "active"
    assert "owner_id" not in created.json()
    assert owner.get("/projects").json() == [created.json()]
    assert owner.get(path).json() == created.json()

    updated = owner.send("PUT", path, {"name": "Artículo", "description": "Versión corta"})

    assert (updated.json()["name"], updated.json()["description"]) == ("Artículo", "Versión corta")
    assert owner.get(path).json() == updated.json()


def test_a_project_of_another_person_does_not_seem_to_exist(
    owner: Browser, administrator: Browser
) -> None:
    created = owner.post("/projects", {"name": "Tesis"}).json()
    path, unknown = f"/projects/{created['id']}", f"/projects/{uuid4()}"

    # Tampoco para quien administra la instalación.
    assert administrator.get("/projects").json() == []
    for method, data in (("GET", None), ("PUT", {"name": "Ajeno"})):
        foreign = administrator.send(method, path, data)
        missing = administrator.send(method, unknown, data)
        assert foreign.status_code == missing.status_code == 404
        assert foreign.text == missing.text

    assert owner.get(path).json() == created


def test_what_depends_on_a_project_is_also_private(
    owner: Browser, admin: UserAccount, container: Container
) -> None:
    project_id = owner.post("/projects", {"name": "Tesis"}).json()["id"]

    with pytest.raises(NotFoundError):
        DeleteProject(container.open_unit_of_work, container.storage)(project_id, owner_id=admin.id)

    assert owner.get(f"/projects/{project_id}").status_code == 200


def test_the_client_cannot_choose_the_owner(
    owner: Browser, administrator: Browser, admin: UserAccount
) -> None:
    owner_id = str(admin.id)
    created = owner.post("/projects", {"name": "Tesis"}).json()

    in_body = owner.post("/projects", {"name": "Otra", "owner_id": owner_id})
    in_update = owner.send(
        "PUT", f"/projects/{created['id']}", {"name": "Otra", "owner_id": owner_id}
    )
    in_query = owner.get("/projects", params={"owner_id": owner_id})

    for response in (in_body, in_update, in_query):
        assert response.status_code == 422
        assert response.json()["fields"] == [{"field": "owner_id", "message": "no se reconoce"}]
    assert administrator.get("/projects").json() == []
    assert owner.get("/projects").json() == [created]


def test_without_a_session_there_are_no_projects(browser: Browser) -> None:
    response = browser.get("/projects")

    assert response.status_code == 401
    assert response.json() == {"message": "Hace falta iniciar sesión", "fields": []}


def test_domain_rules_name_the_field(owner: Browser) -> None:
    response = owner.post("/projects", {"name": " "})

    assert response.status_code == 422
    assert response.json() == {
        "message": "La petición no es válida",
        "fields": [{"field": "name", "message": "no puede estar vacío"}],
    }


def test_a_project_being_deleted_cannot_change(
    owner: Browser, member: UserAccount, container: Container, database: TestDatabase
) -> None:
    project_id = owner.post("/projects", {"name": "Tesis"}).json()["id"]
    with database.connect(APP_ROLE) as connection:
        connection.execute("UPDATE project SET status = %s", (ProjectStatus.DELETING.value,))

    with pytest.raises(NotFoundError):
        UpdateProject(container.open_unit_of_work)(
            project_id, owner_id=member.id, name="Otra", description=None
        )
