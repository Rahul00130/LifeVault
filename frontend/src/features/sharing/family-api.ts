import { read, write } from "@/services/auth"

import type {
  UUID,
  Page,
  FamilyPermissionInput,
  SharingRecord,
  FamilyGroup,
  FamilyMember,
  FamilyProfile,
  FamilyPermission,
} from "./types"

function mutate<T>(
  path: string,
  data?: unknown,
  method = "POST",
) {
  return write<T>(path, data, {
    authenticated: true,
    method,
  })
}

const group = (id: UUID) =>
  `/family/groups/${encodeURIComponent(id)}`

const profile = (groupId: UUID, profileId: UUID) =>
  `${group(groupId)}/profiles/${encodeURIComponent(profileId)}`

const page = (offset = 0, limit = 50) =>
  `offset=${offset}&limit=${limit}`

export const familyApi = {
  groups: (offset = 0, limit = 50) =>
    read<Page<FamilyGroup>>(
      `/family/groups?${page(offset, limit)}`,
    ),

  create: (name: string) =>
    mutate<FamilyGroup>("/family/groups", { name }),

  detail: (id: UUID) =>
    read<FamilyGroup>(group(id)),

  rename: (id: UUID, name: string) =>
    mutate<SharingRecord>(group(id), { name }, "PATCH"),

  archive: (id: UUID) =>
    mutate<SharingRecord>(`${group(id)}/archive`),

  invite: (id: UUID, email: string, expires_hours = 48) =>
    mutate<SharingRecord>(`${group(id)}/invitations`, {
      email,
      expires_hours,
    }),

  accept: (token: string) =>
    mutate<SharingRecord>("/family/invitations/accept", {
      token,
    }),

  invitations: (id: UUID, offset = 0, limit = 50) =>
    read<Page<SharingRecord>>(
      `${group(id)}/invitations?${page(offset, limit)}`,
    ),

  revokeInvitation: (id: UUID, invitationId: UUID) =>
    mutate<SharingRecord>(
      `${group(id)}/invitations/${encodeURIComponent(invitationId)}/revoke`,
    ),

  members: (id: UUID, offset = 0, limit = 50) =>
    read<Page<FamilyMember>>(
      `${group(id)}/members?${page(offset, limit)}`,
    ),

  changeRole: (
    id: UUID,
    memberId: UUID,
    role: "manager" | "member",
  ) =>
    mutate<SharingRecord>(
      `${group(id)}/members/${encodeURIComponent(memberId)}/role`,
      { role },
      "PATCH",
    ),

  removeMember: (id: UUID, memberId: UUID) =>
    mutate<SharingRecord>(
      `${group(id)}/members/${encodeURIComponent(memberId)}`,
      undefined,
      "DELETE",
    ),

  leave: (id: UUID) =>
    mutate<SharingRecord>(`${group(id)}/leave`),

  profiles: (id: UUID, offset = 0, limit = 50) =>
    read<Page<FamilyProfile>>(
      `${group(id)}/profiles?${page(offset, limit)}`,
    ),

  createProfile: (id: UUID, display_name: string) =>
    mutate<SharingRecord>(`${group(id)}/profiles`, {
      display_name,
    }),

  profile: (id: UUID, profileId: UUID) =>
    read<FamilyProfile>(profile(id, profileId)),

  renameProfile: (
    id: UUID,
    profileId: UUID,
    display_name: string,
  ) =>
    mutate<SharingRecord>(
      profile(id, profileId),
      { display_name },
      "PATCH",
    ),

  linkProfile: (
    id: UUID,
    profileId: UUID,
    linked_user_id: UUID,
  ) =>
    mutate<SharingRecord>(
      `${profile(id, profileId)}/link`,
      { linked_user_id },
    ),

  consent: (
    id: UUID,
    profileId: UUID,
    consent: boolean,
  ) =>
    mutate<SharingRecord>(
      `${profile(id, profileId)}/consent`,
      { consent },
    ),

  archiveProfile: (id: UUID, profileId: UUID) =>
    mutate<SharingRecord>(
      `${profile(id, profileId)}/archive`,
    ),

  permissions: (
    id: UUID,
    profileId: UUID,
    offset = 0,
    limit = 50,
  ) =>
    read<Page<FamilyPermission>>(
      `${profile(id, profileId)}/permissions?${page(offset, limit)}`,
    ),

  grantPermission: (
    id: UUID,
    profileId: UUID,
    data: FamilyPermissionInput,
  ) =>
    mutate<SharingRecord>(
      `${profile(id, profileId)}/permissions`,
      data,
    ),

  revokePermission: (
    id: UUID,
    profileId: UUID,
    permissionId: UUID,
  ) =>
    mutate<SharingRecord>(
      `${profile(id, profileId)}/permissions/${encodeURIComponent(permissionId)}`,
      undefined,
      "DELETE",
    ),
}
