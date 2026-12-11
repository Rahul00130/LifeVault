import { z } from "zod/mini"
import { env } from "@/config/env"

const healthSchema = z.object({
  status: z.literal("ok"),
  service: z.string().check(z.minLength(1)),
  timestamp: z.iso.datetime({ offset: true }),
})

export async function getHealth(signal: AbortSignal) {
  if (!env.apiBase.success) throw new Error("API configuration is invalid")
  const base = env.apiBase.data.replace(/\/$/, "")
  const response = await fetch(`${base}/health`, {
    signal: AbortSignal.any([signal, AbortSignal.timeout(5000)]),
    credentials: "omit",
    cache: "no-store",
  })
  if (!response.ok)
    throw new Error(`Health request failed (${response.status})`)
  return healthSchema.parse(await response.json())
}
