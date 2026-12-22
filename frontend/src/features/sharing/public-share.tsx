import { useEffect, useRef, useState } from "react"
import { Link } from "react-router"
import "./sharing.css"

export function PublicSharePage() {
  const [token, setToken] = useState(
    () => window.location.hash.slice(1),
  )

  const [password, setPassword] = useState("")
  const [page, setPage] = useState("1")
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")
  const [preview, setPreview] = useState("")

  const objectUrl = useRef("")
  const activeRequest = useRef<AbortController | null>(null)

  useEffect(() => {
    window.history.replaceState(
      window.history.state,
      "",
      window.location.pathname,
    )

    return () => {
      activeRequest.current?.abort()

      if (objectUrl.current) {
        URL.revokeObjectURL(objectUrl.current)
        objectUrl.current = ""
      }
    }
  }, [])

  function clearPreview() {
    if (objectUrl.current) {
      URL.revokeObjectURL(objectUrl.current)
      objectUrl.current = ""
    }

    setPreview("")
  }

  async function access(
    mode: "preview" | "download",
  ) {
    if (activeRequest.current) return

    if (!/^[A-Za-z0-9_-]{43}$/.test(token)) {
      setError("Invalid or missing secure link.")
      return
    }

    const pageNumber = Number(page)

    if (
      !Number.isInteger(pageNumber) ||
      pageNumber < 1 ||
      pageNumber > 12
    ) {
      setError("Select a page between 1 and 12.")
      return
    }

    const controller = new AbortController()
    activeRequest.current = controller

    setBusy(true)
    setError("")
    clearPreview()

    try {
      const response = await fetch(
        `/api/v1/public/sharing/${mode}`,
        {
          method: "POST",
          credentials: "omit",
          cache: "no-store",
          redirect: "error",
          referrerPolicy: "no-referrer",
          headers: {
            "Content-Type": "application/json",
          },
          body: JSON.stringify({
            token,
            password: password || null,
            page: pageNumber,
          }),
          signal: AbortSignal.any([
            controller.signal,
            AbortSignal.timeout(30000),
          ]),
        },
      )

      if (!response.ok) {
        throw new Error("Access unavailable.")
      }

      const mime = response.headers
        .get("content-type")
        ?.split(";")[0]
        ?.trim()

      if (mode === "preview" && mime !== "image/png") {
        throw new Error("Invalid preview.")
      }

      const blob = await response.blob()

      if (controller.signal.aborted) return

      const url = URL.createObjectURL(blob)

      if (mode === "preview") {
        objectUrl.current = url
        setPreview(url)
      } else {
        const anchor = document.createElement("a")
        anchor.href = url
        anchor.download = "shared-document.bin"
        anchor.rel = "noreferrer"

        document.body.appendChild(anchor)
        anchor.click()
        anchor.remove()

        window.setTimeout(
          () => URL.revokeObjectURL(url),
          30000,
        )
      }
    } catch {
      if (!controller.signal.aborted) {
        setError(
          "Document access unavailable. The link may be invalid, expired, restricted or disabled.",
        )
      }
    } finally {
      if (activeRequest.current === controller) {
        activeRequest.current = null
        setBusy(false)
        setPassword("")
      }
    }
  }

  function closeAccess() {
    activeRequest.current?.abort()
    activeRequest.current = null
    clearPreview()
    setToken("")
    setPassword("")
    setBusy(false)
    setError("")
  }

  return (
    <main className="lv-sharing">
      <div
        className="lv-sharing-record lv-sharing-form"
        style={{
          maxWidth: 720,
          margin: "40px auto",
        }}
      >
        <h1>LifeVault Secure Share</h1>

        <p>
          Access a document shared through a restricted link.
        </p>

        <p>
          Each successful preview or download request may
          consume one permitted access.
        </p>

        {!token && (
          <p role="alert">
            No secure link is available. Open the original
            link again to request access.
          </p>
        )}

        {error && <p role="alert">{error}</p>}

        <form
          className="lv-sharing-form"
          onSubmit={(event) => {
            event.preventDefault()
            void access("preview")
          }}
        >
          <label>
            Link password (if required)
            <input
              type="password"
              autoComplete="off"
              maxLength={128}
              disabled={busy || !token}
              value={password}
              onChange={(event) =>
                setPassword(event.target.value)
              }
            />
          </label>

          <label>
            Preview page
            <input
              type="number"
              min={1}
              max={12}
              step={1}
              required
              value={page}
              disabled={busy || !token}
              onChange={(event) =>
                setPage(event.target.value)
              }
            />
          </label>

          <div className="lv-sharing-actions">
            <button
              className="lv-primary"
              disabled={busy || !token}
            >
              {busy ? "Requesting access..." : "View document"}
            </button>

            <button
              type="button"
              className="lv-secondary"
              disabled={busy || !token}
              onClick={() => void access("download")}
            >
              Request download
            </button>

            <button
              type="button"
              className="lv-secondary"
              onClick={closeAccess}
            >
              Close access
            </button>
          </div>
        </form>

        {preview && (
          <div className="lv-sharing-preview">
            <img
              src={preview}
              alt="Secure shared document preview"
              referrerPolicy="no-referrer"
            />
          </div>
        )}

        <p>
          Downloading is allowed only when the document
          owner has granted download permission.
        </p>

        <Link to="/">Return to LifeVault</Link>
      </div>
    </main>
  )
}
