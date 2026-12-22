import { InvitationHistory } from "./invitation-history"
import { useState } from "react"
import { useQuery, useQueryClient } from "@tanstack/react-query"
import { Link } from "react-router"
import { explain } from "@/services/auth"
import { familyApi } from "./family-api"
import type { FamilyGroup } from "./types"

import "./sharing.css"

export function FamilyPage() {
  const cache = useQueryClient()

  const [name, setName] = useState("")
  const [token, setToken] = useState("")
  const [selected, setSelected] = useState("")
  const [rename, setRename] = useState("")
  const [email, setEmail] = useState("")
  const [inviteToken, setInviteToken] = useState("")
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")
  const [notice, setNotice] = useState("")

  const groups = useQuery({
    queryKey: ["private", "sharing", "groups"],
    queryFn: () => familyApi.groups(),
    retry: false,
  })

  const active = groups.data?.items.find(
    (group) => group.id === selected,
  )

  const members = useQuery({
    queryKey: ["private", "sharing", "members", selected],
    queryFn: () => familyApi.members(selected),
    enabled: Boolean(active),
    retry: false,
  })

  async function run(action: () => Promise<unknown>, success: string) {
    if (busy) return

    setBusy(true)
    setError("")
    setNotice("")

    try {
      await action()

      await cache.invalidateQueries({
        queryKey: ["private", "sharing"],
      })

      setNotice(success)
    } catch (failure) {
      setError(explain(failure))
    } finally {
      setBusy(false)
    }
  }

  function choose(group: FamilyGroup) {
    setSelected(group.id)
    setRename(group.name)
    setInviteToken("")
    setEmail("")
    setError("")
    setNotice("")
  }

  return (
    <section className="lv-sharing">
      <Link to="/app/sharing">Back to Family &amp; Sharing</Link>

      <header className="lv-sharing-hero">
        <h1>Family Vault</h1>
        <p>Manage your family workspace and membership.</p>
      </header>

      {error && <p role="alert">{error}</p>}
      {notice && <p role="status">{notice}</p>}

      <div className="lv-sharing-grid">
        <form
          className="lv-sharing-record lv-sharing-form"
          onSubmit={(event) => {
            event.preventDefault()

            void run(async () => {
              await familyApi.create(name.trim())
              setName("")
            }, "Family group created.")
          }}
        >
          <h2>Create family</h2>

          <label>
            Family name
            <input
              required
              maxLength={100}
              value={name}
              onChange={(event) => setName(event.target.value)}
            />
          </label>

          <button
            className="lv-primary"
            disabled={busy || !name.trim()}
          >
            Create family
          </button>
        </form>

        <form
          className="lv-sharing-record lv-sharing-form"
          onSubmit={(event) => {
            event.preventDefault()

            void run(async () => {
              await familyApi.accept(token.trim())
              setToken("")
            }, "Family invitation accepted.")
          }}
        >
          <h2>Join a family</h2>

          <label>
            Invitation token
            <input
              type="password"
              autoComplete="off"
              required
              minLength={43}
              maxLength={43}
              value={token}
              onChange={(event) => setToken(event.target.value)}
            />
          </label>

          <button
            className="lv-primary"
            disabled={busy || token.trim().length !== 43}
          >
            Accept invitation
          </button>
        </form>
      </div>

      <h2>Your families</h2>

      {groups.isPending && <p role="status">Loading families...</p>}

      {groups.error && (
        <div role="alert">
          <p>{explain(groups.error)}</p>
          <button
            className="lv-secondary"
            onClick={() => void groups.refetch()}
          >
            Retry
          </button>
        </div>
      )}

      {groups.data?.items.length === 0 && (
        <p>No family groups yet. Create or join a family.</p>
      )}

      <div className="lv-sharing-grid">
        {groups.data?.items.map((group) => (
          <article className="lv-sharing-record" key={group.id}>
            <h3>{group.name}</h3>

            <span className="lv-sharing-status">{group.role}</span>

            <button
              className="lv-secondary"
              disabled={busy}
              onClick={() => choose(group)}
            >
              Manage family
            </button>
          </article>
        ))}
      </div>

      {active && (
        <div className="lv-sharing-record">
          <h2>{active.name}</h2>
          <p>Your role: {active.role}</p>

          {active.role === "owner" && (
            <form
              className="lv-sharing-form"
              onSubmit={(event) => {
                event.preventDefault()

                void run(
                  () => familyApi.rename(active.id, rename.trim()),
                  "Family name updated.",
                )
              }}
            >
              <label>
                Rename family
                <input
                  required
                  maxLength={100}
                  value={rename}
                  onChange={(event) => setRename(event.target.value)}
                />
              </label>

              <button
                className="lv-secondary"
                disabled={busy || !rename.trim()}
              >
                Save name
              </button>
            </form>
          )}

          {active.role !== "member" && (
            <form
              className="lv-sharing-form"
              onSubmit={(event) => {
                event.preventDefault()

                setInviteToken("")

                void run(async () => {
                  const result = await familyApi.invite(
                    active.id,
                    email.trim(),
                    48,
                  )

                  if (typeof result.token === "string") {
                    setInviteToken(result.token)
                  }

                  setEmail("")
                }, "Invitation created.")
              }}
            >
              <label>
                Invite by email
                <input
                  type="email"
                  required
                  maxLength={254}
                  value={email}
                  onChange={(event) => setEmail(event.target.value)}
                />
              </label>

              <button
                className="lv-primary"
                disabled={busy || !email.trim()}
              >
                Create invitation
              </button>
            </form>
          )}

          {inviteToken && (
            <div className="lv-sharing-record">
              <p>
                Share this invitation privately with the intended
                recipient. It expires after 48 hours.
              </p>

              <input
                aria-label="Invitation token"
                readOnly
                value={inviteToken}
              />

              <button
                className="lv-secondary"
                onClick={() => setInviteToken("")}
              >
                Hide invitation
              </button>
            </div>
          )}

          {active.role !== "member" &&
            !active.archived_at && (
              <InvitationHistory
                key={active.id}
                groupId={active.id}
                busy={busy}
                run={run}
                onRevoke={() => setInviteToken("")}
              />
            )}

          <h3>Family members</h3>

          {members.isPending && <p>Loading members...</p>}
          {members.error && <p role="alert">{explain(members.error)}</p>}

          {members.data?.items.map((member) => (
            <div className="lv-sharing-record" key={member.id}>
              <strong>
                {member.is_current_user ? "You" : member.user_id}
              </strong>

              <span className="lv-sharing-status">{member.role}</span>

              {active.role === "owner" &&
                member.role !== "owner" &&
                !member.is_current_user && (
                  <div className="lv-sharing-actions">
                    <button
                      className="lv-secondary"
                      disabled={busy}
                      onClick={() =>
                        void run(
                          () =>
                            familyApi.changeRole(
                              active.id,
                              member.id,
                              member.role === "manager"
                                ? "member"
                                : "manager",
                            ),
                          "Member role updated.",
                        )
                      }
                    >
                      {member.role === "manager"
                        ? "Make member"
                        : "Make manager"}
                    </button>

                    <button
                      className="lv-secondary"
                      disabled={busy}
                      onClick={() => {
                        if (!window.confirm("Remove this member?")) return

                        void run(
                          () => familyApi.removeMember(active.id, member.id),
                          "Member removed.",
                        )
                      }}
                    >
                      Remove
                    </button>
                  </div>
                )}
            </div>
          ))}

          <div className="lv-sharing-actions">
            {active.role === "owner" ? (
              <button
                className="lv-secondary"
                disabled={busy}
                onClick={() => {
                  if (!window.confirm("Archive this family group?")) return

                  void run(async () => {
                    await familyApi.archive(active.id)
                    setSelected("")
                    setInviteToken("")
                  }, "Family archived.")
                }}
              >
                Archive family
              </button>
            ) : (
              <button
                className="lv-secondary"
                disabled={busy}
                onClick={() => {
                  if (!window.confirm("Leave this family?")) return

                  void run(async () => {
                    await familyApi.leave(active.id)
                    setSelected("")
                    setInviteToken("")
                  }, "You left the family.")
                }}
              >
                Leave family
              </button>
            )}
          </div>
        </div>
      )}
    </section>
  )
}
