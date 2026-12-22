export interface Account {
  sharing_available: boolean
  public_links_available: boolean
  link_password_required: boolean
  id: string
  email: string
  display_name: string
  verified: boolean
  two_factor: boolean
  theme: "light" | "dark" | "system"
  roles: string[]
  session_id: string
  last_login_at: string | null
}

export class AuthError extends Error {
  constructor(
    public status: number,
    public code: string,
    public retryAfter = 0,
  ) {
    super(code)
  }
}

let csrf: string | undefined
let csrfRequest: Promise<string> | undefined
let refreshRequest: Promise<void> | undefined
let challenge: string | undefined

export function pendingChallenge(value?: string) {
  if (value !== undefined) challenge = value || undefined
  return challenge
}

export const accountChannel =
  typeof BroadcastChannel === "undefined"
    ? null
    : new BroadcastChannel("lifevault-account")

async function raw<T>(path: string, init: RequestInit = {}): Promise<T> {
  let result: Response
  try {
    result = await fetch(`/api/v1${path}`, {
      ...init,
      credentials: "same-origin",
      cache: "no-store",
      signal: init.signal
        ? AbortSignal.any([init.signal, AbortSignal.timeout(12000)])
        : AbortSignal.timeout(12000),
    })
  } catch {
    init.signal?.throwIfAborted()
    throw new AuthError(503, "offline")
  }
  if (!result.ok) {
    const error = await result.json().catch(() => ({}))
    throw new AuthError(
      result.status,
      error.detail ?? "request_failed",
      Number(result.headers.get("Retry-After")) || 0,
    )
  }
  if (result.status === 204) return undefined as T
  return result.json()
}

export async function csrfValue() {
  if (csrf) return csrf
  if (!csrfRequest) {
    csrfRequest = raw<{ csrf: string }>("/auth/csrf")
      .then((body) => (csrf = body.csrf))
      .finally(() => {
        csrfRequest = undefined
      })
  }
  return csrfRequest
}

async function mutate<T>(
  path: string,
  data: unknown,
  method = "POST",
  retryCsrf = true,
  signal?: AbortSignal,
): Promise<T> {
  signal?.throwIfAborted()
  const token = await csrfValue()
  signal?.throwIfAborted()
  try {
    return await raw<T>(path, {
      method,
      signal,
      headers: { "Content-Type": "application/json", "X-CSRF-Token": token },
      body: data === undefined ? undefined : JSON.stringify(data),
    })
  } catch (error) {
    if (
      retryCsrf &&
      error instanceof AuthError &&
      error.code === "csrf_failed"
    ) {
      csrf = undefined
      return mutate<T>(path, data, method, false, signal)
    }
    throw error
  }
}

function refresh() {
  if (!refreshRequest) {
    const rotate = async () => {
      try {
        await raw<Account>("/auth/me")
        return
      } catch (error) {
        if (!(error instanceof AuthError && error.status === 401)) throw error
      }
      await mutate("/auth/refresh", undefined)
    }
    refreshRequest = (
      navigator.locks
        ? (async () => {
            await navigator.locks.request("lifevault-refresh", rotate)
          })()
        : rotate()
    ).finally(() => {
      refreshRequest = undefined
    })
  }
  return refreshRequest
}

async function authorized<T>(read: () => Promise<T>): Promise<T> {
  try {
    return await read()
  } catch (error) {
    if (!(error instanceof AuthError && error.status === 401)) throw error
    await refresh()
    return read()
  }
}

export function read<T>(path: string, signal?: AbortSignal) {
  return authorized(() => raw<T>(path, { signal }))
}

export function write<T>(
  path: string,
  data?: unknown,
  options?: { authenticated?: boolean; method?: string; signal?: AbortSignal },
) {
  const submit = () => mutate<T>(path, data, options?.method, true, options?.signal)
  return options?.authenticated ? authorized(submit) : submit()
}

export async function getAccount(signal?: AbortSignal) {
  try {
    return await read<Account>("/auth/me", signal)
  } catch (error) {
    if (error instanceof AuthError && error.status === 401) return null
    throw error
  }
}

const messages: Record<string, string> = {
  invalid_credentials:
    "Sign-in failed. Check your credentials and verify your email before trying again.",
  invalid_factor:
    "That code could not be accepted. Try a fresh code or an unused recovery code.",
  password_requirements:
    "Use 15?128 characters and avoid common passwords or your email name.",
  passwords_do_not_match: "Your passwords do not match.",
  reauthentication_failed:
    "Your current password or authenticator code did not match.",
  recent_login_required:
    "Sign in again before changing your two-factor settings.",
  setup_expired: "Setup expired. Generate a new setup key.",
  expired_link: "This link has expired. Request a new one.",
  invalid_link:
    "This link is invalid, has been replaced, or has already been used.",
  offline:
    "LifeVault could not reach the API. Check your connection and try again.",
  authentication_unavailable:
    "Authentication is unavailable. Check your LifeVault configuration.",
  session_required: "Your session ended. Sign in again.",
  "Invalid request": "Check your details and try again.",
}

export function explain(error: unknown) {
  if (error instanceof AuthError) {
    if (error.status === 429)
      return `Too many requests. Try again in ${error.retryAfter || 60} seconds.`
    return (
      messages[error.code] ??
      "LifeVault could not complete this request. Please try again."
    )
  }
  return error instanceof Error
    ? error.message
    : "Something went wrong. Please try again."
}


export function readBinary(
  path: string,
  signal?: AbortSignal,
): Promise<Response> {
  const url = new URL(path, window.location.origin)

  if (
    url.origin !== window.location.origin ||
    !url.pathname.startsWith("/api/v1/sharing/") ||
    !/\/(preview|download)$/.test(url.pathname) ||
    url.username ||
    url.password ||
    url.hash
  ) {
    return Promise.reject(
      new AuthError(400, "invalid_file_address"),
    )
  }

  return authorized(async () => {
    signal?.throwIfAborted()

    const response = await fetch(url, {
      method: "GET",
      credentials: "same-origin",
      cache: "no-store",
      redirect: "error",
      referrerPolicy: "no-referrer",
      signal: signal
        ? AbortSignal.any([
            signal,
            AbortSignal.timeout(30000),
          ])
        : AbortSignal.timeout(30000),
    })

    if (!response.ok) {
      await response.body?.cancel().catch(() => undefined)

      throw new AuthError(
        response.status,
        "file_access_unavailable",
        Number(response.headers.get("Retry-After")) || 0,
      )
    }

    return response
  })
}
