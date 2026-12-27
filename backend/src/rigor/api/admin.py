"""Rutas de administración: cuentas e invitaciones. No dan acceso a proyectos ajenos."""

from http import HTTPStatus
from uuid import UUID

from fastapi import APIRouter

from rigor.api.dependencies import Context, CurrentAccess
from rigor.api.schemas import (
    InputModel,
    InvitationOutput,
    IssuedInvitationOutput,
    LinkOutput,
    UserOutput,
)
from rigor.application.access.invitations import (
    CreateInvitation,
    ListInvitations,
    RegenerateInvitation,
    RevokeInvitation,
)
from rigor.application.access.passwords import CreatePasswordReset
from rigor.application.access.users import ChangeRole, DisableUser, EnableUser, ListUsers
from rigor.domain.accounts import UserRole

router = APIRouter(prefix="/admin", tags=["admin"])


class RoleInput(InputModel):
    role: UserRole


class InvitationInput(InputModel):
    email: str
    role: UserRole = UserRole.MEMBER


@router.get("/users")
def list_users(context: Context) -> list[UserOutput]:
    return [UserOutput.of(user) for user in ListUsers(context.container.open_unit_of_work)()]


@router.put("/users/{user_id}/role")
def change_role(
    user_id: UUID, data: RoleInput, access: CurrentAccess, context: Context
) -> UserOutput:
    change = ChangeRole(context.container.open_unit_of_work)
    return UserOutput.of(change(user_id, data.role, actor_id=access.user.id))


@router.post("/users/{user_id}/disable")
def disable_user(user_id: UUID, access: CurrentAccess, context: Context) -> UserOutput:
    disable = DisableUser(context.container.open_unit_of_work)
    return UserOutput.of(disable(user_id, actor_id=access.user.id))


@router.post("/users/{user_id}/enable")
def enable_user(user_id: UUID, access: CurrentAccess, context: Context) -> UserOutput:
    enable = EnableUser(context.container.open_unit_of_work)
    return UserOutput.of(enable(user_id, actor_id=access.user.id))


@router.post("/users/{user_id}/password-reset", status_code=HTTPStatus.CREATED)
def create_password_reset(user_id: UUID, access: CurrentAccess, context: Context) -> LinkOutput:
    create = CreatePasswordReset(
        context.container.open_unit_of_work,
        context.services.links,
        context.settings.password_reset_lifetime,
    )
    return LinkOutput.of(create(user_id, actor_id=access.user.id))


@router.get("/invitations")
def list_invitations(context: Context) -> list[InvitationOutput]:
    invitations = ListInvitations(context.container.open_unit_of_work)()
    return [InvitationOutput.of(invitation) for invitation in invitations]


@router.post("/invitations", status_code=HTTPStatus.CREATED)
def create_invitation(
    data: InvitationInput, access: CurrentAccess, context: Context
) -> IssuedInvitationOutput:
    create = CreateInvitation(
        context.container.open_unit_of_work,
        context.services.links,
        context.settings.invitation_lifetime,
    )
    invitation, link = create(email=data.email, role=data.role, created_by=access.user.id)
    return IssuedInvitationOutput(
        invitation=InvitationOutput.of(invitation), link=LinkOutput.of(link)
    )


@router.post("/invitations/{invitation_id}/regenerate")
def regenerate_invitation(
    invitation_id: UUID, access: CurrentAccess, context: Context
) -> IssuedInvitationOutput:
    regenerate = RegenerateInvitation(
        context.container.open_unit_of_work,
        context.services.links,
        context.settings.invitation_lifetime,
    )
    invitation, link = regenerate(invitation_id, actor_id=access.user.id)
    return IssuedInvitationOutput(
        invitation=InvitationOutput.of(invitation), link=LinkOutput.of(link)
    )


@router.delete("/invitations/{invitation_id}", status_code=HTTPStatus.NO_CONTENT)
def revoke_invitation(invitation_id: UUID, access: CurrentAccess, context: Context) -> None:
    RevokeInvitation(context.container.open_unit_of_work)(invitation_id, actor_id=access.user.id)
