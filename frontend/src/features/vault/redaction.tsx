import { useEffect, useRef, useState } from "react"
import { fileUrl } from "./client"
import { csrfValue } from "@/services/auth"

type Area = { left: number; top: number; right: number; bottom: number }
const initial: Area = { left: 20, top: 20, right: 80, bottom: 40 }

function paint(canvas: HTMLCanvasElement, image: CanvasImageSource, areas: Area[]) {
  const ctx = canvas.getContext("2d")
  if (!ctx) throw new Error("Canvas unavailable")
  ctx.fillStyle = "white"
  ctx.fillRect(0, 0, canvas.width, canvas.height)
  ctx.drawImage(image, 0, 0)
  ctx.fillStyle = "black"
  for (const area of areas) {
    const left = Math.floor(area.left * canvas.width / 100)
    const top = Math.floor(area.top * canvas.height / 100)
    ctx.fillRect(left, top, Math.ceil(area.right * canvas.width / 100) - left,
      Math.ceil(area.bottom * canvas.height / 100) - top)
  }
}

type Props = { source: string; documentId: string; versionId: string }

export function Redaction({ source, documentId, versionId, saved, onReview, onEdit }: Props & {
  saved?: Area[]
  onReview?: (areas: Area[]) => void
  onEdit?: () => void
}) {
  const canvas = useRef<HTMLCanvasElement>(null)
  const [image, setImage] = useState<HTMLImageElement>()
  const [areas, setAreas] = useState<Area[]>(saved?.slice(0, -1) ?? [])
  const [box, setBox] = useState(saved?.at(-1) ?? initial)
  const [clear, setClear] = useState(saved?.length === 0)
  const [error, setError] = useState("")
  const [busy, setBusy] = useState(false)
  const abort = useRef<AbortController | null>(null)
  useEffect(() => {
    const img = new Image()
    img.onload = () => setImage(img)
    img.onerror = () => setError("Preview could not be decoded.")
    img.src = source
    return () => {
      img.onload = img.onerror = null
      abort.current?.abort()
    }
  }, [source])
  const valid = box.left < box.right && box.top < box.bottom
  useEffect(() => {
    const out = canvas.current
    if (!image || !out) return
    out.width = image.naturalWidth
    out.height = image.naturalHeight
    paint(out, image, clear ? [] : valid ? [...areas, box] : areas)
  }, [image, areas, box, valid, clear])

  async function download() {
    if (!valid || busy || !image) return
    const controller = new AbortController()
    abort.current = controller
    setBusy(true)
    setError("")
    try {
      const response = await fetch(fileUrl(documentId, versionId, "preview"), {
        cache: "no-store", signal: controller.signal, redirect: "error",
      })
      if (!response.ok || response.headers.get("content-type") !== "image/png") throw new Error()
      const fresh = await createImageBitmap(await response.blob())
      const out = document.createElement("canvas")
      try {
        if (fresh.width !== image.naturalWidth || fresh.height !== image.naturalHeight) throw new Error()
        out.width = fresh.width
        out.height = fresh.height
        paint(out, fresh, [...areas, box])
      } finally {
        fresh.close()
      }
      const blob = await new Promise<Blob | null>(resolve => out.toBlob(resolve, "image/png"))
      if (!blob || controller.signal.aborted) throw new Error()
      const anchor = document.createElement("a")
      anchor.href = URL.createObjectURL(blob)
      anchor.download = "redacted-page-1.png"
      anchor.click()
      window.setTimeout(() => URL.revokeObjectURL(anchor.href), 1000)
    } catch {
      if (!controller.signal.aborted) setError("Export failed. Check access and reload the document.")
    } finally {
      setBusy(false)
    }
  }

  const editor = <>
      <canvas ref={canvas} className="my-3 w-full" aria-label="Redacted page preview" />
      <fieldset disabled={busy || !image} className="grid gap-2">
        {onReview && <label><input type="checkbox" checked={clear} onChange={event => {
          setClear(event.target.checked)
          onEdit?.()
        }} /> Leave this page unmasked</label>}
        {!clear && <><p>Mask {areas.length + 1} · edges measured from the top left</p>
        {(["left", "right", "top", "bottom"] as const).map(edge => (
          <label className="grid grid-cols-[7rem_1fr] items-center capitalize" key={edge}>
            {edge} {box[edge]}%
            <input type="range" min={0} max={100} value={box[edge]} aria-label={edge}
              onChange={event => { onEdit?.(); setBox({ ...box, [edge]: Number(event.target.value) }) }} />
          </label>
        ))}
        {!valid && <p role="alert">Move the right and bottom edges beyond the left and top edges.</p>}
        <div className="vault-actions">
          <button className="lv-secondary" disabled={!valid || areas.length >= 31}
            onClick={() => { onEdit?.(); setAreas([...areas, box]); setBox(initial) }}>
            Add another mask
          </button>
          <button className="lv-secondary" disabled={!areas.length} onClick={() => {
            onEdit?.()
            setBox(areas.at(-1) ?? initial)
            setAreas(areas.slice(0, -1))
          }}>Undo last mask</button>
        </div></>}
        {onReview ? (
          <button className="lv-primary" disabled={!clear && !valid}
            onClick={() => onReview(clear ? [] : [...areas, box])}>
            Confirm page
          </button>
        ) : <button className="lv-primary" disabled={!valid} onClick={() => void download()}>
            {busy ? "Preparing PNG…" : "Download redacted PNG"}
          </button>}
      </fieldset>
      {error && <p role="alert">{error}</p>}
    </>
  return onReview ? editor : (
    <details className="vault-pane mt-3">
      <summary>Redact preview</summary>
      <p>Black areas replace pixels in a new PNG at preview resolution. Review the copy before sharing.</p>
      {editor}
    </details>
  )
}

export function PdfRedaction({ documentId, versionId }: Omit<Props, "source">) {
  const [open, setOpen] = useState(false)
  const [count, setCount] = useState(0)
  const [page, setPage] = useState(1)
  const [loaded, setLoaded] = useState<{ page: number; url: string }>()
  const [reviews, setReviews] = useState<Record<number, Area[]>>({})
  const [error, setError] = useState("")
  const [busy, setBusy] = useState(false)
  const [retry, setRetry] = useState(0)
  const pending = useRef<AbortController | null>(null)
  const endpoint = `/api/v1/vault/documents/${documentId}/versions/${versionId}/redaction`
  const reviewed = Object.keys(reviews).length
  const ready = count > 0 && reviewed === count && Object.values(reviews).some(items => items.length)
  useEffect(() => {
    if (!open) return
    const controller = new AbortController()
    const options = { signal: controller.signal, cache: "no-store", redirect: "error" } as const
    let url = ""
    void (async () => {
      if (!count) {
        const response = await fetch(endpoint, options)
        if (!response.ok) throw new Error()
        const total: number = await response.json()
        if (!Number.isInteger(total) || total < 1 || total > 100) throw new Error()
        if (!controller.signal.aborted) setCount(total)
        return
      }
      const response = await fetch(endpoint + "?page=" + page, options)
      if (!response.ok || response.headers.get("content-type") !== "image/png") throw new Error()
      const data = await response.blob()
      if (!controller.signal.aborted) {
        url = URL.createObjectURL(data)
        setLoaded({ page, url })
      }
    })().catch(() => {
      if (!controller.signal.aborted) setError("Unable to load this page. Check access and retry.")
    })
    return () => {
      controller.abort()
      pending.current?.abort()
      if (url) URL.revokeObjectURL(url)
    }
  }, [open, count, endpoint, page, retry])

  async function save() {
    if (!ready || busy) return
    const controller = new AbortController()
    pending.current = controller
    setBusy(true)
    setError("")
    try {
      const response = await fetch(endpoint, {
        method: "POST", cache: "no-store", signal: controller.signal, redirect: "error",
        headers: { "Content-Type": "application/json", "X-CSRF-Token": await csrfValue() },
        body: JSON.stringify({ pages: Array.from({ length: count }, (_, index) =>
          ({ masks: reviews[index + 1], reviewed: true })) }),
      })
      if (!response.ok || response.headers.get("content-type") !== "application/pdf") throw new Error()
      const data = await response.blob()
      if (controller.signal.aborted) return
      const a = document.createElement("a")
      a.href = URL.createObjectURL(data)
      a.download = "redacted.pdf"
      a.click()
      window.setTimeout(() => URL.revokeObjectURL(a.href), 1000)
    } catch {
      if (!controller.signal.aborted) setError("PDF export failed. Check access and file size before retrying.")
    } finally {
      setBusy(false)
    }
  }

  function go(next: number) {
    setError("")
    setLoaded(undefined)
    setPage(next)
  }

  return <details className="vault-pane mt-3" onToggle={event => {
    setOpen(event.currentTarget.open)
    if (!event.currentTarget.open) setLoaded(undefined)
  }}>
    <summary>Redact PDF</summary>
    <p>Review every page. The new PDF contains only flattened preview images. Links, annotations,
      selectable text and attachments are removed. The original stays in your vault.</p>
    {error && <div role="alert">{error} <button className="lv-secondary" onClick={() => {
      go(page)
      setRetry(retry + 1)
    }}>Retry page</button></div>}
    {count > 0 && <p role="status">Page {page} of {count} · {reviewed} confirmed</p>}
    <fieldset disabled={busy}>
      {loaded?.page === page ? <Redaction key={loaded.url} source={loaded.url}
        documentId={documentId} versionId={versionId} saved={reviews[page]}
        onEdit={() => setReviews(previous => {
          const next = { ...previous }
          delete next[page]
          return next
        })}
        onReview={masks => {
          setReviews({ ...reviews, [page]: masks })
          if (page < count) go(page + 1)
        }} /> : !error && <p role="status">Loading page…</p>}
      <div className="vault-actions mt-3">
        <button className="lv-secondary" disabled={page <= 1} onClick={() => go(page - 1)}>Previous page</button>
        <button className="lv-secondary" disabled={page >= count} onClick={() => go(page + 1)}>Next page</button>
        <button className="lv-primary" disabled={!ready || !loaded} onClick={() => void save()}>
          {busy ? "Building PDF…" : "Download redacted PDF"}
        </button>
      </div>
      <small>Confirm each page after editing. Apply at least one mask before downloading.</small>
    </fieldset>
  </details>
}
