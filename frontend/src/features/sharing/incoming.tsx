import { useEffect, useState } from "react"
import { useQuery } from "@tanstack/react-query"
import { explain } from "@/services/auth"
import { sharingApi } from "./document-api"
import { SecurePreview } from "./preview"
import { SecureDownload } from "./download"
import {
  Workspace,
  Status,
  Pagination,
  formatDate,
} from "./common"
import type { DocumentGrant } from "./types"

function accessPath(
  grant: DocumentGrant,
  action: "preview" | "download",
) {
  if (!grant.version_id) {
    throw new Error("Document version unavailable.")
  }

  return [
    "/api/v1/sharing/grants",
    encodeURIComponent(grant.id),
    "documents",
    encodeURIComponent(grant.document_id),
    "versions",
    encodeURIComponent(grant.version_id),
    action,
  ].join("/")
}

export function IncomingSharingPage() {
  const [offset, setOffset] = useState(0)
  const [selected, setSelected] = useState("")
  const [page, setPage] = useState(1)
  const [now, setNow] = useState(() => Date.now())

  useEffect(() => {
    const timer = window.setInterval(() => {
      setNow(Date.now())
    }, 1000)

    return () => window.clearInterval(timer)
  }, [])

  const limit = 20

  const grants = useQuery({
    queryKey: ["private", "sharing", "incoming", offset],
    queryFn: () => sharingApi.incoming(offset, limit),
    retry: false,
    refetchOnWindowFocus: true,
    refetchInterval: 15000,
  })

  return (
    <Workspace
      title="Shared with Me"
      description="Securely access document versions shared with your account."
    >
      <div className="lv-sharing-record">
        <h2>Received documents</h2>

        <p>
          Access depends on the permissions granted
          by each document owner.
        </p>

        <button
          className="lv-secondary"
          disabled={grants.isFetching}
          onClick={() => {
            setSelected("")
            void grants.refetch()
          }}
        >
          Refresh documents
        </button>
      </div>

      {grants.isPending && (
        <p role="status">Loading shared documents...</p>
      )}

      {grants.error && (
        <p role="alert">{explain(grants.error)}</p>
      )}

      {grants.data?.items.length === 0 && (
        <div className="lv-sharing-record">
          <h3>No shared documents</h3>
          <p>
            Documents shared with your account will
            appear here.
          </p>
        </div>
      )}

      {!grants.error && grants.data?.items.map((grant) => {
        const accessible =
          grant.status === "active" &&
          Boolean(grant.version_id) &&
          (
            !grant.expires_at ||
            new Date(grant.expires_at).getTime() > now
          )

        return (
          <article
            key={grant.id}
            className="lv-sharing-record"
          >
            <h3>Shared document</h3>

            <Status value={grant.status} />

            <p>Document: {grant.document_id}</p>
            <p>Owner: {grant.owner_id}</p>

            <p>
              Permission: {
                grant.permission === "download"
                  ? "View and download"
                  : "View only"
              }
            </p>

            <p>
              Shared version: {
                grant.version_id ?? "Unavailable"
              }
            </p>

            <p>
              Shared on: {formatDate(grant.created_at)}
            </p>

            <p>
              Expires: {formatDate(grant.expires_at)}
            </p>

            {accessible && (
              <div className="lv-sharing-actions">
                <button
                  className="lv-primary"
                  onClick={() => {
                    setSelected(
                      selected === grant.id ? "" : grant.id,
                    )
                    setPage(1)
                  }}
                >
                  {selected === grant.id
                    ? "Close preview"
                    : "Secure preview"}
                </button>

                {grant.permission === "download" && (
                  <SecureDownload path={accessPath(grant, "download")} />
                )}
              </div>
            )}

            {accessible && selected === grant.id && (
              <>
                <div className="lv-sharing-actions">
                  <button
                    className="lv-secondary"
                    disabled={page <= 1}
                    onClick={() =>
                      setPage((value) => value - 1)
                    }
                  >
                    Previous page
                  </button>

                  <span>Page {page}</span>

                  <button
                    className="lv-secondary"
                    disabled={page >= 12}
                    onClick={() =>
                      setPage((value) => value + 1)
                    }
                  >
                    Next page
                  </button>
                </div>

                <SecurePreview
                  path={accessPath(grant, "preview")}
                  page={page}
                />
              </>
            )}
          </article>
        )
      })}

      <Pagination
        offset={offset}
        limit={limit}
        count={grants.data?.items.length ?? 0}
        disabled={grants.isFetching}
        onChange={(value) => {
          setSelected("")
          setOffset(value)
        }}
      />
    </Workspace>
  )
}
