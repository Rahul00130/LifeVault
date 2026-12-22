import { z } from "zod"
import { read, write } from "@/services/auth"

const counts = z.record(z.string(), z.number())
const event = z.object({
  created_at: z.string(),
  event_code: z.string(),
  outcome: z.string(),
  severity: z.string().nullable(),
})
const row = z.object({
  id: z.uuid(),
  status: z.string(),
  created_at: z.string(),
  manageable: z.boolean(),
})
export type AccountRow = z.infer<typeof row>
export const identifier = z.uuid()
const overview = z.object({
  accounts: z.array(row),
  more: z.boolean(),
  totals: counts,
  services: z.record(z.string(), z.string()),
  flags: z.record(z.string(), z.boolean()),
  versions: z.number(),
  storage_bytes: z.number(),
  jobs: counts,
  ocr: counts,
  backup_verified_at: z.string().nullable(),
  security: z.array(event),
  audit: z.array(event),
  alerts: z.array(z.string()),
})

export async function getOverview(
  offset: number,
  target: string,
  signal: AbortSignal,
) {
  const params = new URLSearchParams({ offset: String(offset) })
  if (target) params.set("target", identifier.parse(target))
  return overview.parse(
    await read<unknown>("/admin/overview?" + params, signal),
  )
}

export function updateStatus(account: AccountRow) {
  return write<void>(
    "/admin/accounts/" + identifier.parse(account.id) + "/status",
    {
      expected_status: account.status,
      status: account.status === "active" ? "suspended" : "active",
    },
    { authenticated: true },
  )
}
