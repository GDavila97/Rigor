from datetime import datetime
from http import HTTPStatus
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, ConfigDict

from rigor.api.errors import ErrorResponse
from rigor.application.projects import CreateProject, ListProjects
from rigor.bootstrap import Container
from rigor.domain.projects import ProjectStatus

router = APIRouter(prefix="/projects", tags=["projects"])


class ProjectInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    description: str | None = None
    # Provisional: cuando haya sesiones, el propietario saldrá de la sesión y no de la petición.
    owner_id: UUID


class ProjectOutput(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    description: str | None
    owner_id: UUID
    status: ProjectStatus
    created_at: datetime
    updated_at: datetime


def get_container(request: Request) -> Container:
    container: Container = request.app.state.container
    return container


ContainerDependency = Annotated[Container, Depends(get_container)]


@router.post(
    "",
    status_code=HTTPStatus.CREATED,
    responses={HTTPStatus.NOT_FOUND: {"model": ErrorResponse}},
)
def create_project(project: ProjectInput, container: ContainerDependency) -> ProjectOutput:
    created = CreateProject(container.open_unit_of_work)(
        name=project.name, description=project.description, owner_id=project.owner_id
    )
    return ProjectOutput.model_validate(created)


@router.get("")
def list_projects(owner_id: UUID, container: ContainerDependency) -> list[ProjectOutput]:
    projects = ListProjects(container.open_unit_of_work)(owner_id=owner_id)
    return [ProjectOutput.model_validate(project) for project in projects]
