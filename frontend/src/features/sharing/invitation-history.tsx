import { useEffect, useState } from "react"
import { useQuery } from "@tanstack/react-query"
import { explain } from "@/services/auth"
import { familyApi } from "./family-api"
import {
  Status,
  Pagination,
  formatDate,
} from "./common"

interface InvitationHistoryProps {
  groupId: string
  busy: boolean
  run: (
    action: () => Promise<unknown>,
    success: string,
  ) => Promise<void>
  onRevoke: () => void
}

export function InvitationHistory({
  groupId,
  busy,
  run,
  onRevoke,
}: InvitationHistoryProps) {
  const [offset, setOffset] = useState(0)

  const [now, setNow] = useState(() => Date.now())

  useEffect(() => {
    const timer = window.setInterval(() => {
      setNow(Date.now())
    }, 1000)

    return () => window.clearInterval(timer)
  }, [])

  const limit = 20

  const invitations = useQuery({
    queryKey: [
      "private",
      "sharing",
      "invitations",
      groupId,
      offset,
    ],
    queryFn: () =>
      familyApi.invitations(
        groupId,
        offset,
        limit,
      ),
    retry: false,
  })

  return (
    <section className="lv-sharing-record">
      <h3>Invitation history</h3>

      {invitations.isPending && (
        <p role="status">Loading invitations...</p>
      )}

      {invitations.error && (
        <p role="alert">
          {explain(invitations.error)}
        </p>
      )}

      {invitations.isSuccess &&
        invitations.data.items.length === 0 && (
          <p>No invitations on this page.</p>
        )}

      {!invitations.error &&
        invitations.data?.items.map((item) => {
          const id = String(item.id ?? "")
          const status = String(
            item.status ?? "unknown",
          )

          const expires = String(
            item.expires_at ?? "",
          )

          const effectiveStatus =
            status === "pending" &&
            Date.parse(expires) <= now
              ? "expired"
              : status

          const pending =
            effectiveStatus === "pending" &&
            Date.parse(expires) > now

          if (!id) return null

          return (
            <article
              key={id}
              className="lv-sharing-record"
            >
              <h4>Family invitation</h4>

              <Status value={effectiveStatus} />

              <p>
                Recipient: {
                  String(
                    item.email ??
                    item.invitee_email ??
                    "Unavailable",
                  )
                }
              </p>

              <p>
                Created: {
                  formatDate(
                    String(item.created_at ?? ""),
                  )
                }
              </p>

              <p>
                Expires: {formatDate(expires)}
              </p>

              {pending && (
                <button
                  type="button"
                  className="lv-secondary"
                  disabled={busy}
                  onClick={() => {
                    if (!window.confirm(
                      "Revoke this invitation?",
                    )) return

                    void run(async () => {
                      await familyApi.revokeInvitation(
                        groupId,
                        id,
                      )
                      onRevoke()
                    }, "Invitation revoked.")
                  }}
                >
                  Revoke invitation
                </button>
              )}
            </article>
          )
        })}

      <Pagination
        offset={offset}
        limit={limit}
        count={
          invitations.data?.items.length ?? 0
        }
        disabled={
          busy || invitations.isFetching
        }
        onChange={setOffset}
      />
    </section>
  )
}
