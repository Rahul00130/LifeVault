import { useState } from "react"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { Link, useSearchParams } from "react-router"
import { ScanText } from "lucide-react"
import { AuthError, read, write } from "@/services/auth"
import { SourcePreview, type Evidence, type SourceBox } from "./source-preview"
import "@/styles/vault.css"

interface Job {
  id: string
  status: string
  stage: string | null
  attempts: number
  pages_done: number
  pages_total: number | null
  error: string | null
  queued_at: string
  started_at?: string | null
  completed_at?: string | null
  retry_at?: string | null
  review_status: string | null
}

interface Extraction {
  classification: string
  alternatives: { type: string; confidence: string }[]
  warnings: { field: string; code: string }[]
  line_items?: {
    page: number
    evidence: string
    values: Record<string, string>
    warnings: string[]
  }[]
  fields: Record<
    string,
    {
      value: string
      normalized: string | null
      page: number
      evidence: string
      source_box?: SourceBox | null
      confidence: string
      validation: string
    }
  >
}

interface Detail extends Job {
  document_id: string
  version_id: string
  mime: string
  pages?: {
    sensitive?: { kind: string; count: number }[]
    number: number
    text: string
    method: string
    confidence: number | null
    quality: string | null
    warnings?: string[]
  }[]
  extraction?: Extraction
  review?: {
    classification: string
    fields: Record<string, { corrected: string }>
    decision: string
    line_items?: Record<
      string,
      { values: Record<string, string>; warnings: string[] }
    >
  }
}

const root = "/vault/ocr"
const active = (job?: Job) =>
  !!job && ["queued", "running", "retry"].includes(job.status)
const label = (name: string) => name.replaceAll("_", " ")
const failure = (error: unknown) =>
  error instanceof AuthError
    ? label(error.code)
    : "OCR request failed. Try again."
const categories = [
  "purchase_invoice",
  "shopping_bill",
  "warranty",
  "insurance",
  "electricity",
  "water",
  "internet",
  "mobile",
  "subscription",
  "service_invoice",
  "medical",
  "certificate",
  "identity",
  "bank_statement",
  "tax_invoice",
  "unknown",
]

function Source({ job, evidence }: { job: Detail; evidence: Evidence | null }) {
  return (
    <section className="vault-pane">
      <h2>Source and recognized text</h2>
      {job.document_id && (
        <Link to={`/app/vault/documents/${job.document_id}`}>
          Open original in vault
        </Link>
      )}
      {job.document_id && (
        <SourcePreview
          key={job.id}
          documentId={job.document_id}
          versionId={job.version_id}
          pages={job.pages?.length ?? 1}
          evidence={evidence}
        />
      )}
      {job.pages?.map((page) => (
        <details key={page.number}>
          <summary>
            Page {page.number} ? {page.method}
            {page.confidence === null
              ? ""
              : ` ? Engine score ${page.confidence}/100`}
          </summary>
          {page.quality === "low" && <p>Image quality is low.</p>}
          {page.warnings?.map((warning) => (
            <p key={warning}>Review needed: {label(warning)}</p>
          ))}
          {page.sensitive?.length ? <p>Review possible sensitive information on this page · {page.sensitive
            .map(match => match.kind + " (" + match.count + ")").join(", ")}</p> : null}
          <pre className="vault-ocr-text">{page.text}</pre>
        </details>
      ))}
    </section>
  )
}

function Review({
  job,
  extraction,
  submit,
  busy,
  showEvidence,
}: {
  job: Detail
  extraction: Extraction
  submit: (data: unknown) => void
  busy: boolean
  showEvidence: (evidence: Evidence) => void
}) {
  const editable = job.status === "awaiting_review"
  const [confidence, setConfidence] = useState("all")
  return (
    <form
      className="vault-pane lv-form"
      onSubmit={(event) => {
        event.preventDefault()
        const data = new FormData(event.currentTarget)
        const fields = Object.fromEntries(
          Object.entries(extraction.fields).flatMap(([key, field]) => {
            const value = String(data.get(key) ?? "").trim()
            return value &&
              (value !== field.value || data.get(`confirm-${key}`))
              ? [[key, value]]
              : []
          }),
        )
        const decision =
          (event.nativeEvent as SubmitEvent).submitter?.getAttribute("value") ??
          "verified"
        const line_items = Object.fromEntries(
          (extraction.line_items ?? []).flatMap((item, index) => {
            const edits = Object.fromEntries(
              Object.entries(item.values).flatMap(([key, original]) => {
                const value = String(
                  data.get(`item-${index}-${key}`) ?? "",
                ).trim()
                return value &&
                  (value !== original || data.get(`confirm-item-${index}`))
                  ? [[key, value]]
                  : []
              }),
            )
            return Object.keys(edits).length ? [[index, edits]] : []
          }),
        )
        submit({
          decision,
          classification: data.get("classification"),
          fields,
          line_items,
        })
      }}
    >
      <h2>Review suggested fields</h2>
      <label>
        Field confidence
        <select
          value={confidence}
          onChange={(event) => setConfidence(event.target.value)}
        >
          <option value="all">All fields</option>
          <option value="high">High confidence</option>
          <option value="medium">Medium confidence</option>
          <option value="low">Low confidence</option>
        </select>
      </label>
      <label>
        Document type
        <select
          name="classification"
          disabled={!editable || busy}
          defaultValue={job.review?.classification ?? extraction.classification}
        >
          {categories.map((category) => (
            <option key={category} value={category}>
              {label(category)}
            </option>
          ))}
        </select>
      </label>
      {extraction.alternatives.length > 0 && (
        <p>
          Suggestions ?{" "}
          {extraction.alternatives
            .map((item) => `${label(item.type)} (${item.confidence})`)
            .join(", ")}
        </p>
      )}
      {extraction.warnings.length > 0 && (
        <ul aria-label="Validation warnings">
          {extraction.warnings.map((warning) => (
            <li key={warning.field + warning.code}>
              {label(warning.field)} ? {label(warning.code)}
            </li>
          ))}
        </ul>
      )}
      {Object.entries(extraction.fields).map(([key, field]) => (
        <fieldset
          className="vault-ocr-field"
          data-confidence={field.confidence}
          hidden={confidence !== "all" && confidence !== field.confidence}
          key={key}
        >
          <legend>
            {label(key)} ? {field.confidence} confidence
          </legend>
          <label>
            Value
            <input
              name={key}
              maxLength={240}
              disabled={!editable || busy}
              defaultValue={job.review?.fields[key]?.corrected ?? field.value}
            />
          </label>
          <small>
            Page {field.page} ? {field.evidence}
          </small>
          <button
            type="button"
            className="lv-secondary"
            onClick={() =>
              showEvidence({
                page: field.page,
                text: field.evidence,
                box: field.source_box,
              })
            }
          >
            Show source
          </button>
          {field.normalized !== null && (
            <small>Normalized value ? {field.normalized}</small>
          )}
          {editable && (
            <label className="vault-ocr-confirm">
              <input type="checkbox" name={`confirm-${key}`} /> Confirm value
            </label>
          )}
        </fieldset>
      ))}
      {!!extraction.line_items?.length && (
        <section>
          <h3>Invoice line items</h3>
          {extraction.line_items.map((item, row) => {
            const reviewed = job.review?.line_items?.[String(row)]
            return (
              <fieldset className="vault-ocr-field" key={row}>
                <legend>
                  Item {row + 1} · Page {item.page}
                </legend>
                {Object.entries(item.values).map(([key, original]) => (
                  <label key={key}>
                    {label(key)}
                    <input
                      name={`item-${row}-${key}`}
                      maxLength={240}
                      required
                      disabled={!editable || busy}
                      defaultValue={reviewed?.values[key] ?? original}
                    />
                  </label>
                ))}
                {(reviewed?.warnings ?? item.warnings).map((warning) => (
                  <p key={warning}>{label(warning)}</p>
                ))}
                <button
                  type="button"
                  className="lv-secondary"
                  onClick={() =>
                    showEvidence({ page: item.page, text: item.evidence })
                  }
                >
                  Show row source
                </button>
                {editable && (
                  <label className="vault-ocr-confirm">
                    <input type="checkbox" name={`confirm-item-${row}`} />{" "}
                    Confirm this row
                  </label>
                )}
              </fieldset>
            )
          })}
        </section>
      )}
      {editable ? (
        <div className="vault-row">
          <button
            type="submit"
            className="lv-primary"
            value="verified"
            disabled={busy}
          >
            Approve review
          </button>
          <button
            type="submit"
            className="lv-secondary"
            value="rejected"
            disabled={busy}
          >
            Reject result
          </button>
        </div>
      ) : (
        <p>Review {job.review_status}</p>
      )}
    </form>
  )
}

export function OcrPage() {
  const [params, setParams] = useSearchParams()
  const version = params.get("version")
  const selected = params.get("job")
  const [language, setLanguage] = useState("eng")
  const [offset, setOffset] = useState(0)
  const [source, setSource] = useState<(Evidence & { job: string }) | null>(
    null,
  )
  const cache = useQueryClient()
  const providers = useQuery({
    queryKey: ["private", "ocr", "providers"],
    queryFn: ({ signal }) =>
      read<{ languages: string[]; tesseract: boolean; max_pages: number }>(
        root + "/providers",
        signal,
      ),
  })
  const queue = useQuery({
    queryKey: ["private", "ocr", "queue", version, offset],
    queryFn: ({ signal }) =>
      read<Job[]>(
        root +
          "/jobs?" +
          new URLSearchParams({
            ...(version ? { version_id: version } : {}),
            offset: String(offset),
          }),
        signal,
      ),
    refetchInterval: (query) => (query.state.data?.some(active) ? 2500 : false),
  })
  const statistics = useQuery({
    queryKey: ["private", "ocr", "stats"],
    queryFn: ({ signal }) =>
      read<Record<string, number>>(root + "/stats", signal),
    refetchInterval: (query) => {
      const counts = query.state.data
      return counts &&
        (counts.queued ?? 0) + (counts.running ?? 0) + (counts.retry ?? 0) > 0
        ? 3000
        : false
    },
  })
  const detail = useQuery({
    queryKey: ["private", "ocr", "job", selected],
    gcTime: 0,
    queryFn: ({ signal }) =>
      read<Detail>(
        root + "/jobs/" + encodeURIComponent(selected ?? ""),
        signal,
      ),
    enabled: !!selected,
    refetchInterval: (query) => (active(query.state.data) ? 2000 : false),
  })
  function select(id: string) {
    setParams({ ...(version ? { version } : {}), job: id })
  }
  const action = useMutation({
    mutationFn: ({ path, data }: { path: string; data?: unknown }) =>
      write<Job>(root + path, data, { authenticated: true }),
    onSuccess: async (job) => {
      select(job.id)
      await cache.invalidateQueries({ queryKey: ["private", "ocr"] })
    },
  })
  const job = detail.data
  const history = useQuery({
    queryKey: ["private", "ocr", "history", selected],
    gcTime: 0,
    enabled: Boolean(job?.review),
    queryFn: ({ signal }) =>
      read<(NonNullable<Detail["review"]> & { at: string })[]>(
        root + "/jobs/" + encodeURIComponent(selected ?? "") + "/corrections",
        signal,
      ),
  })
  const languages = providers.data?.languages ?? []
  return (
    <main className="vault-page">
      <header className="vault-row">
        <h1>
          <ScanText aria-hidden="true" /> Document understanding
        </h1>
        {version && (
          <Link className="lv-secondary" to="/app/ocr">
            All OCR jobs
          </Link>
        )}
      </header>
      <section className="vault-pane">
        {providers.isPending && (
          <p role="status">Checking local recognition providers?</p>
        )}
        {providers.error && (
          <p role="alert">
            {failure(providers.error)}{" "}
            <button
              className="lv-secondary"
              onClick={() => void providers.refetch()}
            >
              Retry
            </button>
          </p>
        )}
        {providers.data && (
          <p>
            Native PDF text ? Up to {providers.data.max_pages} pages.{" "}
            {providers.data.tesseract
              ? `Image recognition ? ${languages.join(", ")}`
              : "Image recognition is unavailable."}
          </p>
        )}
        {version ? (
          <form
            className="vault-row"
            onSubmit={(event) => {
              event.preventDefault()
              action.mutate({
                path: "/jobs",
                data: { version_id: version, language },
              })
            }}
          >
            <label>
              OCR language{" "}
              <select
                value={language}
                onChange={(event) => setLanguage(event.target.value)}
              >
                <option value="eng">English</option>
                {languages.includes("hin") && (
                  <option value="hin">Hindi</option>
                )}
                {languages.includes("eng") && languages.includes("hin") && (
                  <option value="eng+hin">English and Hindi</option>
                )}
              </select>
            </label>
            <button
              type="submit"
              className="lv-primary"
              disabled={action.isPending || !providers.data}
            >
              Queue recognition
            </button>
          </form>
        ) : (
          <p>
            Start recognition from a <Link to="/app/vault">vault document</Link>
            .
          </p>
        )}
        {action.error && <p role="alert">{failure(action.error)}</p>}
      </section>
      <section className="vault-pane">
        <h2>Recognition queue</h2>
        {statistics.data && (
          <p>
            {Object.entries(statistics.data).length
              ? Object.entries(statistics.data)
                  .map(([status, count]) => `${label(status)}: ${count}`)
                  .join(" · ")
              : "No jobs in this workspace."}
          </p>
        )}
        {queue.isPending && <p role="status">Loading jobs?</p>}
        {queue.error && (
          <p role="alert">
            {failure(queue.error)}{" "}
            <button
              className="lv-secondary"
              onClick={() => void queue.refetch()}
            >
              Retry
            </button>
          </p>
        )}
        {queue.data?.length === 0 && <p>No recognition jobs yet.</p>}
        {queue.data?.map((item) => (
          <button
            className="lv-secondary"
            type="button"
            key={item.id}
            aria-pressed={selected === item.id}
            onClick={() => select(item.id)}
          >
            {new Date(item.queued_at).toLocaleString()} ?{" "}
            {label(item.stage ?? item.status)}
          </button>
        ))}
        {(offset > 0 || queue.data?.length === 40) && (
          <div className="vault-row">
            <button
              className="lv-secondary"
              disabled={offset === 0}
              onClick={() => setOffset(offset - 40)}
            >
              Previous jobs
            </button>
            <button
              className="lv-secondary"
              disabled={offset >= 1000 || queue.data?.length !== 40}
              onClick={() => setOffset(offset + 40)}
            >
              More jobs
            </button>
          </div>
        )}
      </section>
      {selected && detail.isPending && (
        <p role="status">Loading selected job?</p>
      )}
      {detail.error && (
        <p role="alert">
          {failure(detail.error)}{" "}
          <button
            className="lv-secondary"
            onClick={() => void detail.refetch()}
          >
            Retry
          </button>
        </p>
      )}
      {job && (
        <section className="vault-pane">
          <h2>Job status</h2>
          <dl>
            <dt>Queued</dt>
            <dd>{new Date(job.queued_at).toLocaleString()}</dd>
            {job.started_at && (
              <>
                <dt>Started</dt>
                <dd>{new Date(job.started_at).toLocaleString()}</dd>
              </>
            )}
            {job.completed_at && (
              <>
                <dt>Finished</dt>
                <dd>{new Date(job.completed_at).toLocaleString()}</dd>
              </>
            )}
            {job.retry_at && (
              <>
                <dt>Retry scheduled</dt>
                <dd>{new Date(job.retry_at).toLocaleString()}</dd>
              </>
            )}
          </dl>
          <p role="status">
            {label(job.stage ?? job.status)}
            {job.pages_total !== null &&
              ` ? ${job.pages_done} of ${job.pages_total} pages`}{" "}
            ? Attempts {job.attempts}
          </p>
          {job.error && <p role="alert">{label(job.error)}</p>}
          {active(job) && (
            <button
              className="lv-secondary"
              disabled={action.isPending}
              onClick={() => action.mutate({ path: `/jobs/${job.id}/cancel` })}
            >
              Cancel
            </button>
          )}
          {["failed", "cancelled", "retry"].includes(job.status) &&
            job.attempts < 3 && (
              <button
                className="lv-secondary"
                disabled={action.isPending}
                onClick={() => action.mutate({ path: `/jobs/${job.id}/retry` })}
              >
                Retry recognition
              </button>
            )}
        </section>
      )}
      {job?.extraction && (
        <div className="vault-detail-layout">
          <Source job={job} evidence={source?.job === job.id ? source : null} />
          <Review
            key={job.id + job.status}
            job={job}
            extraction={job.extraction}
            busy={action.isPending}
            showEvidence={(evidence) => setSource({ ...evidence, job: job.id })}
            submit={(data) =>
              action.mutate({ path: `/jobs/${job.id}/review`, data })
            }
          />
        </div>
      )}
      {job && ["completed", "failed", "cancelled"].includes(job.status) && (
        <button
          className="lv-secondary"
          disabled={action.isPending}
          onClick={() =>
            action.mutate({
              path:
                "/jobs/" +
                job.id +
                "/reprocess?language=" +
                encodeURIComponent(language),
            })
          }
        >
          Reprocess this version
        </button>
      )}
      {job?.review && (
        <section className="vault-pane">
          <h2>Correction history</h2>
          {job.review_status === "verified" &&
            [
              "purchase_invoice",
              "tax_invoice",
              "shopping_bill",
              "warranty",
            ].includes(job.review?.classification ?? "") && (
              <Link
                className="lv-secondary"
                to={`/app/assets/new?ocr=${job.id}`}
              >
                Register asset from confirmed result
              </Link>
            )}
          {job.review_status === "verified" &&
            [
              "purchase_invoice",
              "tax_invoice",
              "shopping_bill",
              "service_invoice",
              "medical",
              "subscription",
            ].includes(job.review?.classification ?? "") && (
              <Link className="lv-secondary" to={`/app/expenses?ocr=${job.id}`}>
                Review an expense from confirmed OCR
              </Link>
            )}
          {history.isPending && <p role="status">Loading review history…</p>}
          {history.error && <p role="alert">{failure(history.error)}</p>}
          {history.data?.map((entry) => (
            <details key={entry.at}>
              <summary>
                {new Date(entry.at).toLocaleString()} · {entry.decision} ·{" "}
                {label(entry.classification)}
              </summary>
              <ul>
                {Object.entries(entry.fields).map(([key, value]) => (
                  <li key={key}>
                    {label(key)} · {value.corrected}
                  </li>
                ))}
              </ul>
            </details>
          ))}
        </section>
      )}
    </main>
  )
}
