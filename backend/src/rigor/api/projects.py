from datetime import datetime
from http import HTTPStatus
from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict

from rigor.api.dependencies import Context, CurrentAccess, reject_query_parameters
from rigor.api.schemas import InputModel
from rigor.application.projects import CreateProject, GetProject, ListProjects, UpdateProject
from rigor.domain.projects import ProjectStatus

router = APIRouter(
    prefix="/projects", tags=["projects"], dependencies=[Depends(reject_query_parameters)]
)


class ProjectInput(InputModel):
    name: str
    description: str | None = None


class ProjectOutput(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    description: str | None
    status: ProjectStatus
    created_at: datetime
    updated_at: datetime


@router.post("", status_code=HTTPStatus.CREATED)
def create_project(data: ProjectInput, access: CurrentAccess, context: Context) -> ProjectOutput:
    project = CreateProject(context.container.open_unit_of_work)(
        name=data.name, description=data.description, owner_id=access.user.id
    )
    return ProjectOutput.model_validate(project)


@router.get("")
def list_projects(access: CurrentAccess, context: Context) -> list[ProjectOutput]:
    projects = ListProjects(context.container.open_unit_of_work)(owner_id=access.user.id)
    return [ProjectOutput.model_validate(project) for project in projects]


@router.get("/{project_id}")
def read_project(project_id: UUID, access: CurrentAccess, context: Context) -> ProjectOutput:
    project = GetProject(context.container.open_unit_of_work)(project_id, owner_id=access.user.id)
    return ProjectOutput.model_validate(project)


@router.put("/{project_id}")
def update_project(
    project_id: UUID, data: ProjectInput, access: CurrentAccess, context: Context
) -> ProjectOutput:
    project = UpdateProject(context.container.open_unit_of_work)(
        project_id, owner_id=access.user.id, name=data.name, description=data.description
    )
    return ProjectOutput.model_validate(project)
