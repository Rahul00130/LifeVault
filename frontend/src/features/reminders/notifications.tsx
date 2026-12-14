import { useEffect, useState, type FormEvent } from "react"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { Bell } from "lucide-react"
import { Link } from "react-router"
import { read, write } from "@/services/auth"
import "@/features/finance/finance.css"

const root = "/notifications"
type Note = {
  id: string
  title: string
  priority: string
  module: string
  kind: string
  link?: string
  read: boolean
  archived: boolean
  created_at: string
  occurrence_id?: string
}
type Config = {
  timezone: string
  enabled_modules: string[]
  channels: string[]
  module_offsets: Record<string, number[]>
  quiet_start: string | null
  quiet_end: string | null
  quiet_days: number[]
  allow_urgent: boolean
  daily_digest: boolean
  weekly_digest: boolean
  browser_permission: string
}
type History = {
  id: string
  channel: string
  status: string
  failure?: string
  attempt: number
  available_at: string
}
const notifications = ["private", "notifications"]
const safeTarget = (link?: string) =>
  link &&
  /^\/app\/(?:finance\/calendar|(?:reminders|assets|claims|deadlines|insurance|bills|subscriptions|budgets|vault\/documents)(?:\/[0-9a-f-]{36})?)$/.test(
    link,
  )
    ? link
    : "/app/reminders"

function useInbox(state = "all", offset = 0, enabled = true) {
  return useQuery({
    queryKey: [...notifications, state, offset],
    enabled,
    refetchInterval: 25000,
    queryFn: ({ signal }) =>
      read<{ items: Note[]; more: boolean }>(
        root + "?" + new URLSearchParams({ state, offset: String(offset) }),
        signal,
      ),
  })
}

function Commands({ item }: { item: Note }) {
  const cache = useQueryClient()
  const action = useMutation({
    mutationFn: ({ action, until }: { action: string; until?: string }) =>
      write(
        root + "/" + item.id + "/action",
        { action, until },
        { authenticated: true },
      ),
    onSuccess: () => cache.invalidateQueries({ queryKey: notifications }),
  })
  return (
    <div className="finance-controls">
      <Link to={safeTarget(item.link)}>Open source</Link>
      <button
        disabled={action.isPending}
        onClick={() => action.mutate({ action: item.read ? "unread" : "read" })}
      >
        {item.read ? "Mark unread" : "Mark read"}
      </button>
      <button
        disabled={action.isPending}
        onClick={() =>
          action.mutate({ action: item.archived ? "restore" : "archive" })
        }
      >
        {item.archived ? "Restore" : "Archive"}
      </button>
      {item.occurrence_id && !item.archived && (
        <button
          disabled={action.isPending}
          onClick={() =>
            action.mutate({
              action: "snooze",
              until: new Date(Date.now() + 30 * 60000).toISOString(),
            })
          }
        >
          Snooze 30 minutes
        </button>
      )}
      {action.isError && (
        <span role="alert">Could not update this notification.</span>
      )}
    </div>
  )
}

function MarkAll() {
  const cache = useQueryClient()
  const mark = useMutation({
    mutationFn: () => write(root + "/read", {}, { authenticated: true }),
    onSuccess: () => cache.invalidateQueries({ queryKey: notifications }),
  })
  return (
    <>
      <button disabled={mark.isPending} onClick={() => mark.mutate()}>
        Mark all read
      </button>
      {mark.isError && (
        <span role="alert">Could not mark notifications as read.</span>
      )}
    </>
  )
}

export function BellMenu() {
  const [open, setOpen] = useState(false)
  const count = useQuery({
    queryKey: [...notifications, "unread"],
    refetchInterval: 20000,
    queryFn: ({ signal }) => read<{ count: number }>(root + "/unread", signal),
  })
  const inbox = useInbox("unread", 0, open)
  useEffect(() => {
    if (!("Notification" in window) || Notification.permission !== "granted")
      return
    let active = true
    async function poll() {
      if (
        document.visibilityState !== "visible" ||
        Notification.permission !== "granted"
      )
        return
      try {
        const claim = await write<{ id: string } | null>(
          root + "/browser/claim",
          {},
          { authenticated: true },
        )
        if (!claim || !active) return
        const popup = new Notification("LifeVault reminder", {
          body: "Open LifeVault to review an update.",
          tag: claim.id,
        })
        popup.onclick = () => {
          window.focus()
          window.location.assign("/app/notifications")
          popup.close()
        }
        await write(
          root + "/browser/" + claim.id + "/ack",
          {},
          { authenticated: true },
        )
      } catch {
        // A claimed notification with an interrupted browser outcome is recorded by the worker.
      }
    }
    const timer = window.setInterval(() => void poll(), 30000)
    return () => {
      active = false
      window.clearInterval(timer)
    }
  }, [])
  return (
    <details
      className="lv-notification-bell"
      onToggle={(event) => setOpen(event.currentTarget.open)}
      onKeyDown={(event) => {
        if (event.key === "Escape") {
          event.currentTarget.open = false
          event.currentTarget.querySelector("summary")?.focus()
        }
      }}
    >
      <summary
        aria-label={
          count.data
            ? "Notifications, " + count.data.count + " unread"
            : "Notifications"
        }
      >
        <Bell size={19} />
        {count.data?.count ? <span>{count.data.count}</span> : null}
      </summary>
      <section className="finance-card finance-page">
        <h2>Notifications</h2>
        <Link to="/app/notifications">View all notifications</Link>
        {count.isError && <p role="alert">Unread count unavailable.</p>}
        {inbox.isPending && open && (
          <p role="status">Loading recent notifications</p>
        )}
        {inbox.error && (
          <button onClick={() => void inbox.refetch()}>
            Retry notifications
          </button>
        )}
        {inbox.data?.items.length === 0 && <p>No unread notifications.</p>}
        {!!inbox.data?.items.length && (
          <>
            <MarkAll />
            <ul>
              {inbox.data.items.slice(0, 3).map((row) => (
                <li key={row.id}>
                  <strong>{row.title}</strong>
                  <span>{row.priority}</span>
                  <Commands item={row} />
                </li>
              ))}
            </ul>
          </>
        )}
      </section>
    </details>
  )
}

function Nav() {
  return (
    <nav className="finance-nav" aria-label="Notifications">
      <Link to="/app/notifications">Inbox</Link>
      <Link to="/app/notifications/settings">Settings</Link>
      <Link to="/app/notifications/history">Delivery history</Link>
      <Link to="/app/reminders">Reminders</Link>
    </nav>
  )
}

export function NotificationPage() {
  const [state, setState] = useState("all")
  const [offset, setOffset] = useState(0)
  const [priority, setPriority] = useState("")
  const [source, setSource] = useState("")
  const [search, setSearch] = useState("")
  const query = useInbox(state, offset)
  const items = (query.data?.items ?? []).filter(
    (item) =>
      (!priority || priority === item.priority) &&
      (!source || source === item.module) &&
      item.title.toLowerCase().includes(search.toLowerCase()),
  )
  return (
    <section className="finance-page">
      <header>
        <h1>Notifications</h1>
        <Nav />
      </header>
      <div className="finance-card">
        <div className="finance-controls">
          <label>
            Inbox view
            <select
              value={state}
              onChange={(e) => {
                setState(e.target.value)
                setOffset(0)
              }}
            >
              {["all", "unread", "read", "snoozed", "archived"].map((item) => (
                <option key={item}>{item}</option>
              ))}
            </select>
          </label>
          <label>
            Priority
            <select
              value={priority}
              onChange={(e) => setPriority(e.target.value)}
            >
              <option value="">All priorities</option>
              {["low", "normal", "high", "urgent"].map((item) => (
                <option key={item}>{item}</option>
              ))}
            </select>
          </label>
          <label>
            Source
            <select value={source} onChange={(e) => setSource(e.target.value)}>
              <option value="">All sources</option>
              {["assets", "finance", "documents", "personal"].map((item) => (
                <option key={item}>{item}</option>
              ))}
            </select>
          </label>
          <label>
            Search this page
            <input value={search} onChange={(e) => setSearch(e.target.value)} />
          </label>
        </div>
        <MarkAll />
        {query.isPending && <p role="status">Loading notifications</p>}
        {query.error && (
          <p role="alert">
            Could not load notifications.{" "}
            <button onClick={() => void query.refetch()}>Retry</button>
          </p>
        )}
        {query.data &&
          (!items.length ? (
            <p>No matching notifications.</p>
          ) : (
            <ul>
              {items.map((row) => (
                <li key={row.id}>
                  <div>
                    <strong>{row.title}</strong>
                    <p>
                      {row.priority} / {row.module} /{" "}
                      {row.read ? "Read" : "Unread"}
                    </p>
                  </div>
                  <Commands item={row} />
                </li>
              ))}
            </ul>
          ))}
        {offset > 0 && (
          <button onClick={() => setOffset(offset - 25)}>Previous page</button>
        )}
        {query.data?.more && (
          <button onClick={() => setOffset(offset + 25)}>Next page</button>
        )}
      </div>
    </section>
  )
}

export function NotificationSettings() {
  const query = useQuery({
    queryKey: [...notifications, "preferences"],
    queryFn: ({ signal }) => read<Config>(root + "/preferences", signal),
  })
  return (
    <section className="finance-page">
      <header>
        <h1>Notification settings</h1>
        <Nav />
      </header>
      {query.isPending && <p role="status">Loading notification settings</p>}
      {query.error && (
        <p role="alert">
          Could not load preferences.{" "}
          <button onClick={() => void query.refetch()}>Retry</button>
        </p>
      )}
      {query.data && (
        <PreferenceForm key={JSON.stringify(query.data)} config={query.data} />
      )}
    </section>
  )
}

function PreferenceForm({ config }: { config: Config }) {
  const cache = useQueryClient()
  const [permission, setPermission] = useState(
    typeof Notification === "undefined"
      ? "unsupported"
      : (Notification.permission as string),
  )
  const update = useMutation({
    mutationFn: (value: Partial<Config>) =>
      write(root + "/preferences", value, {
        authenticated: true,
        method: "PUT",
      }),
    onSuccess: () => cache.invalidateQueries({ queryKey: notifications }),
  })
  function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const data = new FormData(event.currentTarget)
    const modules = ["personal", "assets", "finance", "documents"]
    update.mutate({
      timezone: String(data.get("timezone")),
      channels: data.getAll("channel").map(String),
      enabled_modules: data.getAll("module").map(String),
      module_offsets: Object.fromEntries(
        modules.map((module) => [
          module,
          String(data.get("offsets-" + module) || "0")
            .split(",")
            .map((x) => Number(x.trim())),
        ]),
      ),
      quiet_start: String(data.get("start") || "") || null,
      quiet_end: String(data.get("end") || "") || null,
      quiet_days: data.getAll("day").map(Number),
      allow_urgent: data.has("urgent"),
      daily_digest: data.has("daily"),
      weekly_digest: data.has("weekly"),
      browser_permission: permission,
    })
  }
  return (
    <form className="finance-card" onSubmit={save}>
      <div className="finance-controls">
        <label>
          Timezone
          <input name="timezone" required defaultValue={config.timezone} />
        </label>
        <label>
          Quiet hours start
          <input
            name="start"
            type="time"
            defaultValue={config.quiet_start?.slice(0, 5)}
          />
        </label>
        <label>
          Quiet hours end
          <input
            name="end"
            type="time"
            defaultValue={config.quiet_end?.slice(0, 5)}
          />
        </label>
      </div>
      <fieldset>
        <legend>Quiet days</legend>
        <div className="finance-controls">
          {["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"].map((day, i) => (
            <label key={day}>
              <input
                type="checkbox"
                name="day"
                value={i}
                defaultChecked={config.quiet_days.includes(i)}
              />
              {day}
            </label>
          ))}
        </div>
      </fieldset>
      <fieldset>
        <legend>Delivery channels</legend>
        <div className="finance-controls">
          {["in_app", "email", "browser"].map((code) => (
            <label key={code}>
              <input
                type="checkbox"
                name="channel"
                value={code}
                defaultChecked={config.channels.includes(code)}
              />
              {code.replace("_", " ")}
            </label>
          ))}
        </div>
      </fieldset>
      <p>
        Desktop permission: {permission}. Desktop alerts require a visible
        LifeVault tab.
      </p>
      {permission === "default" && (
        <button
          type="button"
          onClick={() =>
            void Notification.requestPermission().then(setPermission)
          }
        >
          Request desktop permission
        </button>
      )}
      <fieldset>
        <legend>Sources and reminder offsets in days</legend>
        <div className="finance-controls">
          {["personal", "finance", "assets", "documents"].map((module) => (
            <div key={module}>
              <label>
                <input
                  type="checkbox"
                  name="module"
                  value={module}
                  defaultChecked={config.enabled_modules.includes(module)}
                />
                {module}
              </label>
              <label>
                {module} offsets
                <input
                  name={"offsets-" + module}
                  defaultValue={(config.module_offsets[module] ?? [0]).join(
                    ", ",
                  )}
                />
              </label>
            </div>
          ))}
        </div>
      </fieldset>
      <div className="finance-controls">
        <label>
          <input
            name="urgent"
            type="checkbox"
            defaultChecked={config.allow_urgent}
          />
          Allow urgent exceptions
        </label>
        <label>
          <input
            name="daily"
            type="checkbox"
            defaultChecked={config.daily_digest}
          />
          Daily digest
        </label>
        <label>
          <input
            name="weekly"
            type="checkbox"
            defaultChecked={config.weekly_digest}
          />
          Weekly digest
        </label>
      </div>
      <div className="finance-controls">
        <button disabled={update.isPending}>Save notification settings</button>
        <button
          disabled={update.isPending}
          type="button"
          onClick={() => update.mutate({})}
        >
          Restore defaults
        </button>
      </div>
      {update.isSuccess && <p role="status">Settings saved.</p>}
      {update.isError && (
        <p role="alert">
          Settings were unavailable or invalid. Check timezone, quiet hours and
          offsets.
        </p>
      )}
    </form>
  )
}

export function NotificationHistory() {
  const [offset, setOffset] = useState(0)
  const query = useQuery({
    queryKey: [...notifications, "history", offset],
    queryFn: ({ signal }) =>
      read<{ items: History[]; more: boolean }>(
        root + "/history?offset=" + offset,
        signal,
      ),
  })
  return (
    <section className="finance-page">
      <header>
        <h1>Delivery history</h1>
        <Nav />
      </header>
      <div className="finance-card">
        {query.isPending && <p role="status">Loading delivery history</p>}
        {query.error && (
          <p role="alert">
            Could not load delivery history.{" "}
            <button onClick={() => void query.refetch()}>Retry</button>
          </p>
        )}
        {query.data?.items.length === 0 && (
          <p>No external delivery attempts.</p>
        )}
        <ul>
          {query.data?.items.map((row) => (
            <li key={row.id}>
              <strong>{row.channel}</strong>
              <span>
                {row.status} / attempt {row.attempt}
                {row.failure ? " / " + row.failure.replaceAll("_", " ") : ""}
              </span>
              <time dateTime={row.available_at}>
                {new Date(row.available_at).toLocaleString()}
              </time>
            </li>
          ))}
        </ul>
        {offset > 0 && (
          <button onClick={() => setOffset(offset - 25)}>Previous page</button>
        )}
        {query.data?.more && (
          <button onClick={() => setOffset(offset + 25)}>Next page</button>
        )}
      </div>
    </section>
  )
}

export function DashboardNotifications() {
  const inbox = useInbox("all")
  return (
    <>
      {inbox.isPending && <p role="status">Loading notification previews</p>}
      {inbox.isError && (
        <p role="alert">
          Notifications unavailable.{" "}
          <button onClick={() => void inbox.refetch()}>Retry</button>
        </p>
      )}
      {inbox.data &&
        (inbox.data.items.length ? (
          <>
            <MarkAll />
            <ul>
              {inbox.data.items.slice(0, 4).map((item) => (
                <li key={item.id}>
                  <strong>{item.title}</strong>
                  <span>
                    {item.priority} � {item.read ? "Read" : "Unread"}
                  </span>
                  <Commands item={item} />
                </li>
              ))}
            </ul>
          </>
        ) : (
          <p>No notifications.</p>
        ))}
      <Link to="/app/notifications">View all notifications</Link>{" "}
      <Link to="/app/notifications/history">Delivery history</Link>
    </>
  )
}
