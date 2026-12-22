import { useRef, useState } from "react"
import { Navigate, useOutletContext } from "react-router"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import {
  Activity,
  Database,
  HardDrive,
  RefreshCw,
  ShieldCheck,
  Users,
} from "lucide-react"
import { AuthError, type Account } from "@/services/auth"
import {
  getOverview,
  identifier,
  updateStatus,
  type AccountRow,
} from "./client"
import "./style.css"

function date(value: string) {
  return new Date(value).toLocaleString()
}

function Rows({ items }: { items: Record<string, string | number | boolean> }) {
  return Object.keys(items).length ? (
    <dl>
      {Object.entries(items).map(([name, value]) => (
        <div key={name}>
          <dt>{name.replaceAll("_", " ")}</dt>
          <dd>{typeof value === "boolean" ? (value ? "On" : "Off") : value}</dd>
        </div>
      ))}
    </dl>
  ) : (
    <p>No records yet.</p>
  )
}

export function AdminPage() {
  const account = useOutletContext<Account>()
  return account.roles.includes("administrator") ? (
    <Operations key={account.id} actor={account.id} />
  ) : (
    <Navigate replace to="/app" />
  )
}

function Operations({ actor }: { actor: string }) {
  const [offset, setOffset] = useState(0)
  const [input, setInput] = useState("")
  const [target, setTarget] = useState("")
  const [selected, setSelected] = useState<AccountRow>()
  const dialog = useRef<HTMLDialogElement>(null)
  const cache = useQueryClient()
  const query = useQuery({
    queryKey: ["private", "operations", actor, offset, target],
    queryFn: ({ signal }) => getOverview(offset, target, signal),
    retry: false,
    gcTime: 0,
    refetchInterval: 60_000,
  })
  const change = useMutation({
    mutationFn: updateStatus,
    onSuccess: async () => {
      dialog.current?.close()
      await cache.invalidateQueries({
        queryKey: ["private", "operations", actor],
      })
    },
  })
  const data = query.data
  if (query.isError)
    return (
      <section className="lv-panel lv-tile">
        <h1>Administration</h1>
        <p role="alert">
          {query.error instanceof AuthError && query.error.status === 403
            ? "An active administrator role and production two-factor authentication are required."
            : "Could not verify the current system status."}
        </p>
        <button onClick={() => void query.refetch()}>Retry</button>
      </section>
    )
  if (!data)
    return (
      <p role="status" className="lv-panel lv-tile">
        Checking system health…
      </p>
    )
  const invalid =
    Boolean(input.trim()) && !identifier.safeParse(input.trim()).success
  return (
    <section className="lv-ops">
      <header>
        <div>
          <p className="lv-kicker">Administration</p>
          <h1>System overview</h1>
          <small>
            Last checked {date(new Date(query.dataUpdatedAt).toISOString())}
          </small>
        </div>
        <button
          disabled={query.isFetching}
          onClick={() => void query.refetch()}
        >
          <RefreshCw size={16} /> Refresh
        </button>
      </header>
      {data.alerts.length > 0 && (
        <aside className="lv-panel" aria-label="Operational alerts">
          <h2>
            <Activity />
            Operational alerts
          </h2>
          {data.alerts.map((text) => (
            <p key={text}>{text}</p>
          ))}
        </aside>
      )}
      <div className="lv-ops-grid">
        <article className="lv-panel">
          <h2>
            <Users />
            Accounts
          </h2>
          <Rows items={data.totals} />
        </article>
        <article className="lv-panel">
          <h2>
            <Database />
            Service health
          </h2>
          <Rows items={data.services} />
        </article>
        <article className="lv-panel">
          <h2>
            <HardDrive />
            Encrypted storage
          </h2>
          <Rows
            items={{
              Versions: data.versions,
              "Ciphertext bytes": data.storage_bytes.toLocaleString(),
              "Last verified backup record": data.backup_verified_at
                ? date(data.backup_verified_at)
                : "Unavailable",
            }}
          />
        </article>
        <article className="lv-panel">
          <h2>
            <ShieldCheck />
            Configuration
          </h2>
          <Rows items={data.flags} />
        </article>
        <article className="lv-panel">
          <h2>Background jobs</h2>
          <Rows items={data.jobs} />
        </article>
        <article className="lv-panel">
          <h2>OCR jobs</h2>
          <Rows items={data.ocr} />
        </article>
      </div>
      <article className="lv-panel">
        <h2>Account management</h2>
        <form
          onSubmit={(e) => {
            e.preventDefault()
            if (!invalid) {
              setOffset(0)
              setTarget(input.trim())
            }
          }}
        >
          <input
            aria-label="Account ID"
            placeholder="Find by account ID"
            value={input}
            onChange={(e) => setInput(e.target.value)}
          />
          <button disabled={invalid}>Find account</button>
          <button
            type="button"
            onClick={() => {
              setInput("")
              setOffset(0)
              setTarget("")
            }}
          >
            Show all
          </button>
        </form>
        {invalid && <p>Enter a complete account UUID.</p>}
        {change.isSuccess && (
          <p role="status">Account updated. Previous sessions were revoked.</p>
        )}
        {!data.accounts.length && <p>No matching accounts.</p>}
        {data.accounts.map((row) => (
          <div className="lv-ops-row" key={row.id}>
            <div>
              <code>{row.id}</code>
              <br />
              <small>Joined {date(row.created_at)}</small>
            </div>
            <strong>{row.status}</strong>
            {row.manageable && row.id !== actor && (
              <button
                onClick={() => {
                  change.reset()
                  setSelected(row)
                  dialog.current?.showModal()
                }}
              >
                {row.status === "active" ? "Suspend" : "Restore"}
              </button>
            )}
          </div>
        ))}
        {(offset > 0 || data.more) && (
          <footer>
            <button disabled={!offset} onClick={() => setOffset(offset - 20)}>
              Previous
            </button>
            <button
              disabled={!data.more}
              onClick={() => setOffset(offset + 20)}
            >
              Next
            </button>
          </footer>
        )}
      </article>
      <div className="lv-ops-grid">
        {(["security", "audit"] as const).map((kind) => (
          <article key={kind} className="lv-panel">
            <h2>{kind === "audit" ? "Audit log" : "Security events"}</h2>
            {!data[kind].length && <p>No events recorded.</p>}
            {data[kind].map((item, i) => (
              <div className="lv-ops-row" key={i}>
                <div>
                  {item.event_code.replaceAll("_", " ")}
                  <br />
                  <small>{date(item.created_at)}</small>
                </div>
                <strong>
                  {item.severity} {item.outcome}
                </strong>
              </div>
            ))}
          </article>
        ))}
      </div>
      <dialog
        ref={dialog}
        aria-labelledby="status-confirm"
        onCancel={(e) => {
          if (change.isPending) e.preventDefault()
        }}
      >
        <h2 id="status-confirm">
          {selected?.status === "active" ? "Suspend" : "Restore"} account?
        </h2>
        <p>
          <code>{selected?.id}</code>
        </p>
        <p>This revokes all existing sessions and records an audit event.</p>
        {change.isError && (
          <p role="alert">
            Change failed. Refresh the account and sign in again if needed.
          </p>
        )}
        <footer>
          <button
            disabled={change.isPending}
            onClick={() => dialog.current?.close()}
          >
            Cancel
          </button>
          <button
            disabled={change.isPending || !selected}
            onClick={() => selected && change.mutate(selected)}
          >
            Confirm change
          </button>
        </footer>
      </dialog>
    </section>
  )
}
