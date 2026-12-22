import { read, write } from "@/services/auth"

import type {
  UUID,
  Page,
  EmergencyGrant,
  EmergencyGrantInput,
  EmergencyRequest,
  SharingRecord,
} from "./types"

const base = "/sharing/emergency"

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

export const emergencyApi = {
  grants: (
    direction: "incoming" | "outgoing" = "outgoing",
    offset = 0,
    limit = 50,
  ) =>
    read<Page<EmergencyGrant>>(
      `${base}/grants?direction=${direction}&offset=${offset}&limit=${limit}`,
    ),

  createGrant: (
    documentId: UUID,
    data: EmergencyGrantInput,
  ) =>
    mutate<EmergencyGrant>(
      `${base}/documents/${encodeURIComponent(documentId)}/grants`,
      data,
    ),

  revokeGrant: (
    documentId: UUID,
    grantId: UUID,
  ) =>
    mutate<SharingRecord>(
      `${base}/documents/${encodeURIComponent(documentId)}/grants/${encodeURIComponent(grantId)}`,
      undefined,
      "DELETE",
    ),

  requests: (
    direction: "received" | "submitted" = "received",
    offset = 0,
    limit = 50,
  ) =>
    read<Page<EmergencyRequest>>(
      `${base}/requests?direction=${direction}&offset=${offset}&limit=${limit}`,
    ),

  requestAccess: (grant_id: UUID) =>
    mutate<EmergencyRequest>(
      `${base}/requests`,
      { grant_id },
    ),

  review: (
    requestId: UUID,
    decision: "approve" | "deny",
  ) =>
    mutate<EmergencyRequest>(
      `${base}/requests/${encodeURIComponent(requestId)}/review`,
      { decision },
    ),

  revokeRequest: (requestId: UUID) =>
    mutate<EmergencyRequest>(
      `${base}/requests/${encodeURIComponent(requestId)}`,
      undefined,
      "DELETE",
    ),
}
