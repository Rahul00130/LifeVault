import { AuthError, csrfValue, read } from "@/services/auth"

export interface Item {
  id: string
  title: string
  folder_id: string | null
  category_id: string | null
  created_at: string
  updated_at: string
  document_date: string | null
  expires_on: string | null
  deleted_at: string | null
  favourite: boolean
  version: number
  version_id: string
  mime: string
  size: number
}
export interface Version {
  id: string
  number: number
  filename: string
  mime: string
  size: number
  created_at: string
  note: string
}
export interface Detail extends Item {
  insights?: {
    category_hint: string | null
    completeness: number
    recommendations: string[]
    sensitive_fields: { field: string; kinds: string[]; suggestion: string }[]
  }
  description: string
  issuer: string
  tags: string[]
  versions: Version[]
  activity: { event: string; at: string }[]
}
export interface Folder {
  id: string
  name: string
  parent_id: string | null
  count: number
}
export type UploadStage = "received" | "scanning" | "validating" | "encrypting"
export type UploadStatus =
  | "ready"
  | "synthetic_ready"
  | "recovery_pending"
  | "scanner_unavailable"
  | "temporarily_unavailable"
export const activationLabel: Record<UploadStatus, string> = {
  ready: "Vault ready for uploads",
  synthetic_ready: import.meta.env.VITE_LIFEVAULT_MODE === "demo"
    ? "Demo uploads accept only the supplied sample files."
    : "Vault ready for synthetic test uploads",
  recovery_pending:
    "Uploads paused. Live key recovery verification is pending.",
  scanner_unavailable:
    "Uploads paused. Local scanner or signature database is unavailable.",
  temporarily_unavailable: "Uploads are temporarily unavailable.",
}

export interface Catalog {
  folders: Folder[]
  categories: { id: string; name: string; code: string }[]
  tags: { id: string; name: string }[]
  uploads_enabled: boolean
  upload_status: UploadStatus
  max_file_bytes: number
}
export interface Stats {
  documents: number
  versions: number
  folders: number
  favourites: number
  used: number
  quota: number
  remaining: number
  trash_bytes: number
  categories: { name: string; count: number }[]
}
export type VaultAction =
  "move" | "trash" | "restore" | "purge" | "favourite" | "unfavourite"
export const sizeLabel = (bytes: number) =>
  bytes < 1024
    ? bytes + " B"
    : bytes < 1024 ** 2
      ? (bytes / 1024).toFixed(1) + " KiB"
      : (bytes / 1024 ** 2).toFixed(1) + " MiB"
export const dateLabel = (date: string) => new Date(date).toLocaleDateString()
export const fileUrl = (
  document: string,
  version: string,
  purpose: "download" | "preview",
) => `/api/v1/vault/documents/${document}/versions/${version}/${purpose}`
export function message(error: unknown) {
  const code = error instanceof Error ? error.message : ""
  const text: Record<string, string> = {
    demo_sample_required: "Choose a supplied demo file. Personal files are not accepted in this workspace.",
    scanner_unavailable:
      "A local malware scanner must be available before uploads can start.",
    scanner_busy: "The local scanner is busy. Retry this file shortly.",
    scanner_detected: "The file was rejected by the scanner.",
    scanner_error:
      "The local scanner could not verify this file. Check scanner health and signature freshness.",
    vault_upload_disabled: "Uploads are temporarily unavailable.",
    vault_recovery_required:
      "Uploads require verified key recovery and a configured scanner.",
    offline: "The vault could not reach the API. Try again.",
    duplicate_document:
      "This content already exists in your vault. Keep a separate copy or add a version from the existing document.",
    unsupported_or_invalid_file:
      "This file format or structure is unsupported.",
    invalid_filename: "Choose a file with a valid filename.",
    file_too_large: "This file exceeds the configured size limit.",
    vault_quota_exceeded: "This upload would exceed your storage quota.",
    invalid_folder_nesting:
      "Choose a folder outside its own tree and within eight levels.",
    folder_not_empty: "Move the folder contents before deleting it.",
    duplicate_tag: "A tag with this name already exists.",
    tag_in_use: "Remove this tag from its documents before deleting it.",
    vault_item_unavailable: "This item is unavailable.",
    narrow_vault_search:
      "Apply a narrower category, folder, or date filter to search this collection.",
    upload_pending:
      "This upload is pending recovery. Check the vault before retrying.",
    vault_change_in_progress:
      "Another change is in progress. Try again shortly.",
  }
  return (
    text[code] ??
    (code
      ? code.replaceAll("_", " ")
      : "The vault operation could not be completed.")
  )
}

export async function uploadFile(
  file: File,
  metadata: Record<string, unknown>,
  signal: AbortSignal,
  transfer: (sent: number, total: number) => void,
  onStage: (stage: UploadStage) => void,
) {
  await read("/auth/me", signal)
  const csrf = await csrfValue()
  signal.throwIfAborted()
  return new Promise<{ id: string; version_id: string }>((resolve, reject) => {
    const body = new FormData()
    body.append("metadata", JSON.stringify(metadata))
    body.append("file", file)
    const xhr = new XMLHttpRequest()
    xhr.open("POST", "/api/v1/vault/uploads")
    xhr.setRequestHeader("X-CSRF-Token", csrf)
    xhr.timeout = 240_000
    xhr.responseType = "json"
    const cancel = () => xhr.abort()
    signal.addEventListener("abort", cancel, { once: true })
    xhr.onabort = () =>
      reject(new DOMException("Transfer cancelled", "AbortError"))
    xhr.onerror = xhr.ontimeout = () => reject(new AuthError(503, "offline"))
    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable) transfer(event.loaded, event.total)
    }
    const progress = new AbortController()
    let timer: number | undefined
    let pending = false
    const poll = async () => {
      if (pending || progress.signal.aborted) return
      pending = true
      try {
        const result = await read<{ stage: UploadStage | null }>(
          "/vault/uploads/" +
            encodeURIComponent(String(metadata.upload_id)) +
            "/status",
          progress.signal,
        )
        if (!progress.signal.aborted && result.stage) onStage(result.stage)
      } catch {
        // The upload response is authoritative if the progress request fails.
      } finally {
        pending = false
      }
    }
    xhr.upload.onload = (event) => {
      if (event.lengthComputable) transfer(event.total, event.total)
      void poll()
      timer = window.setInterval(() => void poll(), 850)
    }
    xhr.onloadend = () => {
      signal.removeEventListener("abort", cancel)
      progress.abort()
      if (timer !== undefined) window.clearInterval(timer)
    }
    xhr.onload = () => {
      if (xhr.status === 201) resolve(xhr.response)
      else
        reject(
          new AuthError(xhr.status, xhr.response?.detail ?? "upload_failed"),
        )
    }
    xhr.send(body)
  })
}
