import { type FormEvent, useState } from "react"
import { useQuery, useQueryClient } from "@tanstack/react-query"
import { useNavigate, useParams, useSearchParams } from "react-router"
import { type Asset, type Values, errorText, label, load, save } from "./client"
import {
  type Field,
  Fields,
  assetFields,
  choose,
  clean,
  purchaseFields,
  valuesFor,
  warrantyFields,
} from "./forms"
import { assetKey, Header, Status, useCategories, useDocuments } from "./shared"

function Registration({ asset }: { asset?: Asset }) {
  const [params] = useSearchParams()
  const [source, setSource] = useState(params.get("ocr") ?? "")
  const [item, setItem] = useState("")
  const [confirmed, setConfirmed] = useState<{
    job_id: string
    item?: number
  } | null>(null)
  const [draft, setDraft] = useState<{
    fields: Values
    items: Record<string, Values>
    handoff: { document_id: string; version_id: string }
    warranty?: Record<string, string | boolean | number>
  }>()
  const [values, setValues] = useState<Values>(() => ({
    ...valuesFor(asset),
    category: asset?.custom_category_id ?? asset?.category_id ?? "",
    tags: Array.isArray(asset?.tags) ? asset.tags.join(", ") : "",
  }))
  const [warranty, setWarranty] = useState<Values>({})
  const [step, setStep] = useState(asset ? 1 : 0)
  const [requestId] = useState(() => crypto.randomUUID())
  const [notice, setNotice] = useState("")
  const [busy, setBusy] = useState(false)
  const [checked, setChecked] = useState(false)
  const [duplicate, setDuplicate] = useState<{
    exact: string[]
    possible: string[]
  }>()
  const navigate = useNavigate()
  const catalog = useCategories()
  const doc = useDocuments()
  const cache = useQueryClient()
  const category = catalog.data?.find((item) => item.id === values.category)
  const product = assetFields(category)
  const forms: Field[][] = [
    [],
    [
      {
        name: "category",
        label: "Asset category",
        kind: "select",
        options: catalog.data?.map((option) => ({
          value: option.id,
          label: option.label,
        })),
      },
    ],
    product,
    purchaseFields,
    warrantyFields,
    [
      {
        name: "document_id",
        label: "Vault document",
        kind: "select",
        options: doc.data?.items.map((option) => ({
          value: option.id,
          label: option.title,
        })),
      },
      choose("document_kind", "Document purpose", [
        "invoice",
        "warranty",
        "service",
        "receipt",
        "other",
      ]),
    ],
    [],
  ]
  const titles = [
    "Registration source",
    "Category",
    "Product details",
    "Purchase",
    "Warranty",
    "Documents",
    "Review",
  ]
  function assetPayload() {
    const payload = clean(values, [...product, ...purchaseFields])
    payload.tags = (values.tags ?? "")
      .split(",")
      .map((tag) => tag.trim())
      .filter(Boolean)
    if (category)
      payload[category.custom ? "custom_category_id" : "category_id"] =
        category.id
    return payload
  }
  async function lookup(chosen?: number) {
    setBusy(true)
    setNotice("")
    try {
      const sourceValue = {
        job_id: source.trim(),
        ...(chosen === undefined ? {} : { item: chosen }),
      }
      const result = await save<NonNullable<typeof draft>>(
        "/ocr-draft",
        sourceValue,
      )
      setDraft(result)
      setConfirmed(sourceValue)
      const suggestedWarranty = result.warranty
      if (suggestedWarranty && Object.keys(suggestedWarranty).length) {
        setWarranty((current) => ({
          kind: "manufacturer",
          ...current,
          ...Object.fromEntries(
            Object.entries(suggestedWarranty).map(([key, value]) => [
              key,
              String(value),
            ]),
          ),
        }))
      }
      setValues((current) => ({
        ...current,
        ...Object.fromEntries(
          Object.entries(result.fields).map(([k, v]) => [k, String(v)]),
        ),
      }))
    } catch (error) {
      setNotice(errorText(error))
    } finally {
      setBusy(false)
    }
  }
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (step < 6) {
      setStep(asset && step === 3 ? 6 : step + 1)
      return
    }
    if (!checked) {
      setNotice("Confirm the reviewed values before saving.")
      return
    }
    if (
      confirmed &&
      Object.keys(draft?.items ?? {}).length > 0 &&
      confirmed.item === undefined
    ) {
      setNotice("Select an individual confirmed invoice line first.")
      return
    }
    setNotice("")
    setBusy(true)
    try {
      const payload = assetPayload()
      const document = doc.data?.items.find(
        (option) => option.id === values.document_id,
      )
      const result = asset
        ? await save<Asset>(
            "/" + asset.id,
            { ...payload, revision: asset.revision },
            "PUT",
          )
        : await save<Asset>("", {
            ...payload,
            request_id: requestId,
            source: confirmed,
            documents: document
              ? [
                  {
                    document_id: document.id,
                    version_id: document.version_id,
                    kind: values.document_kind || "other",
                  },
                ]
              : [],
            warranty: warranty.provider
              ? clean(warranty, warrantyFields)
              : null,
          })
      await cache.invalidateQueries({ queryKey: assetKey })
      await navigate("/app/assets/" + result.id)
    } catch (error) {
      setNotice(errorText(error))
    } finally {
      setBusy(false)
    }
  }
  return (
    <main className="vault-page lv-assets-page">
      <Header title={asset ? "Edit asset" : "Register asset"} />
      <section className="vault-pane">
        <p>
          Step {step + 1} of {titles.length} / {titles[step]}
        </p>
        <form className="lv-form" onSubmit={(event) => void submit(event)}>
          {step === 0 && (
            <div className="lv-form">
              <p>
                Continue for manual entry, or load a verified OCR result to
                review its confirmed fields.
              </p>
              <label>
                Confirmed OCR job ID{" "}
                <input
                  value={source}
                  onChange={(event) => {
                    setSource(event.target.value)
                    setConfirmed(null)
                    setDraft(undefined)
                  }}
                />
              </label>
              <button
                type="button"
                className="lv-secondary"
                disabled={busy || !source.trim()}
                onClick={() => void lookup()}
              >
                Load confirmed OCR
              </button>
              {draft && (
                <p role="status">
                  Confirmed source loaded. Review and edit suggested purchase
                  details before saving.
                </p>
              )}
              {!!Object.keys(draft?.items ?? {}).length && (
                <>
                  <label>
                    Confirmed invoice line{" "}
                    <select
                      value={item}
                      onChange={(event) => setItem(event.target.value)}
                    >
                      <option value="">Select product</option>
                      {Object.entries(draft?.items ?? {}).map(([id, line]) => (
                        <option key={id} value={id}>
                          {line.description}
                        </option>
                      ))}
                    </select>
                  </label>
                  <button
                    type="button"
                    className="lv-secondary"
                    disabled={!item || busy}
                    onClick={() => void lookup(Number(item))}
                  >
                    Use selected line
                  </button>
                </>
              )}
            </div>
          )}
          {step === 1 && (
            <Status
              pending={catalog.isPending}
              error={catalog.error}
              retry={() => void catalog.refetch()}
            />
          )}
          {step === 4 && (
            <p>
              Optional. An expiry is calculated only from a confirmed start and
              an explicit duration.
            </p>
          )}
          {step === 5 && (
            <Status
              pending={doc.isPending}
              error={doc.error}
              retry={() => void doc.refetch()}
            />
          )}
          {step > 0 && step < 6 && (
            <Fields
              fields={
                step === 4
                  ? (forms[step] ?? []).map((item) => ({
                      ...item,
                      required: Boolean(warranty.provider) && item.required,
                    }))
                  : (forms[step] ?? [])
              }
              values={step === 4 ? warranty : values}
              onChange={(key, value) =>
                (step === 4 ? setWarranty : setValues)((current) => ({
                  ...current,
                  [key]: value,
                }))
              }
            />
          )}
          {step === 6 && (
            <>
              <dl className="lv-asset-data">
                {Object.entries(assetPayload())
                  .filter(
                    ([, value]) =>
                      Boolean(value) &&
                      (!Array.isArray(value) || value.length > 0),
                  )
                  .map(([key, value]) => (
                    <div key={key}>
                      <dt>{label(key)}</dt>
                      <dd>
                        {Array.isArray(value)
                          ? value.join(", ")
                          : String(value)}
                      </dd>
                    </div>
                  ))}
              </dl>
              <p>
                {confirmed
                  ? "Includes confirmed OCR values and any manual edits."
                  : "Manually entered values."}
              </p>
              {warranty.provider && (
                <p>Warranty provider: {warranty.provider}</p>
              )}
              {values.document_id && (
                <p>
                  Linked document:{" "}
                  {
                    doc.data?.items.find((row) => row.id === values.document_id)
                      ?.title
                  }
                </p>
              )}
              <button
                type="button"
                className="lv-secondary"
                onClick={() =>
                  void save<{ exact: string[]; possible: string[] }>(
                    "/duplicates",
                    assetPayload(),
                  ).then(setDuplicate, (error) => setNotice(errorText(error)))
                }
              >
                Check for duplicates
              </button>
              {duplicate && (
                <p role="status">
                  {duplicate.exact.length} exact identifier matches.{" "}
                  {duplicate.possible.length} possible purchase matches. You can
                  continue for legitimate separate purchases.
                </p>
              )}
              <label className="lv-asset-checkbox">
                <input
                  type="checkbox"
                  required
                  checked={checked}
                  onChange={(event) => setChecked(event.target.checked)}
                />{" "}
                I confirm these details
              </label>
            </>
          )}
          {notice && <p role="alert">{notice}</p>}
          <div className="vault-actions">
            {step > (asset ? 1 : 0) && (
              <button
                type="button"
                className="lv-secondary"
                onClick={() => {
                  setChecked(false)
                  setStep(asset && step === 6 ? 3 : step - 1)
                }}
              >
                Back
              </button>
            )}
            <button className="lv-primary" disabled={busy}>
              {step === 6
                ? asset
                  ? "Save asset"
                  : "Create asset"
                : "Continue"}
            </button>
          </div>
        </form>
      </section>
    </main>
  )
}
export function AssetNewPage() {
  return <Registration />
}
export function AssetEditPage() {
  const { id } = useParams()
  const query = useQuery({
    queryKey: [...assetKey, "detail", id],
    queryFn: ({ signal }) => load<Asset>("/" + id, signal),
    gcTime: 0,
  })
  return query.data ? (
    <Registration key={query.data.id} asset={query.data} />
  ) : (
    <Status
      pending={query.isPending}
      error={query.error}
      retry={() => void query.refetch()}
    />
  )
}
