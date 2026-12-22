import { FinancialTrends } from "./financial-trends"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { lazy, Suspense, useEffect, useRef, useState, type FormEvent } from "react"
import { Link, useLocation, useParams } from "react-router"
import { csrfValue, explain, read, write } from "@/services/auth"
import "@/features/finance/finance.css"
import "./discovery.css"

const root = "/discovery"
const SpendingChart = lazy(() => import("@/features/dashboard/spending-chart"))
const sections = [
  "finance",
  "assets",
  "documents",
  "warranties",
  "insurance",
  "subscriptions",
  "reminders",
  "organization",
] as const
const sources = [
  "documents",
  "assets",
  "warranties",
  "warranty-claims",
  "services",
  "maintenance",
  "bills",
  "subscriptions",
  "insurance",
  "expenses",
  "budgets",
  "claims",
  "reminders",
  "deadlines",
  "notifications",
] as const
const preferenceKey = ["private", "discovery", "preferences"]

type Search = {
  query: string
  source?: string
  start?: string
  end?: string
  currency?: string
  category?: string
  minimum?: string
  maximum?: string
  status?: string
  archived?: boolean
  tag?: string
  favorite_only?: boolean
  date_type?: string
  priority?: string
  sort?: string
  page: number
}
type Report = {
  granularity?: "daily" | "weekly" | "monthly" | "quarterly" | "yearly"
  upcoming_days?: number
  section: string
  start: string
  end: string
  currency?: string
  category_id?: string
  title: string
  format: string
}
type Preferences = {
  history_enabled: boolean
  history: Search[]
  searches: { name: string; search: Search }[]
  reports: Report[]
}
type Result = {
  id: string
  title: string
  source: string
  category?: string | null
  status: string | null
  date: string | null
  amount: string | null
  currency: string | null
  match: string
  link: string
}
type Matches = {
  items: Result[]
  more: boolean
  truncated: boolean
  scanned_count: number
  scanned_limit: number
  interpreted: Record<string, string>
  total: number
}
type CategoryOption = {
  id: string
  label: string
  code: string
}
type ComparisonResponse = {
  current_start: string
  current_end: string
  previous_start: string
  previous_end: string
  items: {
    currency: string
    previous: string | null
    current: string | null
    difference: string | null
    percent: string | null
  }[]
}

const submit = <T,>(route: string, body: unknown) =>
  write<T>(root + route, body, { authenticated: true })
const optional = (data: FormData, key: string) =>
  String(data.get(key) ?? "").trim() || undefined
const mask = (value: string, privateView: boolean) =>
  privateView ? "••••••" : value

function DiscoveryNav({
  active,
  privateView,
  onTogglePrivacy,
}: {
  active: "search" | "analytics" | "reports"
  privateView: boolean
  onTogglePrivacy: () => void
}) {
  return (
    <nav className="finance-nav" aria-label="Discovery workspace">
      <Link
        to="/app/search"
        aria-current={active === "search" ? "page" : undefined}
      >
        Record search
      </Link>
      <Link
        to="/app/analytics"
        aria-current={active === "analytics" ? "page" : undefined}
      >
        Analytics studio
      </Link>
      <Link
        to="/app/reports"
        aria-current={active === "reports" ? "page" : undefined}
      >
        Report builder
      </Link>
      <button
        type="button"
        className="discovery-secondary"
        aria-pressed={privateView}
        onClick={onTogglePrivacy}
      >
        {privateView ? "Show private values" : "Conceal private values"}
      </button>
    </nav>
  )
}

function usePreferences() {
  const cache = useQueryClient()
  const preference = useQuery({
    queryKey: preferenceKey,
    queryFn: ({ signal }) => read<Preferences>(root + "/preferences", signal),
  })
  const save = useMutation({
    mutationFn: (value: Preferences) =>
      write<Preferences>(root + "/preferences", value, {
        authenticated: true,
        method: "PUT",
      }),
    onSuccess: (data) => {
      cache.setQueryData(preferenceKey, data)
    },
  })
  return { preference, save }
}

function SearchPage({
  privateView,
  onTogglePrivacy,
}: {
  privateView: boolean
  onTogglePrivacy: () => void
}) {
  const { preference, save } = usePreferences()
  const [criteria, setCriteria] = useState<Search>({ query: "", page: 1 })
  const [name, setName] = useState("")
  const searchController = useRef<AbortController | null>(null)

  useEffect(() => {
    return () => searchController.current?.abort()
  }, [])

  const matches = useMutation({
    mutationFn: ({ body, signal }: { body: Search; signal: AbortSignal }) =>
      write<Matches>(root + "/search", body, {
        authenticated: true,
        signal,
      }),
    onSuccess: (_, { body, signal }) => {
      if (signal.aborted) return
      if (
        body.page !== 1 ||
        !preference.data?.history_enabled ||
        save.isPending
      )
        return
      const previous = preference.data.history.filter(
        (item) => JSON.stringify(item) !== JSON.stringify(body),
      )
      save.mutate({
        ...preference.data,
        history: [body, ...previous].slice(0, 10),
      })
    },
  })
  function run(body: Search) {
    searchController.current?.abort()
    const controller = new AbortController()
    searchController.current = controller
    setCriteria(body)
    matches.mutate({ body, signal: controller.signal })
  }
  function apply(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const data = new FormData(event.currentTarget)
    run({
      query: String(data.get("query") ?? ""),
      source: optional(data, "source"),
      category: optional(data, "category"),
      status: optional(data, "status"),
      start: optional(data, "start"),
      end: optional(data, "end"),
      currency: optional(data, "currency")?.toUpperCase(),
      minimum: optional(data, "minimum"),
      maximum: optional(data, "maximum"),
      archived: data.has("archived"),
      tag: optional(data, "tag"),
      favorite_only: data.has("favorite_only"),
      date_type: optional(data, "date_type"),
      priority: optional(data, "priority"),
      sort: optional(data, "sort"),
      page: 1,
    })
  }
  const state = preference.data
  return (
    <main className="finance-page" data-privacy={privateView}>
      <section className="finance-card">
        <div className="discovery-header">
          <div>
            <h1>Universal record search</h1>
            <p>
              Search your encrypted documents, confirmed OCR fields, assets,
              warranties, insurance, finance records, reminders, deadlines and notifications on demand.
            </p>
          </div>
          <DiscoveryNav
            active="search"
            privateView={privateView}
            onTogglePrivacy={onTogglePrivacy}
          />
        </div>
        {privateView && (
          <p className="discovery-notice" role="status">
            Private values and history are concealed visually. Access and
            encryption settings are unchanged.
          </p>
        )}
        <form
          className="finance-controls"
          onSubmit={apply}
          key={JSON.stringify({ ...criteria, page: 1 })}
        >
          <label>
            Search records{" "}
            <input
              name="query"
              type={privateView ? "password" : "text"}
              defaultValue={criteria.query}
              maxLength={160}
              placeholder="Unpaid electricity bills"
            />
          </label>
          <label>
            Record type{" "}
            <select name="source" defaultValue={criteria.source ?? ""}>
              <option value="">All searchable records</option>
              {sources.map((source) => (
                <option key={source}>{source}</option>
              ))}
            </select>
          </label>
          <label>
            Sort results
            <select name="sort" defaultValue={criteria.sort ?? "relevance"}>
              <option value="relevance">Most relevant</option>
              <option value="newest">Newest first</option>
              <option value="oldest">Oldest first</option>
              <option value="title">Title A-Z</option>
            </select>
          </label>
          <details>
            <summary>Advanced search filters</summary>
            <div className="finance-controls">
              <label>
                Date field
                <select
                  name="date_type"
                  defaultValue={criteria.date_type ?? "default"}
                >
                  <option value="default">Record-specific date</option>
                  <option value="created">Created date</option>
                  <option value="updated">Updated date</option>
                  <option value="document">Document date</option>
                  <option value="expiry">Expiry date</option>
                </select>
              </label>
              <label>
                <input
                  type="checkbox"
                  name="favorite_only"
                  defaultChecked={criteria.favorite_only ?? false}
                />
                Favourite documents only
              </label>
              <label>
                Document tag
                <input
                  name="tag"
                  type={privateView ? "password" : "text"}
                  maxLength={80}
                  defaultValue={criteria.tag}
                  placeholder="Exact tag name"
                />
              </label>
              <label>
                Reminder and notification priority
                <select name="priority" defaultValue={criteria.priority ?? ""}>
                  <option value="">Any priority</option>
                  <option value="low">Low</option>
                  <option value="normal">Normal</option>
                  <option value="high">High</option>
                  <option value="urgent">Urgent</option>
                </select>
              </label>
              <label>
                Category{" "}
                <input
                  name="category"
                  type={privateView ? "password" : "text"}
                  maxLength={80}
                  defaultValue={criteria.category}
                  placeholder="Electricity, Electronics..."
                />
              </label>
              <label hidden={privateView}>
                From{" "}
                <input type="date" name="start" defaultValue={criteria.start} />
              </label>
              <label hidden={privateView}>
                Through{" "}
                <input type="date" name="end" defaultValue={criteria.end} />
              </label>
              <label hidden={privateView}>
                Currency{" "}
                <input
                  name="currency"
                  maxLength={3}
                  defaultValue={criteria.currency}
                />
              </label>
              <label hidden={privateView}>
                Minimum amount{" "}
                <input
                  type="number"
                  name="minimum"
                  min={0}
                  step=".0001"
                  defaultValue={criteria.minimum}
                />
              </label>
              <label hidden={privateView}>
                Maximum amount{" "}
                <input
                  type="number"
                  name="maximum"
                  min={0}
                  step=".0001"
                  defaultValue={criteria.maximum}
                />
              </label>
              <label hidden={privateView}>
                Lifecycle status{" "}
                <input
                  name="status"
                  maxLength={32}
                  defaultValue={criteria.status}
                />
              </label>
              <label>
                <input
                  type="checkbox"
                  name="archived"
                  defaultChecked={criteria.archived}
                />{" "}
                Archived records only
              </label>
            </div>
          </details>
          <button type="submit" disabled={matches.isPending}>
            Search
          </button>
          {matches.isPending && (
            <button
              type="button"
              className="discovery-secondary"
              onClick={() => {
                searchController.current?.abort()
                matches.reset()
              }}
            >
              Cancel search
            </button>
          )}
        </form>
        {matches.error && <p role="alert">{explain(matches.error)}</p>}
        {matches.isPending && (
          <p role="status">Searching authorized records</p>
        )}
        {matches.data && !matches.isPending && (
          <>
            {!privateView && Object.keys(matches.data.interpreted).length > 0 && (
              <p className="discovery-notice">
                Interpreted filters ·{" "}
                {Object.entries(matches.data.interpreted)
                  .map(([key, value]) => key + " " + value)
                  .join(", ")}
              </p>
            )}
            {matches.data.truncated && (
              <p className="discovery-notice" role="status">
                Partial results ({matches.data.scanned_count} records scanned,
                limit {matches.data.scanned_limit} per source). Narrow your
                filters to search beyond the per-source candidate window.
              </p>
            )}
            <p>
              {matches.data.total} matches across {matches.data.scanned_count}{" "}
              scanned records.
            </p>
            {matches.data.items.length === 0 ? (
              <p>
                No matching authorized records found. Adjust your terms or
                filters.
              </p>
            ) : (
              <ul>
                {matches.data.items.map((item) => (
                  <li key={item.source + item.id}>
                    <div>
                      <Link to={item.link}>
                        {privateView ? "Protected record" : item.title}
                      </Link>
                      <p>
                        {[
                          item.source,
                          privateView ? undefined : item.category,
                          privateView ? undefined : item.status,
                          privateView ? undefined : item.date?.slice(0, 10),
                          item.amount &&
                            mask(
                              `${item.currency ?? ""} ${item.amount}`.trim(),
                              privateView,
                            ),
                          item.match,
                        ]
                          .filter(Boolean)
                          .join(" · ")}
                      </p>
                    </div>
                  </li>
                ))}
              </ul>
            )}
            <div className="discovery-actions">
              <button
                type="button"
                className="discovery-secondary"
                disabled={criteria.page <= 1}
                onClick={() => run({ ...criteria, page: criteria.page - 1 })}
              >
                Previous results
              </button>
              <button
                type="button"
                className="discovery-secondary"
                disabled={!matches.data.more}
                onClick={() => run({ ...criteria, page: criteria.page + 1 })}
              >
                Next results
              </button>
            </div>
          </>
        )}
      </section>
      <section className="finance-card">
        <h2>Saved searches and history</h2>
        {preference.isPending && (
          <p role="status">Loading encrypted search preferences</p>
        )}
        {preference.error && <p role="alert">{explain(preference.error)}</p>}
        {save.error && <p role="alert">{explain(save.error)}</p>}
        {state && (
          <>
            <div className="discovery-actions">
              <label>
                <input
                  type="checkbox"
                  checked={state.history_enabled}
                  disabled={save.isPending}
                  onChange={(event) =>
                    save.mutate({
                      ...state,
                      history_enabled: event.target.checked,
                      history: event.target.checked ? state.history : [],
                    })
                  }
                />{" "}
                Keep private search history
              </label>
              {state.history.length > 0 && (
                <button
                  type="button"
                  className="discovery-secondary"
                  disabled={save.isPending}
                  onClick={() => save.mutate({ ...state, history: [] })}
                >
                  Clear history
                </button>
              )}
            </div>
            {!privateView && state.history.length > 0 && (
              <ul>
                {state.history.map((item, index) => (
                  <li key={index}>
                    <button
                      type="button"
                      className="discovery-secondary"
                      onClick={() => run(item)}
                    >
                      {item.query || item.source || "Filtered search"}
                    </button>
                    <button
                      type="button"
                      className="discovery-secondary"
                      disabled={save.isPending}
                      onClick={() =>
                        save.mutate({
                          ...state,
                          history: state.history.filter((_, i) => i !== index),
                        })
                      }
                    >
                      Remove history entry
                    </button>
                  </li>
                ))}
              </ul>
            )}
            <div className="finance-controls">
              <label>
                Saved search name{" "}
                <input
                  value={name}
                  type={privateView ? "password" : "text"}
                  maxLength={80}
                  onChange={(event) => setName(event.target.value)}
                />
              </label>
              <button
                type="button"
                disabled={
                  !name.trim() ||
                  save.isPending ||
                  (state.searches.length >= 20 &&
                    !state.searches.some((item) => item.name === name.trim()))
                }
                onClick={() =>
                  save.mutate({
                    ...state,
                    searches: [
                      { name: name.trim(), search: { ...criteria, page: 1 } },
                      ...state.searches.filter(
                        (item) => item.name !== name.trim(),
                      ),
                    ],
                  })
                }
              >
                Save or update named search
              </button>
            </div>
            {state.searches.length === 0 ? (
              <p>No saved searches yet.</p>
            ) : (
              <ul>
                {state.searches.map((item) => (
                  <li key={item.name}>
                    <button
                      type="button"
                      className="discovery-secondary"
                      onClick={() => {
                        setName(item.name)
                        run(item.search)
                      }}
                    >
                      {privateView ? "Saved search" : item.name}
                    </button>
                    <button
                      type="button"
                      className="discovery-secondary"
                      disabled={save.isPending}
                      onClick={() =>
                        save.mutate({
                          ...state,
                          searches: state.searches.filter(
                            (entry) => entry.name !== item.name,
                          ),
                        })
                      }
                    >
                      Delete saved search
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </>
        )}
      </section>
    </main>
  )
}

function normalizeRows(
  section: string,
  payload: Record<string, unknown>,
  privateView: boolean,
): [string, string][] {
  if (section === "finance") {
    const out: [string, string][] = []
    const actual = (payload.actual ?? {}) as Record<string, string>
    const outstanding = (payload.outstanding_bills ?? {}) as Record<
      string,
      string
    >
    const commitments = (payload.commitments ?? {}) as Record<string, string>
    const subEst = (payload.subscription_monthly_estimate ?? {}) as Record<
      string,
      string
    >
    const cash = (payload.cash ?? {}) as Record<string, Record<string, string>>
    const labels = (payload.category_labels ?? {}) as Record<string, string>
    const categories = (payload.categories ?? []) as {
      currency: string
      category_id: string
      amount: string
    }[]
    const budgets = (payload.budgets ?? []) as {
      title: string
      currency: string
      spent: string
      amount: string
      remaining: string
      threshold: string
    }[]
    for (const [code, amt] of Object.entries(actual))
      out.push([`Net expenditure (${code})`, mask(`${code} ${amt}`, privateView)])
    for (const [code, row] of Object.entries(cash)) {
      out.push([
        `Gross expenditure (${code})`,
        mask(`${code} ${row.gross}`, privateView),
      ])
      out.push([
        `Refunds and reimbursements (${code})`,
        mask(`${code} ${row.credits}`, privateView),
      ])
    }
    for (const [code, amt] of Object.entries(outstanding))
      out.push([`Outstanding bills (${code})`, mask(`${code} ${amt}`, privateView)])
    for (const [code, amt] of Object.entries(commitments))
      out.push([
        `Expected commitments (${code})`,
        mask(`${code} ${amt}`, privateView),
      ])
    for (const [code, amt] of Object.entries(subEst))
      out.push([
        `Subscription monthly estimate (${code})`,
        mask(`${code} ${amt}`, privateView),
      ])
    for (const row of categories) {
      const label = labels[row.category_id] ?? "Other"
      out.push([
        `Category · ${label} (${row.currency})`,
        mask(`${row.currency} ${row.amount}`, privateView),
      ])
    }
    for (const b of budgets) {
      out.push([
        `Budget · ${b.title} (${b.currency})`,
        mask(
          `${b.spent} / ${b.amount} (remaining ${b.remaining}, ${b.threshold.replaceAll("_", " ")})`,
          privateView,
        ),
      ])
    }
    return out
  }
  if (section === "assets") {
    const out: [string, string][] = []
    const labels = (payload.category_labels ?? {}) as Record<string, string>
    const lifecycle = (payload.lifecycle ?? {}) as Record<string, number>
    const catCounts = (payload.category_counts ?? {}) as Record<string, number>
    const currencies = (payload.currencies ?? {}) as Record<
      string,
      Record<string, string>
    >
    for (const [status, count] of Object.entries(lifecycle))
      out.push([`Lifecycle · ${status}`, String(count)])
    for (const [id, count] of Object.entries(catCounts))
      out.push([`Category · ${labels[id] ?? id}`, String(count)])
    for (const [code, vals] of Object.entries(currencies)) {
      for (const [k, v] of Object.entries(vals))
        out.push([`${k} (${code})`, mask(`${code} ${v}`, privateView)])
    }
    return out
  }
  if (section === "organization") {
    const out: [string, string][] = []
    const factors = (payload.factors ?? []) as {
      label: string
      complete: number
      total: number
    }[]
    for (const f of factors) out.push([f.label, `${f.complete} / ${f.total}`])
    return out
  }
  const flatten = (value: unknown, path = ""): [string, string][] => {
    if (value == null) return []
    if (typeof value !== "object") {
      const text = String(value)
      return [
        [
          path,
          privateView && /amount|total|spent|premium|used|bytes|actual|monthly|annual|savings/i.test(path)
            ? "••••••"
            : text,
        ],
      ]
    }
    if (Array.isArray(value)) {
      return value.flatMap((entry, index) => {
        if (entry && typeof entry === "object" && "name" in entry && "count" in entry) {
          const item = entry as { name: string; count: number }
          return [[`${path} · ${item.name}`, String(item.count)]]
        }
        return flatten(entry, `${path} [${index + 1}]`)
      })
    }
    return Object.entries(value).flatMap(([key, child]) =>
      flatten(child, path ? `${path} / ${key}` : key),
    )
  }
  return flatten(payload)
}

function AnalyticsPage({
  reports,
  privateView,
  onTogglePrivacy,
}: {
  reports: boolean
  privateView: boolean
  onTogglePrivacy: () => void
}) {
  const { section } = useParams()
  const today = new Date().toLocaleDateString("sv-SE")
  const [draft, setDraft] = useState<Report>({
    section:
      section && (sections as readonly string[]).includes(section)
        ? section
        : "finance",
    start: today.slice(0, 7) + "-01",
    end: today,
    title: "LifeVault analytics",
    format: "csv",
  })
  const [downloadError, setDownloadError] = useState("")
  const [downloading, setDownloading] = useState(false)
  const categories = useQuery({
    queryKey: ["private", "discovery", "categories"],
    queryFn: ({ signal }) =>
      read<CategoryOption[]>(root + "/categories", signal),
  })
  const data = useMutation({
    mutationFn: (body: Report) =>
      submit<Record<string, unknown>>("/analytics", body),
  })
  const compare = useMutation({
    mutationFn: (body: Report) =>
      submit<ComparisonResponse>("/comparison", body),
  })
  const { preference, save } = usePreferences()
  const state = preference.data

  async function download() {
    setDownloading(true)
    setDownloadError("")
    try {
      const response = await fetch("/api/v1/discovery/report", {
        method: "POST",
        credentials: "same-origin",
        headers: {
          "Content-Type": "application/json",
          "X-CSRF-Token": await csrfValue(),
        },
        body: JSON.stringify(draft),
      })
      if (!response.ok)
        throw new Error(
          "Report download failed. Check your session and date range.",
        )
      const url = URL.createObjectURL(await response.blob())
      const link = document.createElement("a")
      link.href = url
      link.download = `lifevault-analytics-${draft.section}.${draft.format}`
      link.click()
      window.setTimeout(() => URL.revokeObjectURL(url), 1000)
    } catch (error) {
      setDownloadError(explain(error))
    } finally {
      setDownloading(false)
    }
  }

  const appliedReport = data.variables
  const rows = data.data
    ? normalizeRows(appliedReport?.section ?? draft.section, data.data, privateView).slice(0, 200)
    : []
  const daily = (data.data?.daily ?? []) as {
    on: string
    amount: string
    currency: string
  }[]
  const cashMap = (data.data?.cash ?? {}) as Record<
    string,
    { gross: string; credits: string; premiums: string; assets: string }
  >
  const categoryLabels = (data.data?.category_labels ?? {}) as Record<
    string,
    string
  >
  const categoryItems = (data.data?.categories ?? []) as {
    currency: string
    category_id: string
    amount: string
  }[]
  const currency = appliedReport?.currency || daily[0]?.currency
  const series = daily.filter((row) => row.currency === currency)
  const categoryChart = currency
    ? categoryItems
        .filter((row) => row.currency === currency)
        .map((row) => ({
          label: categoryLabels[row.category_id] ?? "Other",
          amount: Number(row.amount),
        }))
    : []
  const insights =
    appliedReport?.section === "organization" && data.data && !privateView
      ? ((data.data.insights ?? []) as {
          id: string
          title: string
          reason: string
          link: string
        }[])
      : []

  return (
    <main className="finance-page" data-privacy={privateView}>
      {!reports && appliedReport?.section === "finance" && data.data && !data.isPending && !data.isError && (
        <FinancialTrends
          key={JSON.stringify(appliedReport)}
          report={appliedReport}
          privateView={privateView}
          initialData={data.data.timeseries}
        />
      )}

      <section className="finance-card">
        <div className="discovery-header">
          <div>
            <h1>{reports ? "Report builder" : "Analytics studio"}</h1>
            <p>
              Owner-scoped metrics, historical trends, period comparisons and
              tabular exports derived from verified LifeVault records.
            </p>
          </div>
          <DiscoveryNav
            active={reports ? "reports" : "analytics"}
            privateView={privateView}
            onTogglePrivacy={onTogglePrivacy}
          />
        </div>
        {privateView && (
          <p className="discovery-notice" role="status">
            Monetary figures are concealed visually. Access and encryption
            settings are unchanged.
          </p>
        )}
        <form
          className="finance-controls"
          onSubmit={(event) => {
            event.preventDefault()
            data.mutate(draft)
          }}
        >
          <label>
            Section{" "}
            <select
              value={draft.section}
              onChange={(event) =>
                setDraft({
                  ...draft,
                  section: event.target.value,
                  category_id:
                    event.target.value === "finance"
                      ? draft.category_id
                      : undefined,
                })
              }
            >
              {sections.map((item) => (
                <option key={item}>{item}</option>
              ))}
            </select>
          </label>
          <label>
            Start{" "}
            <input
              required
              type="date"
              value={draft.start}
              onChange={(event) =>
                setDraft({ ...draft, start: event.target.value })
              }
            />
          </label>
          <label>
            End{" "}
            <input
              required
              type="date"
              min={draft.start}
              value={draft.end}
              onChange={(event) =>
                setDraft({ ...draft, end: event.target.value })
              }
            />
          </label>
          <label>
            Currency{" "}
            <input
              value={draft.currency ?? ""}
              maxLength={3}
              placeholder="All"
              onChange={(event) =>
                setDraft({
                  ...draft,
                  currency: event.target.value.toUpperCase() || undefined,
                })
              }
            />
          </label>
          {draft.section === "finance" && categories.data && (
            <label>
              Expense category{" "}
              <select
                value={draft.category_id ?? ""}
                onChange={(event) =>
                  setDraft({
                    ...draft,
                    category_id: event.target.value || undefined,
                  })
                }
              >
                <option value="">All categories</option>
                {categories.data.map((cat) => (
                  <option key={cat.id} value={cat.id}>
                    {cat.label}
                  </option>
                ))}
              </select>
            </label>
          )}
          {draft.section === "finance" && (
            <label>
              Financial aggregation
              <select
                value={draft.granularity ?? "monthly"}
                onChange={(event) =>
                  setDraft({
                    ...draft,
                    granularity: event.target.value as NonNullable<Report["granularity"]>,
                  })
                }
              >
                <option value="daily">Daily</option>
                <option value="weekly">Weekly</option>
                <option value="monthly">Monthly</option>
                <option value="quarterly">Quarterly</option>
                <option value="yearly">Yearly</option>
              </select>
            </label>
          )}
          {draft.section === "subscriptions" && (
            <label>
              Upcoming subscription window
              <select
                value={draft.upcoming_days ?? 30}
                onChange={(event) =>
                  setDraft({
                    ...draft,
                    upcoming_days: Number(event.target.value),
                  })
                }
              >
                {[7, 15, 30, 60, 90].map((days) => (
                  <option key={days} value={days}>{days} days</option>
                ))}
              </select>
            </label>
          )}
          {reports && (
            <>
              <label>
                Report title{" "}
                <input
                  value={draft.title}
                  type={privateView ? "password" : "text"}
                  required
                  maxLength={100}
                  onChange={(event) =>
                    setDraft({ ...draft, title: event.target.value })
                  }
                />
              </label>
              <label>
                File format{" "}
                <select
                  value={draft.format}
                  onChange={(event) =>
                    setDraft({ ...draft, format: event.target.value })
                  }
                >
                  <option>csv</option>
                  <option>xlsx</option>
                  <option>pdf</option>
                </select>
              </label>
            </>
          )}
          <div className="discovery-actions">
            <button type="submit" disabled={data.isPending}>
              {reports ? "Preview metrics" : "Show analytics"}
            </button>
            {draft.section === "finance" && (
              <button
                type="button"
                className="discovery-secondary"
                disabled={compare.isPending}
                onClick={() => compare.mutate(draft)}
              >
                Compare preceding period
              </button>
            )}
            {reports && (
              <button
                type="button"
                disabled={downloading || privateView}
                onClick={() => void download()}
              >
                Download report
              </button>
            )}
          </div>
        </form>
        {reports && (
          <p className="discovery-notice">
            Warning: Downloaded CSV, XLSX and PDF reports contain plaintext
            data outside LifeVault&apos;s encrypted vault. Keep exported files
            in private storage.
          </p>
        )}
        {(data.isPending || compare.isPending) && (
          <p role="status">Calculating authorized metrics</p>
        )}
        {(data.error || compare.error || downloadError) && (
          <p role="alert">
            {downloadError || explain(data.error || compare.error)}
          </p>
        )}
        {data.data && !privateView && (
          <>
            <p className="discovery-notice">
              {appliedReport?.section === "finance"
                ? "Recorded expenditure uses the selected period. Outstanding bills and expected commitments are snapshot metrics."
                : appliedReport?.section === "insurance"
                  ? "Recorded premiums and renewal dates use the selected period. Policy and claim counts are current snapshots."
                  : "Current snapshot metrics. Historical snapshots are not available."}
            </p>
            {appliedReport?.category_id && appliedReport.section === "finance" && (
              <p className="discovery-notice">
                Category-level outstanding bills, commitments and subscription estimates: N/A.
              </p>
            )}
            <MetricsTable title="Recorded metrics" rows={rows} />
            {rows.length === 200 && (
              <p>Preview limited to 200 metric rows.</p>
            )}
          </>
        )}
        {data.data && privateView && (
          <p role="status">Private analytics values and labels concealed.</p>
        )}
        {insights.length > 0 && (
          <section>
            <h2>Rule-based recommendations</h2>
            <ul>
              {insights.map((item) => (
                <li key={item.id}>
                  <div>
                    <strong>{item.title}</strong>
                    <p>{item.reason}</p>
                  </div>
                  <Link to={item.link}>Review</Link>
                </li>
              ))}
            </ul>
          </section>
        )}
        {currency && series.length > 0 && !privateView && (
          <Suspense fallback={<p role="status">Loading spending chart</p>}>
            <SpendingChart
              daily={series}
              cash={cashMap[currency]}
              currency={currency}
              comparisons={
                categoryChart.length
                  ? { "By category": categoryChart }
                  : {}
              }
            />
          </Suspense>
        )}
        {compare.data && !privateView && (
          <section>
            <h2>
              Period comparison ({compare.data.previous_start} to{" "}
              {compare.data.previous_end} vs {compare.data.current_start} to{" "}
              {compare.data.current_end})
            </h2>
            {compare.data.items.length === 0 ? (
              <p>No recorded expenditure in either period.</p>
            ) : (
              <div className="discovery-table-wrap">
                <table className="discovery-table">
                  <thead>
                    <tr>
                      <th scope="col">Currency</th>
                      <th scope="col">Previous</th>
                      <th scope="col">Current</th>
                      <th scope="col">Difference</th>
                      <th scope="col">Change</th>
                    </tr>
                  </thead>
                  <tbody>
                    {compare.data.items.map((item) => (
                      <tr key={item.currency}>
                        <th scope="row">{mask(item.currency, privateView)}</th>
                        <td>
                          {mask(item.previous ?? "N/A", privateView)}
                        </td>
                        <td>
                          {mask(item.current ?? "N/A", privateView)}
                        </td>
                        <td>
                          {mask(item.difference ?? "—", privateView)}
                        </td>
                        <td>
                          {item.percent != null
                            ? mask(
                                `${Number(item.percent).toFixed(1)}%`,
                                privateView,
                              )
                            : "—"}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        )}
      </section>
      {reports && (
        <section className="finance-card">
          <h2>Saved report definitions</h2>
          {preference.isPending && (
            <p role="status">Loading encrypted saved reports</p>
          )}
          {(preference.error || save.error) && (
            <p role="alert">{explain(preference.error || save.error)}</p>
          )}
          {state && (
            <>
              <button
                type="button"
                disabled={
                  save.isPending ||
                  !draft.title.trim() ||
                  (state.reports.length >= 20 &&
                    !state.reports.some((row) => row.title === draft.title))
                }
                onClick={() =>
                  save.mutate({
                    ...state,
                    reports: [
                      draft,
                      ...state.reports.filter(
                        (row) => row.title !== draft.title,
                      ),
                    ],
                  })
                }
              >
                Save or update report
              </button>
              {state.reports.length === 0 ? (
                <p>No saved report definitions yet.</p>
              ) : (
                <ul>
                  {state.reports.map((item) => (
                    <li key={item.title}>
                      <button
                        type="button"
                        className="discovery-secondary"
                        onClick={() => {
                          setDraft(item)
                          data.mutate(item)
                        }}
                      >
                        {privateView
                          ? "Saved report"
                          : `${item.title} (${item.section}, ${item.format.toUpperCase()})`}
                      </button>
                      <button
                        type="button"
                        className="discovery-secondary"
                        disabled={save.isPending}
                        onClick={() =>
                          save.mutate({
                            ...state,
                            reports: state.reports.filter(
                              (row) => row.title !== item.title,
                            ),
                          })
                        }
                      >
                        Delete report definition
                      </button>
                    </li>
                  ))}
                </ul>
              )}
            </>
          )}
        </section>
      )}
    </main>
  )
}

function MetricsTable({
  title,
  rows,
}: {
  title: string
  rows: [string, string][]
}) {
  return (
    <section>
      <h2>{title}</h2>
      {rows.length ? (
        <div className="discovery-table-wrap">
          <table className="discovery-table">
            <thead>
              <tr>
                <th scope="col">Metric</th>
                <th scope="col">Recorded value</th>
              </tr>
            </thead>
            <tbody>
              {rows.map(([key, value], index) => (
                <tr key={`${key}-${index}`}>
                  <th scope="row">{key.replaceAll("_", " ")}</th>
                  <td>{value}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <p>No recorded data in this view.</p>
      )}
    </section>
  )
}

export function DiscoveryPage() {
  const { pathname } = useLocation()
  const [privateView, setPrivateView] = useState(false)
  const togglePrivacy = () => setPrivateView((prev) => !prev)
  return pathname.startsWith("/app/search") ? (
    <SearchPage privateView={privateView} onTogglePrivacy={togglePrivacy} />
  ) : (
    <AnalyticsPage
      reports={pathname.startsWith("/app/reports")}
      privateView={privateView}
      onTogglePrivacy={togglePrivacy}
    />
  )
}
