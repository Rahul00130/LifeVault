import { DocumentPicker } from "./document-picker"
import { RecipientPicker } from "./recipient-picker"
import { useState } from "react"
import { useQuery } from "@tanstack/react-query"
import { explain } from "@/services/auth"
import { sharingApi } from "./document-api"
import {
  Workspace,
  Feedback,
  Status,
  Pagination,
  formatDate,
  useSharingAction,
} from "./common"
import type { DocumentPermission } from "./types"

export function OutgoingSharingPage() {
  const action = useSharingAction()

  const [documentId, setDocumentId] = useState("")
  const [recipientId, setRecipientId] = useState("")
  const [versionId, setVersionId] = useState("")
  const [permission, setPermission] =
    useState<DocumentPermission>("view")
  const [expiry, setExpiry] = useState("168")
  const [offset, setOffset] = useState(0)

  const limit = 20

  const grants = useQuery({
    queryKey: ["private", "sharing", "outgoing", offset],
    queryFn: () => sharingApi.outgoing(offset, limit),
    retry: false,
  })

  return (
    <Workspace
      title="Manage Sharing"
      description="Control who can access specific versions of your private documents."
    >
      <Feedback
        error={action.error}
        notice={action.notice}
      />

      <form
        className="lv-sharing-record lv-sharing-form"
        onSubmit={(event) => {
          event.preventDefault()

          if (
            action.busy ||
            !documentId.trim() ||
            !versionId.trim()
          ) {
            window.alert(
              "Select a document and its specific version.",
            )
            return
          }


          if (action.busy || !recipientId.trim()) {
            window.alert("Please select a recipient.")
            return
          }

          void action.run(async () => {
            await sharingApi.grant(
              documentId.trim(),
              {
                recipient_id: recipientId.trim(),
                version_id: versionId.trim(),
                permission,
                expires_hours: Number(expiry),
              },
            )

            setDocumentId("")
            setRecipientId("")
            setVersionId("")
          }, "Document access granted.")
        }}
      >
        <h2>Share a document</h2>

        <DocumentPicker
            documentId={documentId}
            versionId={versionId}
            onDocumentChange={setDocumentId}
            onVersionChange={setVersionId}
            disabled={action.busy}
          />

        <RecipientPicker
            value={recipientId}
            onChange={setRecipientId}
            disabled={action.busy}
            label="Recipient"
          />

        

        

        <label>
          Access permission
          <select
            value={permission}
            onChange={(event) =>
              setPermission(
                event.target.value as DocumentPermission,
              )
            }
          >
            <option value="view">View only</option>
            <option value="download">View and download</option>
          </select>
        </label>

        <label>
          Access validity in hours
          <input
            type="number"
            min={1}
            max={8760}
            step={1}
            required
            value={expiry}
            onChange={(event) =>
              setExpiry(event.target.value)
            }
          />
        </label>

        <button
          className="lv-primary"
          disabled={action.busy}
        >
          Grant access
        </button>
      </form>

      <h2>Outgoing document access</h2>

      {grants.isPending && <p>Loading shared documents...</p>}

      {grants.error && (
        <p role="alert">{explain(grants.error)}</p>
      )}

      {grants.data?.items.length === 0 && (
        <p>You have not shared any documents.</p>
      )}

      <div className="lv-sharing-list">
        {grants.data?.items.map((grant) => (
          <article
            className="lv-sharing-record"
            key={grant.id}
          >
            <h3>Shared document</h3>

            <Status value={grant.status} />

            <p>Document: {grant.document_id}</p>
            <p>Recipient: {grant.recipient_id}</p>
            <p>Permission: {grant.permission}</p>
            <p>Version: {grant.version_id ?? "Unavailable"}</p>
            <p>Created: {formatDate(grant.created_at)}</p>
            <p>Expires: {formatDate(grant.expires_at)}</p>

            {grant.status === "active" && (
              <button
                className="lv-secondary"
                disabled={action.busy}
                onClick={() => {
                  if (!window.confirm(
                    "Revoke access to this document?",
                  )) return

                  void action.run(
                    () => sharingApi.revoke(
                      grant.document_id,
                      grant.id,
                    ),
                    "Document access revoked.",
                  )
                }}
              >
                Revoke access
              </button>
            )}
          </article>
        ))}
      </div>

      <Pagination
        offset={offset}
        limit={limit}
        count={grants.data?.items.length ?? 0}
        disabled={grants.isFetching || action.busy}
        onChange={setOffset}
      />
    </Workspace>
  )
}
