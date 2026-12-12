import { type FormEvent, useState } from "react"
import {
  type Category,
  type Entity,
  type Values,
  conditions,
  display,
  errorText,
  options,
} from "./client"

export type Field = {
  name: string
  label: string
  kind?: "date" | "number" | "textarea" | "select" | "checkbox"
  options?: { value: string; label: string }[]
  required?: boolean
  min?: string
  max?: string
  step?: string
  maxLength?: number
}
export const field = (
  name: string,
  label: string,
  kind?: Field["kind"],
  required = false,
): Field => ({ name, label, kind, required })
export const choose = (
  name: string,
  title: string,
  values: string[],
  required = false,
): Field => ({
  name,
  label: title,
  kind: "select",
  options: options(values),
  required,
})
export const amount = (name: string, title: string): Field => ({
  name,
  label: title,
  kind: "number",
  min: "0",
  step: "0.0001",
})
export const number = (name: string, title: string, min = "1"): Field => ({
  name,
  label: title,
  kind: "number",
  min,
  step: "1",
})
export const currencyField = (title = "Currency code"): Field => ({
  name: "currency",
  label: title,
  maxLength: 3,
})
export const warrantyFields = [
  choose(
    "kind",
    "Warranty type",
    [
      "manufacturer",
      "seller",
      "extended",
      "third_party",
      "component",
      "accidental_damage",
      "service",
    ],
    true,
  ),
  field("provider", "Warranty provider", undefined, true),
  field("reference", "Reference number"),
  field("starts_on", "Start date", "date"),
  field("start_confirmed", "Confirm warranty start date", "checkbox"),
  number("duration_months", "Duration in months"),
  field("expires_on", "Explicit expiry date", "date"),
  field("lifetime", "Lifetime warranty", "checkbox"),
  field("cancelled", "Cancelled", "checkbox"),
  choose("warning_days", "Warn before expiry in days", [
    "7",
    "15",
    "30",
    "60",
    "90",
  ]),
  field("coverage", "Coverage", "textarea"),
  field("exclusions", "Exclusions", "textarea"),
  field("terms", "Terms", "textarea"),
  field("contact", "Customer support"),
  field("instructions", "Claim instructions", "textarea"),
]
export const serviceFields = [
  choose(
    "kind",
    "Service type",
    [
      "routine",
      "preventive",
      "repair",
      "component",
      "inspection",
      "cleaning",
      "software",
      "battery",
      "warranty",
      "other",
    ],
    true,
  ),
  field("serviced_on", "Service date", "date", true),
  field("provider", "Service provider", undefined, true),
  field("problem", "Problem", "textarea"),
  field("work", "Work performed", "textarea"),
  field("components", "Components replaced", "textarea"),
  amount("labour", "Labour"),
  amount("parts", "Parts"),
  amount("tax", "Tax"),
  amount("total", "Recorded total"),
  currencyField(),
  field("next_on", "Next service", "date"),
  field("service_warranty_on", "Service warranty expiry", "date"),
  field("notes", "Service notes", "textarea"),
]
export const claimFields = [
  choose(
    "status",
    "User-recorded claim status",
    [
      "draft",
      "submitted",
      "review",
      "information_required",
      "approved",
      "denied",
      "repair",
      "replacement",
      "closed",
      "cancelled",
    ],
    true,
  ),
  field("reference", "Claim reference"),
  field("issue", "Issue", "textarea", true),
  field("occurred_on", "Issue date", "date"),
  field("submitted_on", "Submission date", "date"),
  field("expected_on", "Expected resolution", "date"),
  field("resolved_on", "Resolved on", "date"),
  field("center", "Service center"),
  field("contact", "Provider contact"),
  field("response", "Provider response", "textarea"),
  field("resolution", "Repair or replacement details", "textarea"),
  amount("reimbursement", "Reimbursement"),
  currencyField(),
  field("notes", "Claim notes", "textarea"),
]
export const scheduleFields = [
  field("title", "Maintenance title", undefined, true),
  field("due_on", "Due date", "date", true),
  {
    name: "recurrence",
    label: "Recurrence",
    kind: "select",
    required: true,
    options: [
      { value: "once", label: "One time" },
      { value: "weeks", label: "Weekly" },
      { value: "months", label: "Monthly" },
      { value: "quarterly", label: "Quarterly" },
      { value: "half_yearly", label: "Half yearly" },
      { value: "years", label: "Yearly" },
      { value: "days", label: "Custom days" },
      { value: "usage", label: "Usage based" },
    ],
  } as Field,
  number("interval", "Custom interval"),
  number("usage_target", "Usage target"),
  choose("priority", "Priority", ["low", "normal", "high"]),
  field("notes", "Maintenance notes", "textarea"),
]
export function Fields({
  fields,
  values,
  onChange,
}: {
  fields: Field[]
  values: Values
  onChange: (key: string, value: string) => void
}) {
  return (
    <div className="lv-asset-form-grid">
      {fields.map((item) => {
        const value = values[item.name] ?? ""
        return (
          <label
            key={item.name}
            className={
              item.kind === "checkbox" ? "lv-asset-checkbox" : undefined
            }
          >
            {item.label}
            {item.kind === "select" ? (
              <select
                required={item.required}
                value={value}
                onChange={(event) => onChange(item.name, event.target.value)}
              >
                <option value="">Select</option>
                {item.options?.map((option) => (
                  <option key={option.value} value={option.value}>
                    {option.label}
                  </option>
                ))}
              </select>
            ) : item.kind === "textarea" ? (
              <textarea
                required={item.required}
                maxLength={3000}
                value={value}
                onChange={(event) => onChange(item.name, event.target.value)}
              />
            ) : item.kind === "checkbox" ? (
              <input
                type="checkbox"
                checked={value === "true"}
                onChange={(event) =>
                  onChange(item.name, String(event.target.checked))
                }
              />
            ) : (
              <input
                type={item.kind ?? "text"}
                required={item.required}
                value={value}
                min={item.min}
                max={item.max}
                step={item.step}
                maxLength={item.maxLength ?? 240}
                onChange={(event) => onChange(item.name, event.target.value)}
              />
            )}
          </label>
        )
      })}
    </div>
  )
}
export function valuesFor(row?: Entity): Values {
  return Object.fromEntries(
    Object.entries(row ?? {}).flatMap(([key, value]) =>
      typeof value === "boolean"
        ? [[key, String(value)]]
        : display(value)
          ? [[key, display(value)]]
          : [],
    ),
  )
}
export function clean(values: Values, fields: Field[]) {
  const payload: Record<string, unknown> = {}
  for (const item of fields) {
    const value = values[item.name]
    if (item.kind === "checkbox") {
      payload[item.name] = value === "true"
      continue
    }
    if (value)
      payload[item.name] =
        item.name === "currency"
          ? value.toUpperCase()
          : item.name === "warning_days"
            ? Number(value)
            : value
  }
  return payload
}
export function assetFields(category: Category | undefined) {
  const product = [
    field("name", "Asset name", undefined, true),
    field("brand", "Brand"),
    field("model", "Model"),
    field("serial", "Serial number"),
  ]
  if (category?.code === "mobile_phone" || category?.code === "tablet")
    product.push({ name: "imei", label: "IMEI", maxLength: 15 })
  return [
    ...product,
    choose("condition", "Condition", conditions),
    choose("ownership", "Ownership", [
      "owned",
      "shared",
      "leased",
      "borrowed",
      "other",
    ]),
    field("location", "Current location"),
    field("description", "Description", "textarea"),
    field("notes", "Notes", "textarea"),
    field("tags", "Tags separated by commas"),
  ]
}
export const purchaseFields = [
  field("purchased_on", "Purchase date", "date"),
  amount("purchase_price", "Recorded purchase price"),
  currencyField(),
  number("quantity", "Quantity"),
  field("merchant", "Merchant"),
  field("merchant_contact", "Merchant contact"),
  field("purchase_location", "Purchase location"),
  field("invoice_number", "Invoice number"),
  field("payment_method", "Payment method"),
]
export function Editor({
  fields,
  initial,
  title,
  submit,
}: {
  fields: Field[]
  initial?: Values
  title: string
  submit: (values: Values) => Promise<void>
}) {
  const [values, setValues] = useState<Values>(initial ?? {})
  const [busy, setBusy] = useState(false)
  const [notice, setNotice] = useState("")
  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setBusy(true)
    setNotice("")
    try {
      await submit(values)
      setNotice("Saved.")
    } catch (error) {
      setNotice(errorText(error))
    } finally {
      setBusy(false)
    }
  }
  return (
    <form className="lv-form" onSubmit={(event) => void save(event)}>
      <Fields
        fields={fields}
        values={values}
        onChange={(key, value) =>
          setValues((current) => ({ ...current, [key]: value }))
        }
      />
      {notice && <p role="status">{notice}</p>}
      <button className="lv-primary" type="submit" disabled={busy}>
        {busy ? "Saving..." : title}
      </button>
    </form>
  )
}
