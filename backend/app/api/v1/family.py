from uuid import UUID

from fastapi import (
    APIRouter,
    Depends,
    Query,
    Request,
    Response,
)

from app.api.v1.auth import (
    csrf_guard,
    current,
    ip,
    runtime,
)
from app.api.v1.vault import PRIVATE
from app.api.v1.vault import services as vault_services
from app.schemas.family import FamilyInput
from app.services.sharing.family import Families

router = APIRouter(
    prefix="/api/v1/family",
    tags=["Family Vault"],
    dependencies=[Depends(csrf_guard)],
)

def workspace(
    request: Request,
    response: Response,
    rt=Depends(runtime),
    context=Depends(vault_services),
):
    response.headers.update(PRIVATE)

    with rt.db() as db:
        user, _ = current(request, db, rt)
        user_id = user.id

    _, vault = context

    return Families(
        rt.db,
        rt.crypto,
        user_id,
        vault.keys,
    )

def limit_write(request, service, rt):
    rt.limits.consume(
        "family_write",
        ip(request),
        str(service.user_id),
    )

@router.post("/groups", status_code=201)
def create_group(
    data: FamilyInput,
    request: Request,
    service=Depends(workspace),
    rt=Depends(runtime),
):
    limit_write(request, service, rt)

    return service.create(data.name)

@router.get("/groups")
def list_groups(
    offset: int = Query(0, ge=0, le=10000),
    limit: int = Query(50, ge=1, le=100),
    service=Depends(workspace),
):
    return {
        "items": service.list(offset, limit),
        "offset": offset,
        "limit": limit,
    }

@router.get("/groups/{group_id}")
def get_group(
    group_id: UUID,
    service=Depends(workspace),
):
    return service.detail(group_id)

@router.patch("/groups/{group_id}")
def rename_group(
    group_id: UUID,
    data: FamilyInput,
    request: Request,
    service=Depends(workspace),
    rt=Depends(runtime),
):
    limit_write(request, service, rt)

    return service.rename(
        group_id,
        data.name,
    )

@router.post("/groups/{group_id}/archive")
def archive_group(
    group_id: UUID,
    request: Request,
    service=Depends(workspace),
    rt=Depends(runtime),
):
    limit_write(request, service, rt)

    return service.archive(group_id)

from app.schemas.family import (
    FamilyInviteInput,
    FamilyAcceptInput,
    FamilyRoleInput,
)
from app.services.sharing.invitations import Invitations
from app.services.sharing.members import Members


def invitation_service(service):
    return Invitations(
        service.sessions,
        service.crypto,
        service.user_id,
        service.keys,
    )


def member_service(service):
    return Members(
        service.sessions,
        service.crypto,
        service.user_id,
    )


@router.post(
    "/groups/{group_id}/invitations",
    status_code=201,
)
def create_invitation(
    group_id: UUID,
    data: FamilyInviteInput,
    request: Request,
    service=Depends(workspace),
    rt=Depends(runtime),
):
    limit_write(request, service, rt)

    return invitation_service(service).create(
        group_id,
        data.email,
        data.expires_hours,
    )


@router.post("/invitations/accept")
def accept_invitation(
    data: FamilyAcceptInput,
    request: Request,
    service=Depends(workspace),
    rt=Depends(runtime),
):
    limit_write(request, service, rt)

    return invitation_service(service).accept(
        data.token
    )


@router.post(
    "/groups/{group_id}/invitations/{invitation_id}/revoke"
)
def revoke_invitation(
    group_id: UUID,
    invitation_id: UUID,
    request: Request,
    service=Depends(workspace),
    rt=Depends(runtime),
):
    limit_write(request, service, rt)

    return invitation_service(service).revoke(
        group_id,
        invitation_id,
    )


@router.get("/groups/{group_id}/members")
def list_members(
    group_id: UUID,
    offset: int = Query(0, ge=0, le=10000),
    limit: int = Query(50, ge=1, le=100),
    service=Depends(workspace),
):
    return {
        "items": member_service(service).list(
            group_id, offset, limit
        ),
        "offset": offset,
        "limit": limit,
    }


@router.patch(
    "/groups/{group_id}/members/{member_id}/role"
)
def change_member_role(
    group_id: UUID,
    member_id: UUID,
    data: FamilyRoleInput,
    request: Request,
    service=Depends(workspace),
    rt=Depends(runtime),
):
    limit_write(request, service, rt)

    return member_service(service).change_role(
        group_id,
        member_id,
        data.role,
    )


@router.delete(
    "/groups/{group_id}/members/{member_id}"
)
def remove_member(
    group_id: UUID,
    member_id: UUID,
    request: Request,
    service=Depends(workspace),
    rt=Depends(runtime),
):
    limit_write(request, service, rt)

    return member_service(service).remove(
        group_id,
        member_id,
    )


@router.post("/groups/{group_id}/leave")
def leave_group(
    group_id: UUID,
    request: Request,
    service=Depends(workspace),
    rt=Depends(runtime),
):
    limit_write(request, service, rt)

    return member_service(service).leave(
        group_id
    )

@router.get("/groups/{group_id}/invitations")
def list_invitations(
    group_id: UUID,
    offset: int = Query(0, ge=0, le=10000),
    limit: int = Query(50, ge=1, le=100),
    service=Depends(workspace),
):
    return {
        "items": invitation_service(service).list(
            group_id, offset, limit
        ),
        "offset": offset,
        "limit": limit,
    }

from app.schemas.family import (
    FamilyProfileInput,
    FamilyProfileLinkInput,
    FamilyProfileConsentInput,
    FamilyPermissionInput,
)

from app.services.sharing.profiles import Profiles


def profile_service(service):
    return Profiles(
        service.sessions,
        service.crypto,
        service.user_id,
        service.keys,
    )


@router.post(
    "/groups/{group_id}/profiles",
    status_code=201,
)
def create_profile(
    group_id: UUID,
    data: FamilyProfileInput,
    request: Request,
    service=Depends(workspace),
    rt=Depends(runtime),
):
    limit_write(request, service, rt)

    return profile_service(service).create(
        group_id,
        data.display_name,
    )


@router.get("/groups/{group_id}/profiles")
def list_profiles(
    group_id: UUID,
    offset: int = Query(0, ge=0, le=10000),
    limit: int = Query(50, ge=1, le=100),
    service=Depends(workspace),
):
    return {
        "items": profile_service(service).list(
            group_id, offset, limit
        ),
        "offset": offset,
        "limit": limit,
    }


@router.get(
    "/groups/{group_id}/profiles/{profile_id}"
)
def get_profile(
    group_id: UUID,
    profile_id: UUID,
    service=Depends(workspace),
):
    return profile_service(service).detail(
        group_id,
        profile_id,
    )


@router.patch(
    "/groups/{group_id}/profiles/{profile_id}"
)
def rename_profile(
    group_id: UUID,
    profile_id: UUID,
    data: FamilyProfileInput,
    request: Request,
    service=Depends(workspace),
    rt=Depends(runtime),
):
    limit_write(request, service, rt)

    return profile_service(service).rename(
        group_id,
        profile_id,
        data.display_name,
    )


@router.post(
    "/groups/{group_id}/profiles/{profile_id}/link"
)
def link_profile(
    group_id: UUID,
    profile_id: UUID,
    data: FamilyProfileLinkInput,
    request: Request,
    service=Depends(workspace),
    rt=Depends(runtime),
):
    limit_write(request, service, rt)

    return profile_service(service).link(
        group_id,
        profile_id,
        data.linked_user_id,
    )


@router.post(
    "/groups/{group_id}/profiles/{profile_id}/consent"
)
def profile_consent(
    group_id: UUID,
    profile_id: UUID,
    data: FamilyProfileConsentInput,
    request: Request,
    service=Depends(workspace),
    rt=Depends(runtime),
):
    limit_write(request, service, rt)

    return profile_service(service).consent(
        group_id,
        profile_id,
        data.consent,
    )


@router.post(
    "/groups/{group_id}/profiles/{profile_id}/archive"
)
def archive_profile(
    group_id: UUID,
    profile_id: UUID,
    request: Request,
    service=Depends(workspace),
    rt=Depends(runtime),
):
    limit_write(request, service, rt)

    return profile_service(service).archive(
        group_id,
        profile_id,
    )


@router.post(
    "/groups/{group_id}/profiles/{profile_id}/permissions",
    status_code=201,
)
def grant_profile_permission(
    group_id: UUID,
    profile_id: UUID,
    data: FamilyPermissionInput,
    request: Request,
    service=Depends(workspace),
    rt=Depends(runtime),
):
    limit_write(request, service, rt)

    return profile_service(service).grant_permission(
        group_id,
        profile_id,
        data.grantee_user_id,
        data.scope,
        data.expires_hours,
    )


@router.get(
    "/groups/{group_id}/profiles/{profile_id}/permissions"
)
def list_profile_permissions(
    group_id: UUID,
    profile_id: UUID,
    offset: int = Query(0, ge=0, le=10000),
    limit: int = Query(50, ge=1, le=100),
    service=Depends(workspace),
):
    return {
        "items": profile_service(service).list_permissions(
            group_id,
            profile_id,
            offset,
            limit,
        ),
        "offset": offset,
        "limit": limit,
    }


@router.delete(
    "/groups/{group_id}/profiles/{profile_id}/permissions/{permission_id}"
)
def revoke_profile_permission(
    group_id: UUID,
    profile_id: UUID,
    permission_id: UUID,
    request: Request,
    service=Depends(workspace),
    rt=Depends(runtime),
):
    limit_write(request, service, rt)

    return profile_service(service).revoke_permission(
        group_id,
        profile_id,
        permission_id,
    )
