import { z } from "zod/mini"

const apiBase = z.string().check(
  z.trim(),
  z.refine((value) => {
    if (value.startsWith("/") && !value.startsWith("//")) {
      return /^\/[a-zA-Z0-9/_-]*$/.test(value)
    }
    try {
      const url = new URL(value)
      return (
        ["https:", "http:"].includes(url.protocol) &&
        !url.username &&
        !url.password &&
        !url.search &&
        !url.hash
      )
    } catch {
      return false
    }
  }, "API base must be an HTTP(S) URL or a same-origin path"),
)

export const env = {
  apiBase: apiBase.safeParse(
    import.meta.env.VITE_API_BASE_URL ?? "http://127.0.0.1:8000/api/v1",
  ),
}
