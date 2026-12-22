import { read, write } from "@/services/auth"

import type {
  UUID,
  Page,
  SharingRecord,
  DocumentGrantInput,
  DocumentGrant,
  SharedLinkInput,
  SharedLink,
  CreatedSharedLink,
} from "./types"

const base = "/sharing"

const documentPath = (id: UUID) =>
  `${base}/documents/${encodeURIComponent(id)}`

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

export const sharingApi = {
  outgoing: (offset = 0, limit = 50) =>
    read<Page<DocumentGrant>>(
      `${base}/outgoing?offset=${offset}&limit=${limit}`,
    ),

  incoming: (offset = 0, limit = 50) =>
    read<Page<DocumentGrant>>(
      `${base}/incoming?offset=${offset}&limit=${limit}`,
    ),

  grant: (documentId: UUID, data: DocumentGrantInput) =>
    mutate<SharingRecord>(
      `${documentPath(documentId)}/grants`,
      data,
    ),

  revoke: (documentId: UUID, grantId: UUID) =>
    mutate<SharingRecord>(
      `${documentPath(documentId)}/grants/${encodeURIComponent(grantId)}`,
      undefined,
      "DELETE",
    ),

  links: (offset = 0, limit = 50) =>
    read<Page<SharedLink>>(
      `${base}/links?offset=${offset}&limit=${limit}`,
    ),

  createLink: (documentId: UUID, data: SharedLinkInput) =>
    mutate<CreatedSharedLink>(
      `${documentPath(documentId)}/links`,
      data,
    ),

  revokeLink: (documentId: UUID, linkId: UUID) =>
    mutate<SharingRecord>(
      `${documentPath(documentId)}/links/${encodeURIComponent(linkId)}`,
      undefined,
      "DELETE",
    ),
}
