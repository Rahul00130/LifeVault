export const kinds = {
  bills: "Bills",
  subscriptions: "Subscriptions",
  insurance: "Insurance",
  expenses: "Expenses",
  claims: "Insurance claims",
  budgets: "Budgets",
} as const
export type Kind = keyof typeof kinds
export type Entry = Record<string, unknown> & { id: string; revision: number }
export type Item = { id: string; label: string }
export type Catalog = Record<string, Item[]>
export type Field = {
  key: string
  label: string
  type?: string
  options?: string[]
  catalog?: string
  required?: boolean
}

const field = (
  key: string,
  label: string,
  type?: string,
  required = false,
): Field => ({ key, label, type, required })
const choice = (key: string, label: string, options: string[]): Field => ({
  key,
  label,
  options,
})
const catalog = (
  key: string,
  label: string,
  name: string,
  required = true,
): Field => ({ key, label, catalog: name, required })
const title = field("title", "Title", "text", true)
const provider = field("provider", "Provider")
const notes = field("notes", "Notes")
const amount = field("amount", "Amount", "money", true)
const currency = field("currency", "Currency code", "text", true)
const starts = field("starts_on", "Starts on", "date", true)
const document = field("document_id", "Verified vault document ID")
const source = [
  field("asset_id", "Asset ID"),
  field("service_id", "Service record ID"),
]
const cadence = [
  "weekly",
  "monthly",
  "quarterly",
  "half_yearly",
  "yearly",
  "custom_days",
]
export const recordFields: Record<Kind, Field[]> = {
  bills: [
    title,
    provider,
    catalog("category_id", "Category", "bills"),
    amount,
    currency,
    field("due_on", "Due on", "date", true),
    field("issued_on", "Issued on", "date"),
    choice("cadence", "Repeat", cadence),
    field("interval", "Repeat interval", "number"),
    field("variable", "Variable amount", "checkbox"),
    field("dispute", "Disputed", "checkbox"),
    document,
    notes,
  ],
  subscriptions: [
    title,
    provider,
    amount,
    currency,
    starts,
    field("next_on", "Renewal on", "date"),
    field("trial_end", "Trial ends", "date"),
    { ...choice("cadence", "Billing cycle", cadence), required: true },
    field("interval", "Cycle interval", "number"),
    choice("category", "Category", [
      "entertainment",
      "music",
      "software",
      "cloud_storage",
      "internet",
      "gaming",
      "gym",
      "education",
      "news",
      "professional",
      "other",
    ]),
    field("plan", "Plan"),
    choice("status", "Status", ["active", "paused", "cancelled", "expired"]),
    choice("usage", "Usage", ["unspecified", "regular", "rare", "unused"]),
    field("auto_renew", "Auto-renews", "checkbox"),
    document,
    notes,
  ],
  insurance: [
    title,
    { ...provider, required: true },
    field("reference", "Policy reference", "text", true),
    field("policyholder", "Policyholder", "text", true),
    catalog("type_id", "Policy type", "insurance"),
    field("premium", "Premium", "money", true),
    currency,
    starts,
    field("expires_on", "Expiry", "date"),
    field("renewal_on", "Renewal on", "date"),
    field("premium_due_on", "Premium due on", "date"),
    field("coverage", "Coverage"),
    field("exclusions", "Exclusions"),
    field("deductible", "Deductible", "money"),
    field("sum_insured", "Sum insured", "money"),
    choice("status", "Status", ["active", "draft", "cancelled"]),
    document,
    notes,
  ],
  expenses: [
    title,
    provider,
    catalog("category_id", "Category", "expenses"),
    amount,
    currency,
    field("occurred_on", "Expense date", "date", true),
    ...source,
    document,
    notes,
  ],
  claims: [
    title,
    field("policy_id", "Policy ID", "text", true),
    field("incident_on", "Incident date", "date", true),
    choice("status", "Status", [
      "draft",
      "submitted",
      "review",
      "documents_requested",
      "approved",
      "partially_approved",
      "rejected",
      "settled",
      "cancelled",
    ]),
    field("claimed", "Claimed amount", "money", true),
    field("approved", "Approved amount", "money"),
    field("settled", "Settled amount", "money"),
    field("submitted_on", "Submitted on", "date"),
    field("settled_on", "Settled on", "date"),
    field("follow_up_on", "Follow-up", "date"),
    field("response", "Provider response"),
    document,
    notes,
  ],
  budgets: [
    title,
    amount,
    currency,
    starts,
    field("ends_on", "Ends on", "date", true),
    catalog("category_id", "Category", "expenses", false),
    field(
      "thresholds",
      "Warning percentages. Clear to restore defaults.",
      "thresholds",
    ),
  ],
}
export const payment = [
  amount,
  currency,
  field("paid_on", "Paid on", "date", true),
  catalog("category_id", "Category", "expenses"),
  ...source,
  field("occurrence_on", "Subscription cycle date", "date"),
  document,
  notes,
]
export const adjustment = [
  {
    ...choice("kind", "Adjustment", ["refund", "reimbursement"]),
    required: true,
  },
  amount,
  field("occurred_on", "Received on", "date", true),
  notes,
]
export const renewal = [
  starts,
  field("expires_on", "Expiry date", "date", true),
  field("premium", "Premium", "money", true),
  currency,
  choice("status", "Status", ["pending", "renewed", "declined"]),
  field("coverage", "Coverage"),
  document,
  notes,
]
export const recurrence = [
  {
    ...choice("action", "Action", [
      "generate",
      "skip",
      "pause",
      "resume",
      "reschedule",
      "cancel",
    ]),
    required: true,
  },
  field("due_on", "New due date", "date"),
  { ...amount, required: false },
]
export const ocr = [
  field("job_id", "Verified OCR job ID", "text", true),
  {
    ...choice("kind", "Draft", [
      "bill",
      "expense",
      "insurance",
      "renewal",
      "subscription",
      "payment",
    ]),
    required: true,
  },
]
