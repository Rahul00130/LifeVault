import { useEffect, useRef, useState } from "react"
import { readBinary } from "@/services/auth"

interface DownloadProps {
  path: string
}

export function SecureDownload({ path }: DownloadProps) {
  return <DownloadSession key={path} path={path} />
}

function DownloadSession({ path }: DownloadProps) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")

  const active = useRef<AbortController | null>(null)

  useEffect(() => {
    return () => {
      active.current?.abort()
      active.current = null
    }
  }, [path])

  async function download() {
    if (active.current) return

    const controller = new AbortController()
    active.current = controller

    setBusy(true)
    setError("")

    try {
      const response = await readBinary(
        path,
        controller.signal,
      )

      const blob = await response.blob()

      controller.signal.throwIfAborted()

      const url = URL.createObjectURL(blob)

      try {
        const anchor = document.createElement("a")

        anchor.href = url
        anchor.download = "shared-document.bin"
        anchor.rel = "noreferrer"

        document.body.appendChild(anchor)

        try {
          anchor.click()
        } finally {
          anchor.remove()
        }
      } finally {
        window.setTimeout(
          () => URL.revokeObjectURL(url),
          30000,
        )
      }
    } catch {
      if (!controller.signal.aborted) {
        setError(
          "Download unavailable. Check your access permissions.",
        )
      }
    } finally {
      if (active.current === controller) {
        active.current = null
        setBusy(false)
      }
    }
  }

  return (
    <div>
      <button
        type="button"
        className="lv-secondary"
        disabled={busy}
        onClick={() => void download()}
      >
        {busy ? "Preparing download..." : "Download document"}
      </button>

      {error && <p role="alert">{error}</p>}
    </div>
  )
}
