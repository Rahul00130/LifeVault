import { AuthError, read, write } from "@/services/auth"

const root = "/assets"
export type Values = Record<string, string>
export type Entity = Record<string, unknown> & { id: string }
export type Category = {
  id: string
  label: string
  code: string
  custom: boolean
}
export type DocumentOption = {
  id: string
  title: string
  version_id?: string
  mime?: string
}
export type Asset = Entity & {
  name: string
  status: string
  revision: number
  favourite: boolean
  brand: string
  model: string
  purchase_price: string | null
  currency: string | null
  category_id: string | null
  custom_category_id: string | null
  condition: string
  location: string
  documents: Entity[]
  warranties: (Entity & { claim_steps?: string[] })[]
  services: Entity[]
  claims: Entity[]
  maintenance: Entity[]
  timeline: { id: string; event: string; at: string }[]
  record_checks: string[]
}
export const load = <T>(path = "", signal?: AbortSignal) =>
  read<T>(root + path, signal)
export const save = <T>(path: string, payload?: unknown, method = "POST") =>
  write<T>(root + path, payload, { authenticated: true, method })
export const categories = (signal?: AbortSignal) =>
  load<Category[]>("/categories", signal)
export const documents = (signal?: AbortSignal) =>
  read<{ items: DocumentOption[] }>("/vault/documents", signal)
export const label = (value: string) => value.replaceAll("_", " ")
export const display = (value: unknown) =>
  typeof value === "string" || typeof value === "number" ? String(value) : ""
export const errorText = (error: unknown) =>
  error instanceof AuthError
    ? label(error.code)
    : "The asset request could not be completed. Try again."
export const options = (values: string[]) =>
  values.map((value) => ({ value, label: label(value) }))
export const states = [
  "active",
  "in_storage",
  "under_repair",
  "lost",
  "damaged",
  "retired",
  "sold",
  "donated",
  "disposed",
  "archived",
]
export const conditions = [
  "unknown",
  "new",
  "excellent",
  "good",
  "fair",
  "poor",
  "non_functional",
]
export const coverage = [
  "upcoming",
  "active",
  "expiring_soon",
  "expired",
  "lifetime",
  "unknown_expiry",
  "cancelled",
  "missing",
]
export const money = (amount: unknown, currency: unknown) =>
  [display(currency), display(amount)].filter(Boolean).join(" ")
