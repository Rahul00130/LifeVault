import { useEffect, useState } from "react"
import { readBinary } from "@/services/auth"

interface PreviewProps {
  path: string
  page?: number
}

export function SecurePreview({
  path,
  page = 1,
}: PreviewProps) {
  const [result, setResult] = useState<{
    key: string
    source?: string
    error?: string
  } | null>(null)

  const key = `${path}:${page}`

  useEffect(() => {
    const controller = new AbortController()
    let objectUrl: string | undefined

    async function load() {
      try {
        const url = new URL(
          path,
          window.location.origin,
        )

        if (
          url.origin !== window.location.origin ||
          !url.pathname.startsWith("/api/v1/sharing/") ||
          !url.pathname.endsWith("/preview")
        ) {
          throw new Error("Invalid preview address.")
        }

        url.searchParams.set("page", String(page))

        const response = await readBinary(
          url.toString(),
          controller.signal,
        )

        if (!response.ok) {
          throw new Error(
            "Preview unavailable or access has expired.",
          )
        }

        const mime = response.headers
          .get("content-type")
          ?.split(";")[0]
          ?.trim()

        if (mime !== "image/png") {
          throw new Error("Unsupported preview response.")
        }

        const blob = await response.blob()

        if (controller.signal.aborted) return

        objectUrl = URL.createObjectURL(blob)

        setResult({
          key,
          source: objectUrl,
        })
      } catch {
        if (!controller.signal.aborted) {
          setResult({
            key,
            error: "Secure preview could not be loaded.",
          })
        }
      }
    }

    void load()

    return () => {
      controller.abort()

      if (objectUrl) {
        URL.revokeObjectURL(objectUrl)
      }
    }
  }, [path, page, key])

  const current = result?.key === key ? result : null

  return (
    <div className="lv-sharing-preview">
      {!current && (
        <p role="status">Loading secure preview...</p>
      )}

      {current?.error && (
        <p role="alert">{current.error}</p>
      )}

      {current?.source && (
        <>
          <img
            src={current.source}
            alt={`Shared document preview, page ${page}`}
            draggable={false}
          />

          <p>
            Access is restricted to the shared document
            version.
          </p>
        </>
      )}
    </div>
  )
}
