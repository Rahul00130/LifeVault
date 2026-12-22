import { DocumentPicker } from "./document-picker"
import { RecipientPicker } from "./recipient-picker"
import { useEffect, useState } from "react"
import { useQuery } from "@tanstack/react-query"
import { explain } from "@/services/auth"
import { emergencyApi } from "./emergency-api"
import { SecurePreview } from "./preview"
import { SecureDownload } from "./download"
import {
  Workspace,
  Feedback,
  Status,
  Pagination,
  formatDate,
  useSharingAction,
} from "./common"
import type {
  DocumentPermission,
  EmergencyGrant,
  EmergencyRequest,
} from "./types"

type Tab =
  | "outgoing"
  | "incoming"
  | "received"
  | "submitted"

function accessPath(
  request: EmergencyRequest,
  grant: EmergencyGrant,
  action: "preview" | "download",
) {
  return [
    "/api/v1/sharing/emergency/requests",
    encodeURIComponent(request.id),
    "documents",
    encodeURIComponent(grant.document_id),
    "versions",
    encodeURIComponent(grant.version_id ?? ""),
    action,
  ].join("/")
}

export function EmergencyAccessPage() {
  const action = useSharingAction()

  const [tab, setTab] = useState<Tab>("outgoing")
  const [offset, setOffset] = useState(0)
  const [documentId, setDocumentId] = useState("")
  const [versionId, setVersionId] = useState("")
  const [granteeId, setGranteeId] = useState("")
  const [permission, setPermission] =
    useState<DocumentPermission>("view")

  const [wait, setWait] = useState("86400")
  const [expiry, setExpiry] = useState("720")
  const [selected, setSelected] = useState("")
  const [page, setPage] = useState(1)

  const [now, setNow] = useState(() => Date.now())

  useEffect(() => {
    const timer = window.setInterval(() => {
      setNow(Date.now())
    }, 1000)

    return () => window.clearInterval(timer)
  }, [])

  const [accessGrantId, setAccessGrantId] = useState("")
  const [accessDocumentId, setAccessDocumentId] = useState("")
  const [accessVersionId, setAccessVersionId] = useState("")

  const limit = 20

  const grantTab =
    tab === "outgoing" || tab === "incoming"

  const grants = useQuery({
    queryKey: [
      "private", "sharing", "emergency", "grants",
      tab, offset,
    ],
    queryFn: () => emergencyApi.grants(
      tab === "incoming" ? "incoming" : "outgoing",
      offset,
      limit,
    ),
    enabled: grantTab,
    retry: false,
    refetchInterval: 15000,
  })

  const requests = useQuery({
    queryKey: [
      "private", "sharing", "emergency", "requests",
      tab, offset,
    ],
    queryFn: () => emergencyApi.requests(
      tab === "submitted" ? "submitted" : "received",
      offset,
      limit,
    ),
    enabled: !grantTab,
    retry: false,
    refetchInterval: 15000,
  })

  const incoming = useQuery({
    queryKey: [
      "private", "sharing", "emergency",
      "access-grants",
    ],
    queryFn: () =>
      emergencyApi.grants("incoming", 0, 100),
    enabled: tab === "submitted",
    retry: false,
    refetchInterval: 15000,
  })

  const tabs: { id: Tab; label: string }[] = [
    { id: "outgoing", label: "Trusted people" },
    { id: "incoming", label: "Available access" },
    { id: "received", label: "Received requests" },
    { id: "submitted", label: "My requests" },
  ]

  return (
    <Workspace
      title="Emergency Access"
      description="Authorize trusted people while keeping document access under your control."
    >
      <Feedback
        error={action.error}
        notice={action.notice}
      />

      <div className="lv-sharing-record">
        <h2>How emergency access works</h2>
        <p>1. Authorize a trusted account.</p>
        <p>2. The trusted person requests access.</p>
        <p>3. The required waiting period completes.</p>
        <p>4. The document owner approves the request.</p>
        <p>
          Access is never automatically approved.
          Authorization applies to one document version.
        </p>
      </div>

      <div className="lv-sharing-actions">
        {tabs.map((item) => (
          <button
            key={item.id}
            className={
              tab === item.id
                ? "lv-primary"
                : "lv-secondary"
            }
            aria-pressed={tab === item.id}
            disabled={action.busy}
            onClick={() => {
              setTab(item.id)
              setOffset(0)
              setSelected("")
              setPage(1)
              setAccessGrantId("")
              setAccessDocumentId("")
              setAccessVersionId("")
            }}
          >
            {item.label}
          </button>
        ))}
      </div>

      {tab === "outgoing" && (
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


            if (action.busy || !granteeId.trim()) {
              window.alert("Please select a recipient.")
              return
            }

            void action.run(async () => {
              await emergencyApi.createGrant(
                documentId.trim(),
                {
                  grantee_id: granteeId.trim(),
                  version_id: versionId.trim(),
                  permission,
                  wait_seconds: Number(wait),
                  expires_hours: Number(expiry),
                },
              )

              setDocumentId("")
              setVersionId("")
              setGranteeId("")
            }, "Emergency authorization created.")
          }}
        >
          <h2>Authorize a trusted person</h2>

          <DocumentPicker
            documentId={documentId}
            versionId={versionId}
            onDocumentChange={setDocumentId}
            onVersionChange={setVersionId}
            disabled={action.busy}
          />

          

          <RecipientPicker
            value={granteeId}
            onChange={setGranteeId}
            disabled={action.busy}
            label="Trusted person"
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
            Mandatory waiting period
            <select
              value={wait}
              onChange={(event) =>
                setWait(event.target.value)
              }
            >
              <option value="3600">1 hour</option>
              <option value="21600">6 hours</option>
              <option value="86400">24 hours</option>
              <option value="259200">3 days</option>
              <option value="604800">7 days</option>
            </select>
          </label>

          <label>
            Authorization validity in hours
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

          {Number(expiry) * 3600 <= Number(wait) && (
            <p role="alert">
              Validity must exceed the waiting period.
            </p>
          )}

          <button
            className="lv-primary"
            disabled={
              action.busy ||
              Number(expiry) * 3600 <= Number(wait)
            }
          >
            Authorize emergency access
          </button>
        </form>
      )}

      {grantTab && (
        <>
          <h2>
            {tab === "outgoing"
              ? "Emergency authorizations"
              : "Available emergency access"}
          </h2>

          {grants.isPending && <p>Loading...</p>}

          {grants.error && (
            <p role="alert">{explain(grants.error)}</p>
          )}

          {grants.data?.items.length === 0 && (
            <p>No emergency authorizations found.</p>
          )}

          {!grants.error && grants.data?.items.map((grant) => (
            <article
              key={grant.id}
              className="lv-sharing-record"
            >
              <h3>Emergency authorization</h3>

              <Status value={grant.status} />

              <p>Grant ID: {grant.id}</p>
              <p>Document: {grant.document_id}</p>
              <p>Version: {grant.version_id ?? "Unavailable"}</p>
              <p>Owner: {grant.owner_id}</p>
              <p>Trusted account: {grant.grantee_id}</p>
              <p>Permission: {grant.permission}</p>
              <p>Waiting period: {grant.wait_seconds / 3600} hours</p>
              <p>Expires: {formatDate(grant.expires_at)}</p>

              {grant.status === "active" && (
                <div className="lv-sharing-actions">
                  {tab === "outgoing" ? (
                    <button
                      className="lv-secondary"
                      disabled={action.busy}
                      onClick={() => {
                        if (!window.confirm(
                          "Revoke authorization and associated access requests?",
                        )) return

                        void action.run(
                          () => emergencyApi.revokeGrant(
                            grant.document_id,
                            grant.id,
                          ),
                          "Emergency authorization revoked.",
                        )
                      }}
                    >
                      Revoke authorization
                    </button>
                  ) : (
                    <button
                      className="lv-primary"
                      disabled={action.busy}
                      onClick={() => {
                        if (!window.confirm(
                          "Submit an emergency access request?",
                        )) return

                        void action.run(
                          () => emergencyApi.requestAccess(
                            grant.id,
                          ),
                          "Emergency access requested.",
                        )
                      }}
                    >
                      Request access
                    </button>
                  )}
                </div>
              )}
            </article>
          ))}
        </>
      )}

      {!grantTab && (
        <>
          <h2>
            {tab === "received"
              ? "Received access requests"
              : "Submitted access requests"}
          </h2>

          {requests.isPending && <p>Loading requests...</p>}

          {requests.error && (
            <p role="alert">{explain(requests.error)}</p>
          )}

          {requests.data?.items.length === 0 && (
            <p>No emergency access requests found.</p>
          )}

          {!requests.error && requests.data?.items.map((request) => {
            const grant = incoming.data?.items.find(
              (item) => item.id === request.grant_id,
            )

            const accessible =
              !incoming.error &&
              request.status === "approved" &&
              new Date(request.expires_at).getTime() > now &&
              grant?.status === "active" &&
              Boolean(grant.version_id) &&
              (
                !grant.expires_at ||
                new Date(grant.expires_at).getTime() > now
              )


            return (
              <article
                key={request.id}
                className="lv-sharing-record"
              >
                <h3>Emergency access request</h3>

                <Status value={request.status} />

                <p>Request ID: {request.id}</p>
                <p>Grant ID: {request.grant_id}</p>
                <p>Requester: {request.requester_id}</p>
                <p>Requested: {formatDate(request.created_at)}</p>
                <p>Eligible after: {formatDate(request.eligible_at)}</p>
                <p>Expires: {formatDate(request.expires_at)}</p>
                <p>Reviewed: {formatDate(request.reviewed_at)}</p>

                <div className="lv-sharing-actions">
                  {tab === "received" &&
                    request.status === "pending" && (
                      <>
                        <button
                          className="lv-primary"
                          disabled={action.busy}
                          onClick={() => {
                            if (
                              Date.now() <
                              new Date(request.eligible_at).getTime()
                            ) {
                              window.alert(
                                "The waiting period has not completed.",
                              )
                              return
                            }

                            if (!window.confirm(
                              "Approve this emergency access request?",
                            )) return

                            void action.run(
                              () => emergencyApi.review(
                                request.id, "approve",
                              ),
                              "Emergency request approved.",
                            )
                          }}
                        >
                          Approve
                        </button>

                        <button
                          className="lv-secondary"
                          disabled={action.busy}
                          onClick={() => {
                            if (!window.confirm(
                              "Deny this emergency access request?",
                            )) return

                            void action.run(
                              () => emergencyApi.review(
                                request.id, "deny",
                              ),
                              "Emergency request denied.",
                            )
                          }}
                        >
                          Deny
                        </button>
                      </>
                    )}

                  {(request.status === "pending" ||
                    request.status === "approved") && (
                    <button
                      className="lv-secondary"
                      disabled={action.busy}
                      onClick={() => {
                        if (!window.confirm(
                          "Revoke this emergency access request?",
                        )) return

                        setSelected("")

                        void action.run(
                          () => emergencyApi.revokeRequest(
                            request.id,
                          ),
                          "Emergency request revoked.",
                        )
                      }}
                    >
                      Revoke request
                    </button>
                  )}

                  {tab === "submitted" &&
                    accessible && grant && grant.version_id && (
                      <button
                        className="lv-primary"
                        onClick={() => {
                          setSelected(
                            selected === request.id
                              ? ""
                              : request.id,
                          )
                          setPage(1)
                        }}
                      >
                        {selected === request.id
                          ? "Close preview"
                          : "Secure preview"}
                      </button>
                    )}
                </div>

                {tab === "submitted" &&
                  accessible && grant && grant.version_id &&
                  selected === request.id && (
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
                        path={accessPath(
                          request, grant, "preview",
                        )}
                        page={page}
                      />

                      {grant.permission === "download" && (
                        <SecureDownload path={accessPath(
                            request, grant, "download",
                          )} />
                      )}
                    </>
                  )}

                {tab === "submitted" &&
                  request.status === "approved" &&
                  !grant && (
                    <p>
                      Authorization details are unavailable.
                      Refresh the authorization list below.
                    </p>
                  )}
              </article>
            )
          })}

          {tab === "submitted" && (
            <form
              className="lv-sharing-record lv-sharing-form"
              onSubmit={(event) => {
                event.preventDefault()
                void incoming.refetch()
              }}
            >
              <h3>Authorization lookup</h3>

              <label>
                Grant ID
                <input
                  value={accessGrantId}
                  readOnly
                  placeholder="Select an authorization"
                />
              </label>

              <label>
                Document ID
                <input value={accessDocumentId} readOnly />
              </label>

              <label>
                Version ID
                <input value={accessVersionId} readOnly />
              </label>

              <select
                aria-label="Select authorization"
                value={accessGrantId}
                onChange={(event) => {
                  const grant = incoming.data?.items.find(
                    (item) => item.id === event.target.value,
                  )

                  setAccessGrantId(grant?.id ?? "")
                  setAccessDocumentId(grant?.document_id ?? "")
                  setAccessVersionId(grant?.version_id ?? "")
                }}
              >
                <option value="">Select authorization</option>
                {incoming.data?.items.map((grant) => (
                  <option key={grant.id} value={grant.id}>
                    {grant.document_id}
                  </option>
                ))}
              </select>

              <button
                className="lv-secondary"
                disabled={incoming.isFetching}
              >
                Refresh authorizations
              </button>
            </form>
          )}
        </>
      )}

      <Pagination
        offset={offset}
        limit={limit}
        count={
          grantTab
            ? grants.data?.items.length ?? 0
            : requests.data?.items.length ?? 0
        }
        disabled={
          action.busy ||
          (grantTab ? grants.isFetching : requests.isFetching)
        }
        onChange={(value) => {
          setSelected("")
          setOffset(value)
        }}
      />
    </Workspace>
  )
}
