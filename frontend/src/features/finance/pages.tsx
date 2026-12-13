import { SourceReminderLink } from "@/features/reminders/source-link"
import { useState, type FormEvent } from "react"
import { useQuery, useQueryClient } from "@tanstack/react-query"
import { Link, useParams, useSearchParams } from "react-router"
import { read, write } from "@/services/auth"
import {
  type Catalog,
  type Entry,
  type Field,
  type Kind,
  kinds,
  recordFields,
  payment,
  adjustment,
  renewal,
  recurrence,
  ocr,
} from "./forms"
import "./finance.css"
import { SubscriptionInsights } from "./subscription-insights"

const api = "/finance"
const url = (kind: Kind, id?: string) => "/app/" + kind + (id ? "/" + id : "")
const text = (value: unknown) =>
  typeof value === "string" || typeof value === "number" ? String(value) : ""
const heading = (entry: Entry) =>
  text(entry.title) || text(entry.provider) || text(entry.kind) || "Record"
const controls = "finance-controls"

function Editor({
  fields,
  catalog,
  entry,
  label,
  save,
}: {
  fields: Field[]
  catalog: Catalog
  entry?: Record<string, unknown>
  label: string
  save: (data: Record<string, unknown>) => Promise<void>
}) {
  const [busy, setBusy] = useState(false)
  const [result, setResult] = useState("")
  const [request, setRequest] = useState(() => crypto.randomUUID())
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (busy) return
    const values = new FormData(event.currentTarget)
    const body: Record<string, unknown> = { request_id: request }
    fields.forEach(({ key, type }) => {
      const value = values.get(key)
      if (type === "checkbox") body[key] = value === "on"
      else if (
        type === "thresholds" &&
        typeof value === "string" &&
        value.trim()
      )
        body[key] = value.split(",").map((item) => Number(item.trim()))
      else if (value !== "" && value !== null)
        body[key] = type === "number" ? Number(value) : value
    })
    if (body.document_id) {
      body.document = { document_id: body.document_id }
      delete body.document_id
    }
    setBusy(true)
    setResult("")
    try {
      await save(body)
      setRequest(crypto.randomUUID())
      setResult("Saved.")
    } catch (error) {
      setResult(
        error instanceof Error
          ? error.message.replace(/^finance_/, "").replaceAll("_", " ")
          : "Request failed",
      )
    } finally {
      setBusy(false)
    }
  }
  return (
    <form className={controls} onSubmit={(event) => void submit(event)}>
      {fields.map(({ key, label, type, options, catalog: name, required }) => {
        const list = name
          ? catalog[name]?.map((item) => ({ id: item.id, label: item.label }))
          : options?.map((id) => ({ id, label: id.replaceAll("_", " ") }))
        const current =
          key === "status"
            ? (entry?.stored_status ?? entry?.status)
            : entry?.[key]
        return (
          <label key={key}>
            {label}
            {list ? (
              <select
                name={key}
                required={required}
                defaultValue={text(current)}
              >
                <option value="">Select</option>
                {list.map(({ id, label }) => (
                  <option key={id} value={id}>
                    {label}
                  </option>
                ))}
              </select>
            ) : (
              <input
                name={key}
                required={required}
                type={
                  type === "money" || type === "thresholds"
                    ? "text"
                    : (type ?? "text")
                }
                inputMode={type === "money" ? "decimal" : undefined}
                pattern={
                  type === "money"
                    ? "[0-9]+([.][0-9]{1,4})?"
                    : key === "currency"
                      ? "[A-Z]{3}"
                      : undefined
                }
                defaultValue={
                  type === "checkbox"
                    ? undefined
                    : type === "thresholds" && Array.isArray(current)
                      ? current.join(", ")
                      : text(current)
                }
                defaultChecked={
                  type === "checkbox" ? current === true : undefined
                }
              />
            )}
          </label>
        )
      })}
      <button type="submit" disabled={busy}>
        {busy ? "Working?" : label}
      </button>
      {result && <p role="status">{result}</p>}
    </form>
  )
}

function QueryState({
  pending,
  error,
  retry,
}: {
  pending: boolean
  error: unknown
  retry: () => void
}) {
  if (pending) return <p role="status">Loading your records?</p>
  return error ? (
    <p role="alert">
      Could not load finance data. <button onClick={retry}>Retry</button>
    </p>
  ) : null
}

const navigation = {
  ...kinds,
  deadlines: "Deadlines",
  finance: "Overview",
  calendar: "Calendar",
  "finance/analytics": "Analytics",
}
function Nav() {
  return (
    <nav className="finance-nav" aria-label="Finance">
      {Object.entries(navigation).map(([path, label]) => (
        <Link key={path} to={"/app/" + path}>
          {label}
        </Link>
      ))}
    </nav>
  )
}

export function Workspace({ kind }: { kind: Kind }) {
  const { id } = useParams()
  const cache = useQueryClient()
  const [search, setSearch] = useState("")
  const [currency, setCurrency] = useState("")
  const [sort, setSort] = useState("newest")
  const [archived, setArchived] = useState(false)
  const [parameters] = useSearchParams()
  const ocrKinds: Partial<Record<Kind, string>> = {
    bills: "bill",
    insurance: "insurance",
    expenses: "expense",
    subscriptions: "subscription",
  }
  const ocrKind = ocrKinds[kind]
  const [offset, setOffset] = useState(0)
  const [jobId, setJobId] = useState("")
  const [draft, setDraft] = useState<Record<string, unknown>>()
  const [duplicates, setDuplicates] = useState<{
    exact: string[]
    possible: string[]
    truncated: boolean
  }>()
  const catalog = useQuery({
    queryKey: ["private", "finance", "catalog"],
    queryFn: ({ signal }) => read<Catalog>(api + "/catalog", signal),
  })
  const list = useQuery({
    queryKey: [
      "private",
      "finance",
      kind,
      search,
      offset,
      currency,
      sort,
      archived,
    ],
    enabled: !id,
    queryFn: ({ signal }) =>
      read<{ items: Entry[]; total: number; truncated: boolean }>(
        api +
          "/" +
          kind +
          "?" +
          new URLSearchParams({
            search,
            currency: currency.length === 3 ? currency : "",
            sort,
            archived: String(archived),
            offset: String(offset),
          }),
        signal,
      ),
  })
  const item = useQuery({
    queryKey: ["private", "finance", kind, id],
    enabled: !!id,
    queryFn: ({ signal }) => read<Entry>(api + "/" + kind + "/" + id, signal),
  })
  const base = api + "/" + kind + (id ? "/" + id : "")
  const update = () =>
    cache.invalidateQueries({ queryKey: ["private", "finance"] })
  async function action(
    path: string,
    data: Record<string, unknown>,
    method: "POST" | "PUT" = "POST",
  ) {
    await write(base + path, data, { method, authenticated: true })
    await update()
  }
  const refs = catalog.data ?? {}
  const entry = item.data
  const document = entry?.document as
    { document_id?: string; available?: boolean } | undefined
  const history = (key: string) =>
    Array.isArray(entry?.[key]) ? (entry[key] as Entry[]) : []
  return (
    <section className="finance-page">
      <header>
        <h1>{id && entry ? heading(entry) : kinds[kind]}</h1>
        <Nav />
      </header>
      <QueryState
        pending={catalog.isPending}
        error={catalog.error}
        retry={() => void catalog.refetch()}
      />
      {id ? (
        <>
          <QueryState
            pending={item.isPending}
            error={item.error}
            retry={() => void item.refetch()}
          />
          {entry && (
            <div className="finance-card">
              <h2>Record details</h2>
              <SourceReminderLink type={kind} id={entry.id} />
              {document?.document_id &&
                (document.available ? (
                  <p>
                    <Link to={"/app/vault/documents/" + document.document_id}>
                      Open linked vault document
                    </Link>
                  </p>
                ) : (
                  <p>Linked vault document is unavailable.</p>
                ))}
              {kind === "claims" && typeof entry.policy_id === "string" && (
                <p>
                  <Link to={"/app/insurance/" + entry.policy_id}>
                    Open policy
                  </Link>
                </p>
              )}
              {kind === "insurance" && (
                <p>
                  <Link to={"/app/insurance/claims?policy=" + entry.id}>
                    Open insurance claims
                  </Link>
                </p>
              )}
              <p>
                {[entry.status, entry.currency, entry.amount ?? entry.premium]
                  .map(text)
                  .filter(Boolean)
                  .join(" ? ")}
              </p>
              {entry.outstanding !== undefined && (
                <p>
                  Outstanding {text(entry.outstanding)} ? Paid{" "}
                  {text(entry.paid)} ? Overpayment {text(entry.overpayment)}
                </p>
              )}
              {entry.archived ? (
                <p>Archived record</p>
              ) : (
                <details>
                  <summary>Edit record</summary>
                  <Editor
                    key={entry.revision}
                    fields={recordFields[kind]}
                    catalog={refs}
                    entry={entry}
                    label="Save changes"
                    save={(body) =>
                      action("", { ...body, revision: entry.revision }, "PUT")
                    }
                  />
                </details>
              )}
              {!entry.archived && (
                <>
                  <details>
                    <summary>Archive record</summary>
                    <Editor
                      fields={[]}
                      catalog={refs}
                      label="Confirm archive"
                      save={() =>
                        action("/archive", { revision: entry.revision })
                      }
                    />
                  </details>
                  {(kind === "bills" || kind === "subscriptions") && (
                    <details>
                      <summary>Record payment</summary>
                      <p>Record a payment that already happened.</p>
                      <Editor
                        fields={payment.filter(
                          (field) =>
                            kind === "subscriptions" ||
                            field.key !== "occurrence_on",
                        )}
                        catalog={refs}
                        label="Save payment"
                        entry={{ currency: entry.currency }}
                        save={(body) => action("/payments", body)}
                      />
                    </details>
                  )}
                  {kind === "bills" && !!entry.cadence && (
                    <details>
                      <summary>Manage recurrence</summary>
                      <Editor
                        fields={recurrence}
                        catalog={refs}
                        label="Apply recurrence change"
                        save={(body) => {
                          const { action: mode, due_on, amount } = body
                          return action("/recurrence", {
                            action: mode,
                            due_on,
                            amount,
                            revision: entry.revision,
                          })
                        }}
                      />
                    </details>
                  )}
                  {kind === "expenses" && entry.kind === "expense" && (
                    <details>
                      <summary>Record refund or reimbursement</summary>
                      <Editor
                        fields={adjustment}
                        catalog={refs}
                        label="Save adjustment"
                        save={(body) => action("/adjustments", body)}
                      />
                    </details>
                  )}
                  {kind === "insurance" && (
                    <details>
                      <summary>Record renewal</summary>
                      <Editor
                        fields={renewal}
                        catalog={refs}
                        label="Save renewal"
                        entry={{ currency: entry.currency }}
                        save={(body) => action("/renewals", body)}
                      />
                    </details>
                  )}
                </>
              )}
              {history("payments").map((row) => (
                <details key={row.id}>
                  <summary>
                    Payment ? {text(row.paid_on)} ? {text(row.amount)}{" "}
                    {text(row.currency)} ? {text(row.status)}
                  </summary>
                  {row.status === "completed" && (
                    <Editor
                      fields={[]}
                      catalog={refs}
                      label="Confirm void"
                      save={() => action("/payments/" + row.id + "/void", {})}
                    />
                  )}
                </details>
              ))}
              {history("renewals").map((row) => (
                <details key={row.id}>
                  <summary>
                    Renewal ? {text(row.starts_on)} ? {text(row.status)}
                  </summary>
                  {row.status === "renewed" && (
                    <Editor
                      fields={payment.filter(
                        (field) =>
                          !["asset_id", "service_id", "occurrence_on"].includes(
                            field.key,
                          ),
                      )}
                      catalog={refs}
                      label="Save confirmed premium payment"
                      entry={{ amount: row.premium, currency: row.currency }}
                      save={(body) =>
                        action("/renewals/" + row.id + "/payment", body)
                      }
                    />
                  )}
                </details>
              ))}
            </div>
          )}
        </>
      ) : (
        <>
          {kind === "subscriptions" && <SubscriptionInsights />}
          <div className="finance-card">
            <h2>Records</h2>
            <label>
              Find records{" "}
              <input
                type="search"
                value={search}
                onChange={(e) => {
                  setOffset(0)
                  setSearch(e.target.value)
                }}
              />
            </label>
            <div className={controls}>
              <label>
                Currency filter
                <input
                  pattern="[A-Z]{3}"
                  value={currency}
                  maxLength={3}
                  onChange={(e) => {
                    setOffset(0)
                    setCurrency(
                      e.target.value.toUpperCase().replace(/[^A-Z]/g, ""),
                    )
                  }}
                />
              </label>
              <label>
                Sort
                <select
                  value={sort}
                  onChange={(e) => {
                    setOffset(0)
                    setSort(e.target.value)
                  }}
                >
                  <option value="newest">Newest</option>
                  <option value="oldest">Oldest</option>
                  <option value="title">Title</option>
                </select>
              </label>
              <label>
                <input
                  type="checkbox"
                  checked={archived}
                  onChange={(e) => {
                    setOffset(0)
                    setArchived(e.target.checked)
                  }}
                />{" "}
                Include archived records
              </label>
            </div>
            <QueryState
              pending={list.isPending}
              error={list.error}
              retry={() => void list.refetch()}
            />
            {list.data && (
              <>
                {list.data.items.length ? (
                  <ul>
                    {list.data.items.map((row) => (
                      <li key={row.id}>
                        <Link to={url(kind, row.id)}>{heading(row)}</Link>
                        <span>
                          {[row.status, row.currency, row.amount ?? row.premium]
                            .map(text)
                            .filter(Boolean)
                            .join(" ? ")}
                        </span>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p>No matching records.</p>
                )}
                {offset > 0 && (
                  <button onClick={() => setOffset(offset - 24)}>
                    Previous
                  </button>
                )}
                {offset + 24 < list.data.total && (
                  <button onClick={() => setOffset(offset + 24)}>Next</button>
                )}
                {list.data.truncated && (
                  <p>Showing results from the latest 250 records.</p>
                )}
              </>
            )}
          </div>
          <div className="finance-card">
            <h2>Add record</h2>
            {kind === "expenses" && (
              <details>
                <summary>Check for possible duplicate expenses</summary>
                <Editor
                  fields={[
                    {
                      key: "amount",
                      label: "Amount",
                      type: "money",
                      required: true,
                    },
                    { key: "currency", label: "Currency code", required: true },
                    {
                      key: "occurred_on",
                      label: "Expense date",
                      type: "date",
                      required: true,
                    },
                    { key: "provider", label: "Provider" },
                    { key: "reference", label: "Reference" },
                  ]}
                  catalog={refs}
                  label="Check duplicates"
                  save={async (body) => {
                    setDuplicates(
                      await write(
                        api + "/matches",
                        {
                          amount: body.amount,
                          currency: body.currency,
                          occurred_on: body.occurred_on,
                          provider: body.provider,
                          reference: body.reference,
                        },
                        { authenticated: true },
                      ),
                    )
                  }}
                />
                {duplicates && (
                  <div role="status">
                    <p>
                      {duplicates.exact.length + duplicates.possible.length
                        ? "Review matching records before saving."
                        : "No matches found."}
                    </p>
                    {[
                      ...duplicates.exact.map((id) => ({
                        id,
                        label: "Exact match",
                      })),
                      ...duplicates.possible.map((id) => ({
                        id,
                        label: "Possible match",
                      })),
                    ].map(({ id, label }) => (
                      <p key={id}>
                        <Link to={url("expenses", id)}>
                          {label} · {id.slice(0, 8)}
                        </Link>
                      </p>
                    ))}
                    {duplicates.truncated && (
                      <p>Match check used the latest 100 candidates.</p>
                    )}
                  </div>
                )}
              </details>
            )}
            {ocrKind && (
              <details>
                <summary>Review verified OCR draft</summary>
                <Editor
                  fields={ocr.filter((field) => field.key === "job_id")}
                  catalog={refs}
                  entry={{ job_id: parameters.get("ocr") }}
                  label="Load draft"
                  save={async (body) => {
                    const response = await write<{
                      fields: Record<string, unknown>
                      document: { document_id: string }
                    }>(
                      api + "/ocr-draft",
                      { job_id: body.job_id, kind: ocrKind },
                      { authenticated: true },
                    )
                    setDraft({
                      ...response.fields,
                      document_id: response.document.document_id,
                    })
                    setJobId(text(body.job_id))
                  }}
                />
                {jobId && <p>Review the suggestions below before saving.</p>}
              </details>
            )}
            {catalog.data && (
              <Editor
                key={jobId}
                fields={recordFields[kind]}
                catalog={refs}
                entry={
                  draft ??
                  (kind === "claims"
                    ? { policy_id: parameters.get("policy") }
                    : undefined)
                }
                label="Create record"
                save={(body) =>
                  action(
                    jobId ? "?job_id=" + encodeURIComponent(jobId) : "",
                    body,
                  )
                }
              />
            )}
          </div>
        </>
      )}
    </section>
  )
}

export { Editor, Nav, QueryState }
