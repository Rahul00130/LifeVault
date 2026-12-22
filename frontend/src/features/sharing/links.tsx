import { DocumentPicker } from "./document-picker"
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

import { useOutletContext } from "react-router"
import type { Account } from "@/services/auth"

export function SecureLinksPage() {
  const account = useOutletContext<Account>()
  const action = useSharingAction()

  const [documentId, setDocumentId] = useState("")
  const [versionId, setVersionId] = useState("")
  const [permission, setPermission] =
    useState<DocumentPermission>("view")

  const [expiry, setExpiry] = useState("24")
  const [password, setPassword] = useState("")
  const [maximum, setMaximum] = useState("")
  const [createdToken, setCreatedToken] = useState("")
  const [copyStatus, setCopyStatus] = useState("")
  const [offset, setOffset] = useState(0)

  const limit = 20

  const links = useQuery({
    queryKey: ["private", "sharing", "links", offset],
    queryFn: () => sharingApi.links(offset, limit),
    retry: false,
  })

  const shareUrl = createdToken
    ? `${window.location.origin}/share#${createdToken}`
    : ""

  async function copyLink() {
    try {
      await navigator.clipboard.writeText(shareUrl)
      setCopyStatus("Secure link copied.")
    } catch {
      setCopyStatus("Copy failed. Select the link manually.")
    }
  }

  return (
    <Workspace
      title="Secure Links"
      description="Create restricted links for sharing specific document versions."
    >
      <Feedback
        error={action.error}
        notice={action.notice}
      />

      <div className="lv-sharing-record">
        <h3>Local development mode</h3>

        <p>
          Public document delivery is currently restricted
          to the isolated testing environment.
        </p>

        <p>
          Links will not be externally accessible until
          deployment and security verification are complete.
        </p>
      </div>

      {!account.public_links_available && <p>New public links are disabled. You can still revoke existing links.</p>}
      {account.public_links_available && <form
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


          setCreatedToken("")
          setCopyStatus("")

          void action.run(async () => {
            const result = await sharingApi.createLink(
              documentId.trim(),
              {
                version_id: versionId.trim(),
                permission,
                expires_hours: Number(expiry),
                password: password || null,
                max_access_count: maximum
                  ? Number(maximum)
                  : null,
              },
            )

            setCreatedToken(result.token)
            setPassword("")
            setDocumentId("")
            setVersionId("")
          }, "Secure link created.")
        }}
      >
        <h2>Create secure link</h2>

        <DocumentPicker
            documentId={documentId}
            versionId={versionId}
            onDocumentChange={setDocumentId}
            onVersionChange={setVersionId}
            disabled={action.busy}
          />

        

        <label>
          Permission
          <select
            value={permission}
            onChange={(event) =>
              setPermission(
                event.target.value as DocumentPermission,
              )
            }
          >
            <option value="view">View only</option>
            <option value="download">
              View and download
            </option>
          </select>
        </label>

        <label>
          Expires after
          <select
            value={expiry}
            onChange={(event) =>
              setExpiry(event.target.value)
            }
          >
            <option value="1">1 hour</option>
            <option value="6">6 hours</option>
            <option value="24">24 hours</option>
            <option value="48">48 hours</option>
            <option value="168">7 days</option>
            <option value="720">30 days</option>
          </select>
        </label>

        <label>
          {account.link_password_required ? "Password protection (required)" : "Password protection (optional)"}
          <input
            type="password"
            required={account.link_password_required}
            autoComplete="new-password"
            minLength={12}
            maxLength={128}
            value={password}
            onChange={(event) =>
              setPassword(event.target.value)
            }
          />
        </label>

        <p>
          Passwords must contain at least 12 characters.
          Share the password separately from the link.
        </p>

        <label>
          Maximum successful access requests (optional)
          <input
            type="number"
            min={1}
            max={1000}
            step={1}
            placeholder="Unlimited until expiry"
            value={maximum}
            onChange={(event) =>
              setMaximum(event.target.value)
            }
          />
        </label>

        <button
          className="lv-primary"
          disabled={action.busy}
        >
          Generate secure link
        </button>
      </form>}

      {createdToken && (
        <div className="lv-sharing-record lv-sharing-form">
          <h2>Your secure link</h2>

          <p>
            This token is displayed only once.
            Anyone possessing the link may attempt access.
            Keep it private.
          </p>

          <input
            readOnly
            aria-label="Generated secure link"
            value={shareUrl}
          />

          <div className="lv-sharing-actions">
            <button
              className="lv-primary"
              onClick={() => void copyLink()}
            >
              Copy link
            </button>

            <button
              className="lv-secondary"
              onClick={() => {
                setCreatedToken("")
                setCopyStatus("")
              }}
            >
              Hide link
            </button>
          </div>

          {copyStatus && (
            <p role="status">{copyStatus}</p>
          )}
        </div>
      )}

      <h2>Manage secure links</h2>

      {links.isPending && <p>Loading secure links...</p>}

      {links.error && (
        <p role="alert">{explain(links.error)}</p>
      )}

      {links.data?.items.length === 0 && (
        <p>No secure links have been created.</p>
      )}

      {links.data?.items.map((link) => (
        <article
          key={link.id}
          className="lv-sharing-record"
        >
          <h3>Secure document link</h3>

          <Status value={link.status} />

          <p>Document: {link.document_id}</p>
          <p>Version: {link.version_id ?? "Unavailable"}</p>
          <p>Permission: {link.permission}</p>

          <p>
            Password: {
              link.password_protected
                ? "Protected"
                : "Not protected"
            }
          </p>

          <p>
            Access requests: {link.access_count} / {
              link.max_access_count ?? "Unlimited"
            }
          </p>

          <p>Created: {formatDate(link.created_at)}</p>
          <p>Expires: {formatDate(link.expires_at)}</p>

          <p>
            Last accessed: {
              formatDate(link.last_access_at)
            }
          </p>

          {link.status !== "revoked" && (
            <button
              className="lv-secondary"
              disabled={action.busy}
              onClick={() => {
                if (!window.confirm(
                  "Permanently revoke this secure link?",
                )) return

                setCreatedToken("")
                setCopyStatus("")

                void action.run(
                  () => sharingApi.revokeLink(
                    link.document_id,
                    link.id,
                  ),
                  "Secure link revoked.",
                )
              }}
            >
              Revoke link
            </button>
          )}
        </article>
      ))}

      <Pagination
        offset={offset}
        limit={limit}
        count={links.data?.items.length ?? 0}
        disabled={links.isFetching || action.busy}
        onChange={setOffset}
      />
    </Workspace>
  )
}
