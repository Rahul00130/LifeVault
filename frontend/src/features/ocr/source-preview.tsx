import { useEffect, useRef, useState } from "react"
import { fileUrl } from "@/features/vault/client"

export type SourceBox = [number, number, number, number]
export type Evidence = { page: number; text: string; box?: SourceBox | null }

export function SourcePreview({
  documentId,
  versionId,
  pages,
  evidence,
}: {
  documentId: string
  versionId: string
  pages: number
  evidence: Evidence | null
}) {
  const [navigation, setNavigation] = useState<{
    evidence: Evidence | null
    page: number
  }>({ evidence: null, page: 1 })
  const page =
    navigation.evidence === evidence
      ? navigation.page
      : (evidence?.page ?? navigation.page)
  const [zoom, setZoom] = useState(100)
  const [mode, setMode] = useState<"width" | "page" | "zoom">("width")
  const [failed, setFailed] = useState<number | null>(null)
  const [loaded, setLoaded] = useState<number | null>(null)
  const target = useRef<HTMLSpanElement>(null)
  const region = useRef<HTMLDivElement>(null)
  const [aspect, setAspect] = useState(1)
  const chosen = evidence?.page === page ? evidence : null
  const box = chosen?.box
  useEffect(() => {
    if (evidence) {
      region.current?.scrollIntoView({ block: "nearest" })
    }
  }, [evidence])
  useEffect(() => {
    if (loaded === page && box)
      target.current?.scrollIntoView({ block: "nearest", inline: "nearest" })
  }, [box, loaded, page, mode, zoom])
  function turn(delta: number) {
    setNavigation({
      evidence,
      page: Math.max(1, Math.min(pages, page + delta)),
    })
  }
  function changeZoom(delta: number) {
    setMode("zoom")
    setZoom((current) => Math.max(50, Math.min(250, current + delta)))
  }
  return (
    <div className="vault-ocr-source" ref={region}>
      <div className="vault-row" aria-label="Preview controls" role="group">
        <button
          className="lv-secondary"
          type="button"
          disabled={page === 1}
          onClick={() => turn(-1)}
        >
          Previous page
        </button>
        <span aria-live="polite">
          Page {page} of {pages}
        </span>
        <button
          className="lv-secondary"
          type="button"
          disabled={page === pages}
          onClick={() => turn(1)}
        >
          Next page
        </button>
        <button
          className="lv-secondary"
          type="button"
          disabled={mode === "zoom" && zoom <= 50}
          onClick={() => changeZoom(-25)}
        >
          Zoom out
        </button>
        <button
          className="lv-secondary"
          type="button"
          disabled={mode === "zoom" && zoom >= 250}
          onClick={() => changeZoom(25)}
        >
          Zoom in
        </button>
        <button
          className="lv-secondary"
          type="button"
          aria-pressed={mode === "width"}
          onClick={() => setMode("width")}
        >
          Fit width
        </button>
        <button
          className="lv-secondary"
          type="button"
          aria-pressed={mode === "page"}
          onClick={() => setMode("page")}
        >
          Fit page
        </button>
        <button
          className="lv-secondary"
          type="button"
          onClick={() => {
            setZoom(100)
            setMode("width")
          }}
        >
          Reset zoom
        </button>
      </div>
      {failed === page && <p role="alert">Preview could not be loaded.</p>}
      <div
        className="vault-ocr-canvas"
        tabIndex={0}
        aria-label="Document preview. Left and right arrows turn pages."
        role="region"
        onKeyDown={(event) => {
          if (event.key === "ArrowLeft" || event.key === "ArrowRight") {
            event.preventDefault()
            turn(event.key === "ArrowLeft" ? -1 : 1)
          }
        }}
      >
        <div
          className="vault-ocr-paper"
          style={{
            width:
              mode === "zoom"
                ? `${zoom}%`
                : mode === "page"
                  ? `min(100%, ${60 * aspect}vh)`
                  : "100%",
          }}
        >
          <img
            key={page}
            alt={`Original document page ${page}`}
            src={fileUrl(documentId, versionId, "preview") + "?page=" + page}
            onError={() => setFailed(page)}
            onLoad={(event) => {
              const image = event.currentTarget
              setAspect(image.naturalWidth / image.naturalHeight)
              setLoaded(page)
              setFailed(null)
            }}
          />
          {box && loaded === page && failed !== page && (
            <span
              ref={target}
              className="vault-ocr-highlight"
              role="img"
              aria-label="Highlighted source evidence"
              style={{
                left: `${box[0] * 100}%`,
                top: `${box[1] * 100}%`,
                width: `${(box[2] - box[0]) * 100}%`,
                height: `${(box[3] - box[1]) * 100}%`,
              }}
            />
          )}
        </div>
      </div>
      {chosen && (
        <p>
          <mark>{chosen.text}</mark>
          {!box && " ? Original-page position unavailable."}
        </p>
      )}
    </div>
  )
}
