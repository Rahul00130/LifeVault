import { SourceReminderLink } from "@/features/reminders/source-link"
import { useState } from "react"
import { useQuery, useQueryClient } from "@tanstack/react-query"
import { Link, useParams } from "react-router"
import { fileUrl } from "@/features/vault/client"
import {
  type Asset,
  type Entity,
  display,
  errorText,
  label,
  load,
  money,
  save,
  states,
} from "./client"
import {
  type Field,
  Editor,
  amount,
  choose,
  claimFields,
  clean,
  currencyField,
  field,
  number,
  scheduleFields,
  serviceFields,
  valuesFor,
  warrantyFields,
} from "./forms"
import { assetKey, Header, Status, useDocuments } from "./shared"

export const nameOf = (row: Entity) =>
  display(row.provider) ||
  display(row.title) ||
  display(row.reference) ||
  display(row.issue) ||
  label(display(row.kind) || "Record")
export function ClaimSummary({
  record,
  assetName,
}: {
  record: Entity
  assetName: string
}) {
  const checks = Array.isArray(record.checklist)
    ? (record.checklist as { item: string; complete: boolean }[])
    : []
  function download() {
    const content = [
      assetName,
      "User-recorded warranty claim",
      display(record.reference),
      label(display(record.status)),
      display(record.issue),
      display(record.response),
      ...checks.map((item) => `[${item.complete ? "x" : " "}] ${item.item}`),
    ]
      .filter(Boolean)
      .join("\r\n")
    const url = URL.createObjectURL(new Blob([content], { type: "text/plain" }))
    const link = document.createElement("a")
    link.href = url
    link.download = "lifevault-claim-summary.txt"
    link.click()
    window.setTimeout(() => URL.revokeObjectURL(url), 1000)
  }
  return (
    <>
      <p>User-recorded status: {label(display(record.status))}</p>
      <ul>
        {checks.map((check) => (
          <li key={check.item}>
            {check.complete ? "Ready" : "Pending"} / {check.item}
          </li>
        ))}
      </ul>
      <button className="lv-secondary" onClick={download}>
        Download claim summary
      </button>
    </>
  )
}
function Depreciation({ id }: { id: string }) {
  const [result, setResult] = useState<{
    estimated: string
    currency: string
  } | null>(null)
  const fields = [
    choose("method", "Method", ["straight_line", "declining_balance"], true),
    number("years", "Useful life in years"),
    number("elapsed", "Elapsed years", "0"),
    amount("residual", "Residual value"),
    amount("annual_percent", "Annual rate percent"),
  ]
  return (
    <details>
      <summary>Estimated depreciation</summary>
      <p>Estimates use the recorded purchase price and your assumptions.</p>
      <Editor
        title="Calculate estimate"
        fields={fields}
        submit={async (values) =>
          setResult(
            await save("/" + id + "/depreciation", clean(values, fields)),
          )
        }
      />
      {result && (
        <p role="status">
          Estimated value {money(result.estimated, result.currency)}
        </p>
      )}
    </details>
  )
}
export function AssetDetailPage() {
  const { id } = useParams()
  const cache = useQueryClient()
  const doc = useDocuments()
  const query = useQuery({
    queryKey: [...assetKey, "detail", id],
    queryFn: ({ signal }) => load<Asset>("/" + id, signal),
    gcTime: 0,
  })
  const [error, setError] = useState("")
  const [notice, setNotice] = useState("")
  const [marked, setMarked] = useState("")
  const row = query.data
  async function mutate(path: string, data?: unknown, method = "POST") {
    await save("/" + id + path, data, method)
    await cache.invalidateQueries({ queryKey: assetKey })
  }
  async function action(
    path: string,
    data?: unknown,
    method = "POST",
    confirmation?: string,
  ) {
    if (confirmation && !window.confirm(confirmation)) return
    setError("")
    setNotice("")
    try {
      await mutate(path, data, method)
      setNotice("Saved.")
    } catch (error) {
      setError(errorText(error))
    }
  }
  const docField: Field = {
    name: "document_id",
    label: "Vault document",
    kind: "select",
    options: doc.data?.items.map((option) => ({
      value: option.id,
      label: option.title,
    })),
  }
  const claimDoc = {
    ...docField,
    name: "support_document",
    label: "Supporting document",
  }
  const claimForm = [...claimFields, claimDoc]
  const warrantyForm = [...warrantyFields, docField]
  const serviceForm = [...serviceFields, docField]
  const transitionForm = [
    choose(
      "status",
      "New lifecycle status",
      states.filter((value) => value !== "archived"),
      true,
    ),
    field("occurred_on", "Transition date", "date"),
    amount("sale_price", "Actual sale price"),
    currencyField(),
    field("notes", "Lifecycle notes", "textarea"),
  ]
  const maintenanceAction = [
    choose(
      "action",
      "Maintenance action",
      ["complete", "skip", "reschedule", "cancel"],
      true,
    ),
    field("date", "Action or reschedule date", "date"),
    number("usage_reading", "Usage reading", "0"),
    field("notes", "Notes"),
  ]
  if (!row)
    return (
      <Status
        pending={query.isPending}
        error={query.error}
        retry={() => void query.refetch()}
      />
    )
  return (
    <main className="vault-page lv-assets-page">
      <Header title={row.name}>
        <SourceReminderLink type="asset" id={row.id} />
        <div className="vault-actions">
          <Link className="lv-primary" to={`/app/assets/${row.id}/edit`}>
            Edit asset
          </Link>
          <button
            className="lv-secondary"
            onClick={() =>
              void action(
                "/lifecycle",
                {
                  revision: row.revision,
                  status: row.status === "archived" ? "active" : "archived",
                },
                "POST",
                row.status === "archived"
                  ? undefined
                  : "Archive this asset and retain its history?",
              )
            }
          >
            {row.status === "archived" ? "Restore asset" : "Archive asset"}
          </button>
        </div>
      </Header>
      {error && <p role="alert">{error}</p>}
      {notice && <p role="status">{notice}</p>}
      <section className="vault-pane">
        <h2>Overview</h2>
        <p>
          {label(row.status)} / {label(row.condition ?? "unknown")}
        </p>
        <dl className="lv-asset-data">
          {[
            "brand",
            "model",
            "serial",
            "imei",
            "ownership",
            "location",
            "description",
            "notes",
            "merchant",
            "merchant_contact",
            "purchase_location",
            "invoice_number",
            "payment_method",
            "purchased_on",
            "quantity",
          ].map(
            (key) =>
              display(row[key]) && (
                <div key={key}>
                  <dt>{label(key)}</dt>
                  <dd>{display(row[key])}</dd>
                </div>
              ),
          )}
          {row.purchase_price !== null && (
            <div>
              <dt>Recorded purchase price</dt>
              <dd>{money(row.purchase_price, row.currency)}</dd>
            </div>
          )}
        </dl>
        {row.record_checks.length > 0 && (
          <ul>
            {row.record_checks.map((check) => (
              <li key={check}>{check}</li>
            ))}
          </ul>
        )}
        {marked !== row.id && (
          <button
            className="lv-secondary"
            onClick={() =>
              void mutate("/viewed").then(
                () => setMarked(row.id),
                (failure) => setError(errorText(failure)),
              )
            }
          >
            Mark as recently viewed
          </button>
        )}
        <Depreciation id={row.id} />
        <details>
          <summary>Record lifecycle change</summary>
          <Editor
            key={row.revision}
            title="Save lifecycle change"
            fields={transitionForm}
            submit={async (values) => {
              if (!window.confirm("Record this lifecycle change?")) return
              await mutate("/lifecycle", {
                ...clean(values, transitionForm),
                revision: row.revision,
              })
            }}
          />
        </details>
      </section>
      <section className="vault-pane">
        <h2>Linked documents</h2>
        <Status
          pending={doc.isPending}
          error={doc.error}
          retry={() => void doc.refetch()}
        />
        {row.documents.length === 0 && <p>No linked documents.</p>}
        <ul>
          {row.documents.map((link) => {
            const document = doc.data?.items.find(
              (item) => item.id === link.document_id,
            )
            const version = display(link.version_id) || document?.version_id
            return (
              <li key={link.id}>
                {link.available ? (
                  <Link
                    to={"/app/vault/documents/" + display(link.document_id)}
                  >
                    {label(display(link.kind))} document
                  </Link>
                ) : (
                  <span>Document unavailable</span>
                )}
                <button
                  className="lv-secondary"
                  onClick={() =>
                    void action(
                      "/documents/" + link.id,
                      undefined,
                      "DELETE",
                      "Unlink this document from the asset?",
                    )
                  }
                >
                  Unlink
                </button>
                {link.available === true &&
                  version &&
                  document?.mime?.startsWith("image/") && (
                    <img
                      className="lv-asset-image"
                      src={fileUrl(document.id, version, "preview")}
                      alt={document.title}
                      loading="lazy"
                    />
                  )}
              </li>
            )
          })}
        </ul>
        <Editor
          title="Link document"
          fields={[
            { ...docField, required: true },
            choose(
              "kind",
              "Document purpose",
              ["invoice", "warranty", "service", "receipt", "other"],
              true,
            ),
          ]}
          submit={(values) =>
            mutate("/documents", {
              ...values,
              version_id: doc.data?.items.find(
                (document) => document.id === values.document_id,
              )?.version_id,
            })
          }
        />
      </section>
      <section className="vault-pane">
        <h2>Warranties</h2>
        {row.warranties.map((record) => (
          <details key={record.id}>
            <summary>
              {nameOf(record)} / {label(display(record.status))}
            </summary>
            <p>
              {display(record.expires_on) || "Expiry unavailable"}{" "}
              {display(record.expiry_source)}{" "}
              {typeof record.days_remaining === "number"
                ? `/ ${record.days_remaining} days remaining`
                : ""}
            </p>
            {typeof record.coverage_progress === "number" && (
              <label>
                Coverage used{" "}
                <progress max={100} value={record.coverage_progress} />
              </label>
            )}
            <Editor
              title="Update warranty"
              fields={warrantyForm}
              initial={{
                ...valuesFor(record),
                expires_on:
                  record.expiry_source === "calculated"
                    ? ""
                    : display(record.expires_on),
              }}
              submit={(values) =>
                mutate(
                  "/warranties/" + record.id,
                  clean(values, warrantyForm),
                  "PUT",
                )
              }
            />
            <button
              className="lv-secondary"
              onClick={() =>
                void action(
                  "/warranties/" + record.id,
                  undefined,
                  "DELETE",
                  "Remove this warranty from active records?",
                )
              }
            >
              Remove warranty
            </button>
            {record.claim_steps && record.claim_steps.length > 0 && (
              <section className="vault-pane">
                <h3>Claim assistant</h3>
                <ol className="list-decimal space-y-2 pl-5">
                  {record.claim_steps.map(step => <li key={step}>{step}</li>)}
                </ol>
                <p>Saving a claim keeps it in LifeVault. Contact the provider separately.</p>
              </section>
            )}
            <h3>New claim</h3>
            <Editor
              title="Record claim"
              fields={claimForm}
              initial={{ status: "draft" }}
              submit={(values) =>
                mutate("/warranties/" + record.id + "/claims", {
                  ...clean(values, claimFields),
                  documents: values.support_document
                    ? [values.support_document]
                    : [],
                })
              }
            />
          </details>
        ))}
        <details>
          <summary>Add warranty</summary>
          <Editor
            fields={warrantyForm}
            title="Save warranty"
            submit={(values) =>
              mutate("/warranties", clean(values, warrantyForm))
            }
          />
        </details>
      </section>
      <section className="vault-pane">
        <h2>Warranty claims</h2>
        {row.claims.length === 0 && <p>No claims recorded.</p>}
        {row.claims.map((claim) => (
          <details key={claim.id}>
            <summary>{nameOf(claim)}</summary>
            <ClaimSummary record={claim} assetName={row.name} />
            <Editor
              title="Update claim"
              fields={claimForm}
              initial={{
                ...valuesFor(claim),
                support_document: Array.isArray(claim.documents)
                  ? display(claim.documents[0])
                  : "",
              }}
              submit={(values) =>
                mutate(
                  "/warranties/" +
                    display(claim.warranty_id) +
                    "/claims/" +
                    claim.id,
                  {
                    ...clean(values, claimFields),
                    documents: values.support_document
                      ? [values.support_document]
                      : [],
                  },
                  "PUT",
                )
              }
            />
          </details>
        ))}
      </section>
      <section className="vault-pane">
        <h2>Service history</h2>
        {row.services.map((record) => (
          <details key={record.id}>
            <summary>
              {display(record.serviced_on)} / {nameOf(record)} /{" "}
              {money(record.total, record.currency)}
            </summary>
            {record.total_mismatch === true && (
              <p role="status">Recorded total differs from the sum of costs.</p>
            )}
            <Editor
              title="Update service"
              fields={serviceForm}
              initial={valuesFor(record)}
              submit={(values) =>
                mutate(
                  "/services/" + record.id,
                  clean(values, serviceForm),
                  "PUT",
                )
              }
            />
            <button
              className="lv-secondary"
              onClick={() =>
                void action(
                  "/services/" + record.id,
                  undefined,
                  "DELETE",
                  "Remove this service record from active history and totals?",
                )
              }
            >
              Remove service record
            </button>
          </details>
        ))}
        <details>
          <summary>Add service record</summary>
          <Editor
            fields={serviceForm}
            title="Save service"
            submit={(values) => mutate("/services", clean(values, serviceForm))}
          />
        </details>
      </section>
      <section className="vault-pane">
        <h2>Maintenance</h2>
        {row.maintenance.map((record) => (
          <details key={record.id}>
            <summary>
              {nameOf(record)} / {display(record.due_on)} /{" "}
              {label(display(record.status))}
            </summary>
            {record.active === true && (
              <Editor
                title="Apply maintenance action"
                fields={maintenanceAction}
                submit={(values) =>
                  mutate("/maintenance/" + record.id + "/action", {
                    ...clean(values, maintenanceAction),
                    expected_due: record.due_on,
                  })
                }
              />
            )}
            {Array.isArray(record.history) && (
              <ul>
                {(record.history as { action: string; date: string }[]).map(
                  (entry, i) => (
                    <li key={i}>
                      {entry.date} / {entry.action}
                    </li>
                  ),
                )}
              </ul>
            )}
          </details>
        ))}
        <details>
          <summary>Schedule maintenance</summary>
          <Editor
            title="Save maintenance schedule"
            fields={scheduleFields}
            submit={(values) => {
              const { recurrence, ...data } = clean(values, scheduleFields)
              const frequency =
                recurrence === "quarterly" || recurrence === "half_yearly"
              return mutate("/maintenance", {
                ...data,
                unit: frequency ? "months" : recurrence,
                interval:
                  recurrence === "quarterly"
                    ? 3
                    : recurrence === "half_yearly"
                      ? 6
                      : (data.interval ?? 1),
              })
            }}
          />
        </details>
      </section>
      <section className="vault-pane">
        <h2>Lifecycle timeline</h2>
        <ul>
          {display(row.purchased_on) && (
            <li>{display(row.purchased_on)} / Purchase recorded</li>
          )}
          {row.timeline.map((event) => (
            <li key={event.id}>
              {new Date(event.at).toLocaleString()} /{" "}
              {label(event.event.replace(/^asset_/, ""))}
            </li>
          ))}
        </ul>
      </section>
    </main>
  )
}
