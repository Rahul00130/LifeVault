import type { UploadStage } from "./client"
import { useEffect, useRef, useState, type FormEvent } from "react"
import { CloudUpload, FileText, X } from "lucide-react"
import { Notice } from "@/features/auth/components"
import {
  type Catalog,
  type Detail,
  message,
  sizeLabel,
  uploadFile,
} from "./client"

type Item = {
  file: File
  id: string
  title: string
  stage?: UploadStage
  status:
    "ready" | "uploading" | "processing" | "success" | "failed" | "cancelled"
  sent: number
  total: number
  error?: string
  duplicate?: boolean
  document?: string
}

export function formDetails(form: HTMLFormElement) {
  const data = new FormData(form)
  function string(name: string) {
    return String(data.get(name) ?? "")
  }
  return {
    title: string("title"),
    folder_id: string("folder") || null,
    category_id: string("category") || null,
    description: string("description"),
    issuer: string("issuer"),
    document_date: string("date") || null,
    expires_on: string("expiry") || null,
    tags: data.getAll("tags").map(String),
  }
}

export function Fields({
  catalog,
  detail,
  folder,
}: {
  catalog: Catalog
  detail?: Detail
  folder?: string
}) {
  return (
    <div className="vault-fields">
      <label className="lv-field">
        Category
        <select name="category" defaultValue={detail?.category_id ?? ""}>
          <option value="">Uncategorised</option>
          {catalog.categories.map((category) => (
            <option key={category.id} value={category.id}>
              {category.name}
            </option>
          ))}
        </select>
      </label>
      <label className="lv-field">
        Folder
        <select name="folder" defaultValue={detail?.folder_id ?? folder ?? ""}>
          <option value="">Vault root</option>
          {catalog.folders.map((item) => (
            <option key={item.id} value={item.id}>
              {item.name}
            </option>
          ))}
        </select>
      </label>
      <label className="lv-field">
        Issuer
        <input name="issuer" maxLength={180} defaultValue={detail?.issuer} />
      </label>
      <label className="lv-field">
        Document date
        <input
          name="date"
          type="date"
          defaultValue={detail?.document_date ?? ""}
        />
      </label>
      <label className="lv-field">
        Expiry date
        <input
          name="expiry"
          type="date"
          defaultValue={detail?.expires_on ?? ""}
        />
      </label>
      <label className="lv-field vault-field-wide">
        Description
        <textarea
          name="description"
          rows={3}
          maxLength={4000}
          defaultValue={detail?.description}
        />
      </label>
      {catalog.tags.length > 0 && (
        <fieldset className="vault-tags vault-field-wide">
          <legend>Tags</legend>
          {catalog.tags.map((t) => (
            <label key={t.id}>
              <input
                type="checkbox"
                name="tags"
                value={t.id}
                defaultChecked={detail?.tags.includes(t.id)}
              />{" "}
              {t.name}
            </label>
          ))}
        </fieldset>
      )}
    </div>
  )
}

export function UploadDialog({
  catalog,
  folder,
  target,
  changed,
  closed,
}: {
  catalog: Catalog
  folder?: string
  target?: Detail
  changed: () => void
  closed: () => void
}) {
  const dialog = useRef<HTMLDialogElement>(null)
  const fileInput = useRef<HTMLInputElement>(null)
  const active = useRef<AbortController | null>(null)
  const form = useRef<HTMLFormElement>(null)
  const [items, setItems] = useState<Item[]>([])
  const [busy, setBusy] = useState(false)
  const [notice, setNotice] = useState<string>()
  const [dragging, setDragging] = useState(false)
  useEffect(() => {
    dialog.current?.showModal()
    return () => active.current?.abort()
  }, [])
  function patch(id: string, fields: Partial<Item>) {
    setItems((current) =>
      current.map((item) => (item.id === id ? { ...item, ...fields } : item)),
    )
  }
  function add(files: File[]) {
    if (busy) return
    setNotice(undefined)
    const limit = target ? 1 : 10
    if (files.length + items.length > limit) {
      setNotice(
        `Choose up to ${limit} file${limit === 1 ? "" : "s"} per selection.`,
      )
      return
    }
    if (
      files.some(
        (file) => file.size > catalog.max_file_bytes || file.size === 0,
      )
    ) {
      setNotice("Choose nonempty files within the configured size limit.")
      return
    }
    if (
      [...items.map((item) => item.file), ...files].reduce(
        (sum, file) => sum + file.size,
        0,
      ) >
      100 * 1024 ** 2
    ) {
      setNotice("The upload queue can contain up to 100 MiB.")
      return
    }
    setItems((current) => [
      ...current,
      ...files.map((file): Item => ({
        file,
        id: crypto.randomUUID(),
        title: file.name.replace(/\.[^.]+$/, "").slice(0, 180),
        status: "ready",
        sent: 0,
        total: 0,
      })),
    ])
  }
  async function submit(queue: Item[], keepCopy = false) {
    if (
      !form.current ||
      !form.current.reportValidity() ||
      busy ||
      !queue.length
    )
      return
    const settings = formDetails(form.current)
    const note = String(new FormData(form.current).get("note") ?? "")
    setBusy(true)
    setNotice(undefined)
    const controller = new AbortController()
    active.current = controller
    try {
      for (const entry of queue) {
        if (controller.signal.aborted) break
        patch(entry.id, {
          status: "uploading",
          stage: undefined,
          sent: 0,
          total: 0,
          error: undefined,
          duplicate: false,
        })
        try {
          const result = await uploadFile(
            entry.file,
            {
              ...settings,
              title: entry.title,
              upload_id: entry.id,
              target_document_id: target?.id ?? null,
              note,
              duplicate: keepCopy ? "copy" : "reject",
            },
            controller.signal,
            (sent, total) =>
              patch(entry.id, {
                sent,
                total,
                status: sent === total ? "processing" : "uploading",
              }),
            (stage) => patch(entry.id, { stage }),
          )
          patch(entry.id, { status: "success", document: result.id })
          changed()
        } catch (error) {
          if (controller.signal.aborted) {
            patch(entry.id, {
              status: "cancelled",
              error:
                "Transfer cancelled. The server may have completed; retry uses the same upload ID.",
            })
            changed()
          } else {
            patch(entry.id, {
              status: "failed",
              error: message(error),
              duplicate:
                error instanceof Error &&
                error.message === "duplicate_document",
            })
          }
        }
      }
    } finally {
      active.current = null
      setBusy(false)
    }
  }
  function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    void submit(
      items.filter(
        (item) => item.status === "ready" || item.status === "cancelled",
      ),
    )
  }
  return (
    <dialog
      ref={dialog}
      className="vault-modal"
      onCancel={(event) => {
        event.preventDefault()
        if (!busy) closed()
      }}
    >
      <div className="vault-row">
        <div>
          <p className="lv-kicker">Secure transfer</p>
          <h2>{target ? "Upload a version" : "Upload documents"}</h2>
        </div>
        <button
          className="lv-icon"
          aria-label="Close upload"
          disabled={busy}
          onClick={closed}
        >
          <X size={19} />
        </button>
      </div>
      <form className="lv-form" ref={form} onSubmit={onSubmit}>
        <div
          className="vault-drop"
          data-dragging={dragging}
          onDragOver={(event) => {
            event.preventDefault()
            setDragging(true)
          }}
          onDragLeave={() => setDragging(false)}
          onDrop={(event) => {
            event.preventDefault()
            setDragging(false)
            add(Array.from(event.dataTransfer.files))
          }}
        >
          <CloudUpload size={33} aria-hidden />
          <strong>Drop files here</strong>
          <p>
            PDF, images, text and Office files. Up to{" "}
            {sizeLabel(catalog.max_file_bytes)} each.
          </p>
          <input
            ref={fileInput}
            hidden
            type="file"
            multiple={!target}
            aria-label="Choose vault files"
            accept=".pdf,.jpg,.jpeg,.png,.webp,.txt,.docx,.xlsx,.pptx"
            onChange={(event) => {
              if (event.target.files) add(Array.from(event.target.files))
              event.target.value = ""
            }}
          />
          <button
            type="button"
            className="lv-secondary"
            disabled={busy}
            onClick={() => fileInput.current?.click()}
          >
            Browse files
          </button>
        </div>
        <Notice text={notice} />
        {items.map((item) => (
          <div key={item.id} className="vault-upload-item">
            <FileText aria-hidden size={20} />
            <div>
              <label className="lv-field">
                Title for {item.file.name}
                <input
                  required
                  maxLength={180}
                  value={item.title}
                  disabled={busy || item.status === "success"}
                  onChange={(event) =>
                    patch(item.id, { title: event.target.value })
                  }
                />
              </label>
              <span aria-live="polite">
                {sizeLabel(item.file.size)} ·{" "}
                {item.status === "processing"
                  ? item.stage === "scanning"
                    ? "Scanning file"
                    : item.stage === "validating"
                      ? "Validating file"
                      : item.stage === "encrypting"
                        ? "Encrypting and publishing"
                        : "Processing on server"
                  : item.status === "success"
                    ? "Encrypted and stored"
                    : item.status}
              </span>
              {item.total > 0 && (
                <progress
                  aria-label={item.file.name + " transfer"}
                  max={item.total}
                  value={item.sent}
                />
              )}
              {item.error && <p role="alert">{item.error}</p>}
              {item.status === "failed" && (
                <button
                  className="lv-secondary"
                  type="button"
                  disabled={busy}
                  onClick={() => void submit([item], item.duplicate)}
                >
                  {item.duplicate ? "Keep a separate copy" : "Retry file"}
                </button>
              )}
              {item.document && (
                <a href={`/app/vault/documents/${item.document}`}>
                  Open document
                </a>
              )}
            </div>
            {item.status !== "success" && (
              <button
                className="lv-icon"
                type="button"
                aria-label={`Remove ${item.file.name}`}
                disabled={busy}
                onClick={() =>
                  setItems((current) =>
                    current.filter((file) => file.id !== item.id),
                  )
                }
              >
                <X size={16} />
              </button>
            )}
          </div>
        ))}
        <fieldset disabled={busy} className="vault-plain-fieldset">
          {target ? (
            <label className="lv-field">
              Version note
              <input name="note" maxLength={1000} />
            </label>
          ) : (
            <Fields catalog={catalog} folder={folder} />
          )}
        </fieldset>
        <div className="vault-actions">
          <button
            type="submit"
            className="lv-primary"
            disabled={
              busy ||
              !items.some(
                (i) => i.status === "ready" || i.status === "cancelled",
              )
            }
          >
            Start upload
          </button>
          {busy && (
            <button
              className="lv-secondary"
              type="button"
              onClick={() => active.current?.abort()}
            >
              Cancel transfer
            </button>
          )}
        </div>
      </form>
    </dialog>
  )
}

export function Confirm({
  title,
  description,
  yes,
  close,
}: {
  title: string
  description: string
  yes: () => void
  close: () => void
}) {
  const dialog = useRef<HTMLDialogElement>(null)
  useEffect(() => dialog.current?.showModal(), [])
  return (
    <dialog
      ref={dialog}
      className="vault-modal vault-confirm"
      onCancel={(event) => {
        event.preventDefault()
        close()
      }}
    >
      <h2>{title}</h2>
      <p>{description}</p>
      <div className="vault-actions">
        <button
          className="lv-secondary"
          autoFocus
          type="button"
          onClick={close}
        >
          Cancel
        </button>
        <button className="lv-primary" type="button" onClick={yes}>
          Confirm
        </button>
      </div>
    </dialog>
  )
}
