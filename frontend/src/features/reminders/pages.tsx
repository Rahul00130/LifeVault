import { useState, type FormEvent } from "react"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import {
  Link,
  useLocation,
  useNavigate,
  useParams,
  useSearchParams,
} from "react-router"
import { read, write } from "@/services/auth"
import { CalendarGrid } from "@/features/finance/calendar-grid"
import "@/features/finance/finance.css"
import { Suggestions } from "./suggestions"
import { Statistics } from "./statistics"

type Reminder = {
  id: string
  revision: number
  title: string
  description: string
  notes: string
  category: string
  day: string
  clock: string
  timezone: string
  status: string
  priority: string
  cadence: string | null
  interval: number
  offsets: number[]
  channels: string[]
  asset_id?: string
  finance_kind?: string
  finance_id?: string
  document?: { document_id: string }
}
type Occurrence = {
  id: string
  title: string
  module: string
  priority: string
  status: string
  on: string
  scheduled_at: string
  link: string
}
const root = "/reminders"
const keys = ["private", "reminders"]
const asDay = (date: Date) =>
  [
    date.getFullYear(),
    String(date.getMonth() + 1).padStart(2, "0"),
    String(date.getDate()).padStart(2, "0"),
  ].join("-")
const period = (date: Date) => ({
  start: asDay(new Date(date.getFullYear(), date.getMonth(), 1)),
  end: asDay(new Date(date.getFullYear(), date.getMonth() + 1, 0)),
})
const targets = [
  "bills",
  "insurance",
  "subscriptions",
  "claims",
  "expenses",
  "budgets",
]
function Nav() {
  return (
    <nav className="finance-nav" aria-label="Reminders">
      <Link to="/app/reminders">Reminders</Link>
      <Link to="/app/reminders/new">New reminder</Link>
      <Link to="/app/reminders/calendar">Calendar</Link>
      <Link to="/app/notifications">Notifications</Link>
    </nav>
  )
}

function Editor({ existing }: { existing?: Reminder }) {
  const { id } = useParams()
  const [parameters] = useSearchParams()
  const [identifier, setIdentifier] = useState(() => crypto.randomUUID())
  const cache = useQueryClient()
  const navigate = useNavigate()
  const mutation = useMutation({
    mutationFn: (body: unknown) =>
      write<Reminder>(root + (id ? "/" + id : ""), body, {
        method: id ? "PUT" : "POST",
        authenticated: true,
      }),
    onSuccess: async (row) => {
      await cache.invalidateQueries({ queryKey: keys })
      setIdentifier(crypto.randomUUID())
      if (!id) void navigate("/app/reminders/" + row.id)
    },
  })
  function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const data = new FormData(event.currentTarget)
    const value = (key: string) => String(data.get(key) ?? "").trim()
    mutation.mutate({
      request_id: identifier,
      revision: existing?.revision,
      title: value("title"),
      category: value("category"),
      description: value("description"),
      notes: value("notes"),
      day: value("day"),
      clock: value("clock"),
      timezone: value("timezone"),
      priority: value("priority"),
      cadence: value("cadence") || null,
      interval: Number(value("interval")),
      offsets: value("offsets").split(",").map(Number),
      channels: data.getAll("channel"),
      asset_id: value("asset_id") || null,
      finance_kind: value("finance_kind") || null,
      finance_id: value("finance_id") || null,
      document: value("document") ? { document_id: value("document") } : null,
    })
  }
  return (
    <form onSubmit={save} className="finance-card">
      <h2>{existing ? "Edit reminder" : "Schedule a reminder"}</h2>
      <div className="finance-controls">
        <label>
          Title
          <input
            name="title"
            required
            maxLength={160}
            defaultValue={existing?.title}
          />
        </label>
        <label>
          Category
          <input
            name="category"
            required
            defaultValue={existing?.category ?? "Personal"}
          />
        </label>
        <label>
          Due date
          <input
            name="day"
            required
            type="date"
            defaultValue={existing?.day ?? asDay(new Date())}
          />
        </label>
        <label>
          Due time
          <input
            name="clock"
            required
            type="time"
            defaultValue={existing?.clock.slice(0, 5) ?? "09:00"}
          />
        </label>
        <label>
          Timezone
          <input
            name="timezone"
            required
            defaultValue={existing?.timezone ?? "Asia/Kolkata"}
          />
        </label>
        <label>
          Priority
          <select name="priority" defaultValue={existing?.priority ?? "normal"}>
            {["low", "normal", "high", "urgent"].map((value) => (
              <option key={value}>{value}</option>
            ))}
          </select>
        </label>
        <label>
          Recurrence
          <select name="cadence" defaultValue={existing?.cadence ?? ""}>
            <option value="">Once</option>
            {["daily", "weekly", "monthly", "yearly"].map((value) => (
              <option key={value}>{value}</option>
            ))}
          </select>
        </label>
        <label>
          Repeat interval
          <input
            name="interval"
            required
            type="number"
            min="1"
            max="365"
            defaultValue={existing?.interval ?? 1}
          />
        </label>
        <label>
          Days before due date, separated by commas
          <input
            name="offsets"
            required
            defaultValue={existing?.offsets.join(", ") ?? "0"}
          />
        </label>
        <label>
          Description
          <textarea
            name="description"
            maxLength={3000}
            defaultValue={existing?.description}
          />
        </label>
        <label>
          Notes
          <textarea
            name="notes"
            maxLength={3000}
            defaultValue={existing?.notes}
          />
        </label>
      </div>
      <details>
        <summary>Linked records</summary>
        <div className="finance-controls">
          <label>
            Asset ID
            <input
              name="asset_id"
              defaultValue={existing?.asset_id ?? parameters.get("asset") ?? ""}
            />
          </label>
          <label>
            Finance record type
            <select
              name="finance_kind"
              defaultValue={
                existing?.finance_kind ?? parameters.get("kind") ?? ""
              }
            >
              <option value="">None</option>
              {targets.map((target) => (
                <option key={target}>{target}</option>
              ))}
            </select>
          </label>
          <label>
            Finance record ID
            <input
              name="finance_id"
              defaultValue={
                existing?.finance_id ?? parameters.get("record") ?? ""
              }
            />
          </label>
          <label>
            Document ID
            <input
              name="document"
              defaultValue={
                existing?.document?.document_id ??
                parameters.get("document") ??
                ""
              }
            />
          </label>
        </div>
      </details>
      <fieldset>
        <legend>Notification channels</legend>
        <div className="finance-controls">
          {["in_app", "email", "browser"].map((code) => (
            <label key={code}>
              <input
                name="channel"
                type="checkbox"
                value={code}
                defaultChecked={(existing?.channels ?? ["in_app"]).includes(
                  code,
                )}
              />
              {code.replace("_", " ")}
            </label>
          ))}
        </div>
      </fieldset>
      <button disabled={mutation.isPending}>
        {existing ? "Save reminder" : "Create reminder"}
      </button>
      {mutation.isError && (
        <p role="alert">
          Could not save the reminder. Check the date, timezone, offsets and
          linked records.
        </p>
      )}
      {mutation.isSuccess && <p role="status">Reminder saved.</p>}
    </form>
  )
}

export function ReminderEditor() {
  const { id } = useParams()
  const cache = useQueryClient()
  const query = useQuery({
    queryKey: [...keys, id],
    enabled: !!id,
    queryFn: ({ signal }) => read<Reminder>(root + "/" + id, signal),
  })
  const action = useMutation({
    mutationFn: (action: string) =>
      write(root + "/" + id + "/action", { action }, { authenticated: true }),
    onSuccess: () => cache.invalidateQueries({ queryKey: keys }),
  })
  const reminder = query.data
  return (
    <section className="finance-page">
      <header>
        <h1>{reminder?.title ?? "Personal reminder"}</h1>
        <Nav />
      </header>
      {id && query.isPending && <p role="status">Loading reminder</p>}
      {query.error && (
        <p role="alert">
          Reminder unavailable.{" "}
          <button onClick={() => void query.refetch()}>Retry</button>
        </p>
      )}
      {(!id || reminder) && reminder?.status !== "cancelled" && (
        <Editor key={reminder?.revision ?? 0} existing={reminder} />
      )}
      {reminder && (
        <div className="finance-card">
          <p>Status: {reminder.status}</p>
          {reminder.status === "active" && (
            <button
              onClick={() => action.mutate("pause")}
              disabled={action.isPending}
            >
              Pause reminder
            </button>
          )}
          {reminder.status === "paused" && (
            <button
              onClick={() => action.mutate("resume")}
              disabled={action.isPending}
            >
              Resume reminder
            </button>
          )}
          {reminder.status !== "cancelled" && (
            <details>
              <summary>Cancel reminder</summary>
              <button
                disabled={action.isPending}
                onClick={() => action.mutate("cancel")}
              >
                Confirm cancellation
              </button>
            </details>
          )}
          {action.isError && (
            <p role="alert">Could not update reminder state.</p>
          )}
        </div>
      )}
    </section>
  )
}

function OccurrenceActions({ row }: { row: Occurrence }) {
  const cache = useQueryClient()
  const [custom, setCustom] = useState("")
  const action = useMutation({
    mutationFn: ({ action, until }: { action: string; until?: string }) =>
      write(
        "/reminder-occurrences/" + row.id + "/action",
        { action, until },
        { authenticated: true },
      ),
    onSuccess: async () => {
      await cache.invalidateQueries({ queryKey: keys })
      await cache.invalidateQueries({ queryKey: ["private", "notifications"] })
    },
  })
  function snooze(minutes: number) {
    action.mutate({
      action: "snooze",
      until: new Date(Date.now() + minutes * 60000).toISOString(),
    })
  }
  if (!["scheduled", "due", "overdue", "snoozed"].includes(row.status))
    return null
  return (
    <details>
      <summary>Actions</summary>
      <div className="finance-controls">
        <button
          disabled={action.isPending}
          onClick={() => action.mutate({ action: "complete" })}
        >
          Complete
        </button>
        <button
          disabled={action.isPending}
          onClick={() => action.mutate({ action: "skip" })}
        >
          Skip
        </button>
        <label>
          Snooze
          <select
            value=""
            onChange={(e) => {
              if (e.target.value) snooze(Number(e.target.value))
            }}
          >
            <option value="">Choose duration</option>
            <option value="10">10 minutes</option>
            <option value="30">30 minutes</option>
            <option value="60">1 hour</option>
            <option value="180">3 hours</option>
            <option value="1440">24 hours</option>
            <option value="10080">1 week</option>
          </select>
        </label>
        <label>
          Custom snooze until
          <input
            type="datetime-local"
            value={custom}
            onChange={(e) => setCustom(e.target.value)}
          />
        </label>
        <button
          disabled={action.isPending || !custom}
          onClick={() =>
            action.mutate({
              action: "snooze",
              until: new Date(custom).toISOString(),
            })
          }
        >
          Save custom snooze
        </button>
        {action.isError && <p role="alert">Could not apply this action.</p>}
      </div>
    </details>
  )
}

export function ReminderPage() {
  const location = useLocation()
  const grid = location.pathname.endsWith("/calendar")
  const [month, setMonth] = useState(() => new Date())
  const [selected, setSelected] = useState(() => asDay(new Date()))
  const [view, setView] = useState("month")
  const [filter, setFilter] = useState("")
  const [priority, setPriority] = useState("")
  const [source, setSource] = useState("")
  const [offset, setOffset] = useState(0)
  const dates = period(month)
  const query = useQuery({
    queryKey: [...keys, "calendar", dates],
    refetchInterval: 20000,
    queryFn: ({ signal }) =>
      read<{ items: Occurrence[]; truncated: boolean; timezone: string }>(
        root + "/calendar?" + new URLSearchParams(dates),
        signal,
      ),
  })
  const reminders = useQuery({
    queryKey: [...keys, "personal", offset],
    enabled: !grid,
    queryFn: ({ signal }) =>
      read<{ items: Reminder[]; more: boolean }>(
        root + "?offset=" + offset,
        signal,
      ),
  })
  const rows = (query.data?.items ?? []).filter(
    (row) =>
      (!filter || row.status === filter) &&
      (!priority || row.priority === priority) &&
      (!source || row.module === source),
  )
  const visible =
    grid && view === "month"
      ? rows.filter(
          (row) =>
            row.on ===
            (selected.startsWith(dates.start.slice(0, 7))
              ? selected
              : dates.start),
        )
      : rows
  const steer = (amount: number) =>
    setMonth(new Date(month.getFullYear(), month.getMonth() + amount, 1))
  return (
    <section className="finance-page">
      <header>
        <h1>{grid ? "Reminder calendar" : "Reminders"}</h1>
        <Nav />
      </header>
      <div className="finance-card">
        <div className="finance-controls">
          <button onClick={() => steer(-1)}>Previous month</button>
          <button
            onClick={() => {
              const now = new Date()
              setMonth(now)
              setSelected(asDay(now))
            }}
          >
            Today
          </button>
          <button onClick={() => steer(1)}>Next month</button>
          {grid && (
            <label>
              Calendar view
              <select value={view} onChange={(e) => setView(e.target.value)}>
                <option value="month">Month grid</option>
                <option value="agenda">Agenda</option>
              </select>
            </label>
          )}
          <label>
            Reminder status
            <select value={filter} onChange={(e) => setFilter(e.target.value)}>
              <option value="">All statuses</option>
              {[
                "scheduled",
                "due",
                "overdue",
                "snoozed",
                "completed",
                "dismissed",
                "cancelled",
              ].map((status) => (
                <option key={status}>{status}</option>
              ))}
            </select>
          </label>
          <label>
            Source filter
            <select value={source} onChange={(e) => setSource(e.target.value)}>
              <option value="">All sources</option>
              {["personal", "finance", "assets", "documents"].map((item) => (
                <option key={item}>{item}</option>
              ))}
            </select>
          </label>
          <label>
            Priority filter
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
        </div>
        {query.isPending && <p role="status">Loading scheduled reminders</p>}
        {query.error && (
          <p role="alert">
            Could not load the schedule.{" "}
            <button onClick={() => void query.refetch()}>Retry</button>
          </p>
        )}
        {query.data && (
          <>
            <p>Timezone {query.data.timezone}</p>
            {grid && view === "month" && (
              <CalendarGrid
                start={dates.start}
                selected={selected}
                choose={setSelected}
                events={rows.map((row) => ({
                  id: row.id,
                  on: row.on,
                  type: "reminders",
                  event: row.module,
                  title: row.title,
                  status: row.status,
                  currency: "",
                  amount: "",
                  link: row.link,
                }))}
              />
            )}
            <h2>
              {grid && view === "month"
                ? "Selected date actions"
                : "Scheduled reminders"}
            </h2>
            {visible.length ? (
              <ul>
                {visible.map((row) => (
                  <li key={row.id}>
                    <div>
                      <strong>{row.title}</strong>
                      <p>
                        {row.on} / {row.status} / {row.priority} / {row.module}
                      </p>
                      <Link to={row.link}>Open source</Link>
                    </div>
                    <OccurrenceActions row={row} />
                  </li>
                ))}
              </ul>
            ) : (
              <p>No reminders in this view.</p>
            )}
            {query.data.truncated && (
              <p>
                Results are limited to 250 scheduled items for this interval.
              </p>
            )}
          </>
        )}
      </div>
      {!grid && (
        <div className="finance-card">
          <h2>Personal reminders</h2>
          {reminders.error && (
            <p role="alert">
              Could not load personal reminders.{" "}
              <button onClick={() => void reminders.refetch()}>Retry</button>
            </p>
          )}
          {reminders.data?.items.length === 0 && (
            <p>No personal reminders yet.</p>
          )}
          <ul>
            {reminders.data?.items.map((row) => (
              <li key={row.id}>
                <Link to={"/app/reminders/" + row.id}>{row.title}</Link>
                <span>
                  {row.day} / {row.status}
                </span>
              </li>
            ))}
          </ul>
          {offset > 0 && (
            <button onClick={() => setOffset(offset - 25)}>
              Previous page
            </button>
          )}
          {reminders.data?.more && (
            <button onClick={() => setOffset(offset + 25)}>Next page</button>
          )}
        </div>
      )}
      {!grid && (
        <>
          <Statistics />
          <Suggestions />
        </>
      )}
    </section>
  )
}
