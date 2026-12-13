import { useQuery, useQueryClient } from "@tanstack/react-query"
import { Link, useNavigate, useParams } from "react-router"
import { read, write } from "@/services/auth"
import { Editor, Nav, QueryState } from "./pages"
import type { Entry, Field } from "./forms"

const fields: Field[] = [
  { key: "title", label: "Title", required: true },
  { key: "notes", label: "Description" },
  { key: "due_on", label: "Due on", type: "date", required: true },
  { key: "amount", label: "Amount", type: "money" },
  { key: "currency", label: "Currency code" },
  { key: "category", label: "Category" },
  { key: "priority", label: "Priority", options: ["low", "normal", "high"] },
  {
    key: "status",
    label: "Status",
    options: ["active", "completed", "cancelled"],
  },
  {
    key: "cadence",
    label: "Recurrence",
    options: ["weekly", "monthly", "yearly"],
  },
  {
    key: "record_kind",
    label: "Linked finance kind",
    options: [
      "bills",
      "subscriptions",
      "insurance",
      "expenses",
      "budgets",
      "claims",
    ],
  },
  { key: "record_id", label: "Linked finance record ID" },
  { key: "asset_id", label: "Linked asset ID" },
  { key: "document_id", label: "Verified vault document ID" },
]
const base = "/finance/deadlines"

export function DeadlinePage() {
  const { id } = useParams()
  const cache = useQueryClient()
  const navigate = useNavigate()
  const detail = useQuery({
    queryKey: ["private", "finance", "deadlines", id],
    enabled: !!id,
    queryFn: ({ signal }) => read<Entry>(base + "/" + id, signal),
  })
  const list = useQuery({
    queryKey: ["private", "finance", "deadlines"],
    enabled: !id,
    queryFn: ({ signal }) =>
      read<{ items: Entry[]; truncated: boolean }>(base, signal),
  })
  const active = id ? detail : list
  const record = detail.data
  const document = record?.document as
    { document_id?: string; available?: boolean } | undefined
  const invalidate = () =>
    cache.invalidateQueries({ queryKey: ["private", "finance"] })
  const entries = list.data?.items
  return (
    <section className="finance-page">
      <header>
        <h1>Financial deadlines</h1>
        <Nav />
      </header>
      <QueryState
        pending={active.isPending}
        error={active.error}
        retry={() => void active.refetch()}
      />
      {!id && entries && (
        <div className="finance-card">
          <h2>Saved deadlines</h2>
          {entries.length ? (
            <ul>
              {entries.map((item) => (
                <li key={item.id}>
                  <Link to={"/app/deadlines/" + item.id}>
                    {String(item.title)}
                  </Link>
                  <span>
                    {String(item.due_on)} ? {String(item.status)}
                  </span>
                </li>
              ))}
            </ul>
          ) : (
            <p>No deadlines yet.</p>
          )}
          {list.data?.truncated && (
            <p>Only the first 250 deadlines are shown.</p>
          )}
        </div>
      )}
      {(!id || record) && (
        <div className="finance-card">
          <h2>{record ? String(record.title) : "Add deadline"}</h2>
          {document?.available && (
            <Link to={"/app/vault/documents/" + document.document_id}>
              Open linked vault document
            </Link>
          )}
          <Editor
            key={record?.revision ?? 0}
            fields={fields}
            catalog={{}}
            entry={
              record
                ? { ...record, document_id: document?.document_id }
                : undefined
            }
            label={record ? "Save changes" : "Create deadline"}
            save={async (body) => {
              const saved = await write<Entry>(
                base + (id ? "/" + id : ""),
                { ...body, revision: record?.revision },
                { method: id ? "PUT" : "POST", authenticated: true },
              )
              await invalidate()
              if (!id) void navigate("/app/deadlines/" + saved.id)
            }}
          />
          {record && (
            <details>
              <summary>Remove deadline</summary>
              <p>
                Removal preserves its history and clears the calendar entry.
              </p>
              <Editor
                fields={[]}
                catalog={{}}
                label="Confirm removal"
                save={async () => {
                  await write(
                    base + "/" + record.id + "?revision=" + record.revision,
                    undefined,
                    { method: "DELETE", authenticated: true },
                  )
                  await invalidate()
                  void navigate("/app/deadlines")
                }}
              />
            </details>
          )}
        </div>
      )}
    </section>
  )
}
