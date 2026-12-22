export type UUID = string

export type DocumentPermission = "view" | "download"

export type FamilyRole = "owner" | "manager" | "member"

export type ProfileScope = "view_profile" | "manage_profile"

export interface Page<T> {
  items: T[]
  offset: number
  limit: number
}

export interface DocumentGrantInput {
  recipient_id: UUID
  version_id?: UUID | null
  permission: DocumentPermission
  expires_hours?: number | null
}

export interface SharedLinkInput {
  version_id?: UUID | null
  permission: DocumentPermission
  expires_hours: number
  password?: string | null
  max_access_count?: number | null
}

export interface EmergencyGrantInput {
  grantee_id: UUID
  version_id?: UUID | null
  permission: DocumentPermission
  wait_seconds: number
  expires_hours: number
}

export interface FamilyPermissionInput {
  grantee_user_id: UUID
  scope: ProfileScope
  expires_hours?: number | null
}

export interface EmergencyGrant {
  id: UUID
  owner_id: UUID
  grantee_id: UUID
  document_id: UUID
  version_id: UUID | null
  permission: DocumentPermission
  wait_seconds: number
  status: "active" | "expired" | "revoked"
  authorized_at: string
  expires_at: string | null
  revoked_at: string | null
}

export interface EmergencyRequest {
  id: UUID
  owner_id: UUID
  grant_id: UUID
  requester_id: UUID
  status: "pending" | "approved" | "denied" | "revoked" | "expired"
  created_at: string
  eligible_at: string
  expires_at: string
  reviewed_at: string | null
  reviewed_by_id: UUID | null
  revoked_at: string | null
}

export interface SharedLink {
  id: UUID
  document_id: UUID
  version_id: UUID | null
  permission: DocumentPermission
  password_protected: boolean
  status: "active" | "expired" | "revoked" | "exhausted"
  access_count: number
  max_access_count: number | null
  created_at: string
  expires_at: string
  last_access_at: string | null
  revoked_at: string | null
}

export interface CreatedSharedLink extends SharedLink {
  token: string
}

export type SharingRecord = Record<string, unknown>


export interface FamilyGroup {
  id: UUID
  name: string
  role: FamilyRole
  created_at: string
  archived_at: string | null
}

export interface FamilyMember {
  id: UUID
  user_id: UUID
  role: FamilyRole
  joined_at: string
  is_current_user: boolean
}

export interface FamilyProfile {
  id: UUID
  family_group_id: UUID
  display_name: string
  linked_user_id: UUID | null
  profile_type: "linked" | "managed"
  consent_recorded_at: string | null
  is_controller: boolean
  created_at: string
}

export interface FamilyPermission {
  id: UUID
  profile_id: UUID
  grantee_user_id: UUID
  scope: ProfileScope
  status: "active" | "expired" | "revoked"
  created_at: string
  expires_at: string | null
  revoked_at: string | null
}

export interface DocumentGrant {
  id: UUID
  document_id: UUID
  version_id: UUID | null
  owner_id: UUID
  recipient_id: UUID
  permission: DocumentPermission
  status: "active" | "expired" | "revoked"
  created_at: string
  expires_at: string | null
  revoked_at: string | null
}
