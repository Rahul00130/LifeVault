import { BellMenu } from "@/features/reminders/notifications"
import { Archive, Clock3, Files, FolderTree, Star } from "lucide-react"
import { VaultOverview } from "@/features/vault/pages"
import { useEffect, useState } from "react"
import { useQuery, useQueryClient } from "@tanstack/react-query"
import {
  Link,
  NavLink,
  Navigate,
  Outlet,
  useNavigate,
  useOutletContext,
} from "react-router"
import {
  Activity,
  Fingerprint,
  House,
  LogOut,
  Menu,
  Monitor,
  ShieldCheck,
  UserRound,
} from "lucide-react"
import {
  accountChannel,
  explain,
  getAccount,
  read,
  write,
} from "@/services/auth"
import type { Account } from "@/services/auth"
import { useTheme } from "@/store/theme"
import {
  Brand,
  CodeField,
  Field,
  formValues,
  Notice,
  PasswordField,
  Submit,
  ThemeSwitch,
  useAction,
} from "./components"

function useAccount() {
  const cache = useQueryClient()
  useEffect(() => {
    if (!accountChannel) return
    const refresh = () => {
      void cache.invalidateQueries({ queryKey: ["account"] })
    }
    accountChannel.addEventListener("message", refresh)
    return () => accountChannel?.removeEventListener("message", refresh)
  }, [cache])
  return useQuery({
    queryKey: ["account"],
    queryFn: ({ signal }) => getAccount(signal),
    retry: false,
    staleTime: 15000,
  })
}

export function GuestGate() {
  const query = useAccount()
  return query.data ? <Navigate to="/app" replace /> : <Outlet />
}

export function AccountShell() {
  const query = useAccount()
  const action = useAction()
  const [menu, setMenu] = useState(false)
  const navigate = useNavigate()
  const cache = useQueryClient()
  const setTheme = useTheme((s) => s.setTheme)
  const preference = query.data?.theme
  useEffect(() => {
    if (preference && preference !== "system") setTheme(preference)
  }, [preference, setTheme])
  useEffect(() => {
    function openSearch(event: KeyboardEvent) {
      if ((event.ctrlKey || event.metaKey) && event.key === "/" && !event.defaultPrevented) {
        event.preventDefault()
        void navigate("/app/search")
      }
    }
    if (query.data) window.addEventListener("keydown", openSearch)
    return () => window.removeEventListener("keydown", openSearch)
  }, [navigate, query.data])
  if (query.isPending)
    return (
      <div className="lv-auth">
        <p role="status" className="lv-load">
          Opening your vault…
        </p>
      </div>
    )
  if (query.error)
    return (
      <div className="lv-auth lv-load">
        <Notice text={explain(query.error)} />
        <button className="lv-secondary" onClick={() => void query.refetch()}>
          Retry connection
        </button>
      </div>
    )
  if (!query.data) return <Navigate to="/login" replace />
  const account = query.data
  const links = [
    ["", "Overview", House],
    ["search", "Record search", Files],
    ["analytics", "Analytics studio", Activity],
    ["reports", "Report builder", Files],
    ["vault", "All documents", Files],
    ...(account.sharing_available ? [["sharing", "Family & Sharing", ShieldCheck] as const] : []),
    ...(account.roles.includes("administrator") ? [["admin", "Administration", ShieldCheck] as const] : []),
    ["vault/folders", "Folders", FolderTree],
    ["vault/favourites", "Favourites", Star],
    ["vault/recent", "Recent documents", Clock3],
    ["vault/trash", "Recycle bin", Archive],
    ["ocr", "Document understanding", Files],
    ["assets", "Assets", Archive],
    ["warranties", "Warranties", ShieldCheck],
    ["warranty-claims", "Warranty claims", Files],
    ["services", "Service history", Activity],
    ["maintenance", "Maintenance", Clock3],
    ["finance", "Finance", Clock3],
    ["reminders", "Reminders", Clock3],
    ["notifications", "Notifications", Activity],
    ["profile", "Profile", UserRound],
    ["security", "Security", ShieldCheck],
    ["sessions", "Sessions", Monitor],
    ["activity", "Activity", Activity],
  ] as const
  return (
    <div className="lv-auth lv-app">
      <header className="lv-header lv-app-header">
        <Brand />
        <div className="lv-app-tools">
          <button
            className="lv-icon lv-mobile-menu"
            type="button"
            aria-label="Toggle account navigation"
            aria-expanded={menu}
            onClick={() => setMenu(!menu)}
          >
            <Menu size={20} />
          </button>
          <BellMenu />
          <Link to="/app/search" aria-label="Search private records">
            Search
          </Link>
          <ThemeSwitch />
          <Link className="lv-profile-link" to="/app/profile">
            <UserRound size={17} aria-hidden="true" />
            <span className="lv-profile-name">
              {account.display_name}
            </span>
          </Link>
        </div>
      </header>
      <div className="lv-app-layout">
        <aside className="lv-sidebar" data-open={menu}>
          <p className="lv-kicker">Your workspace</p>
          <nav aria-label="Account navigation">
            {links.map(([path, label, Icon]) => (
              <NavLink
                key={path}
                to={path ? "/app/" + path : "/app"}
                end={!path || path === "vault"}
                onClick={() => setMenu(false)}
              >
                <Icon size={19} />
                {label}
              </NavLink>
            ))}
          </nav>
          <button
            type="button"
            className="lv-secondary lv-signout"
            disabled={action.busy}
            onClick={() =>
              void action.run(async () => {
                await write("/auth/logout")
                cache.setQueryData(["account"], null)
                cache.removeQueries({ queryKey: ["private"] })
                accountChannel?.postMessage("changed")
                navigate("/login", { replace: true })
              })
            }
          >
            <LogOut size={17} /> Sign out
          </button>
          <Notice text={action.error} />
        </aside>
        <main className="lv-app-content">
          <Outlet context={account} />
        </main>
      </div>
    </div>
  )
}

export function OverviewPage() {
  const person = useOutletContext<Account>()
  return (
    <section>
      <p className="lv-kicker">Your account</p>
      <h1>Welcome, {person.display_name}</h1>
      <p className="lv-muted">
        Manage the identity and security settings for your LifeVault account.
      </p>
      <div className="lv-grid">
        <div className="lv-panel lv-tile">
          <ShieldCheck />
          <h2>Email verified</h2>
          <p>{person.email}</p>
          <Link to="/app/profile">Manage profile</Link>
        </div>
        <div className="lv-panel lv-tile">
          <Fingerprint />
          <h2>Two-factor {person.two_factor ? "enabled" : "available"}</h2>
          <p>
            {person.two_factor
              ? "An authenticator protects new sign-ins."
              : "Add an authenticator app for an additional sign-in check."}
          </p>
          <Link to="/app/security">Open security centre</Link>
        </div>
        <div className="lv-panel lv-tile">
          <Monitor />
          <h2>Account sessions</h2>
          <p>
            Review where you're signed in and revoke sessions you don't
            recognize.
          </p>
          <Link to="/app/sessions">View sessions</Link>
        </div>
      </div>
      <VaultOverview />
    </section>
  )
}

interface Profile {
  email: string
  display_name: string
  language: string
  timezone: string
  theme: Account["theme"]
  preferred_currency: string
  notification_enabled: boolean
}
export function ProfilePage() {
  const query = useQuery({
    queryKey: ["private", "profile"],
    queryFn: ({ signal }) => read<Profile>("/users/me/profile", signal),
    retry: false,
  })
  const action = useAction()
  const cache = useQueryClient()
  return (
    <section>
      <p className="lv-kicker">Account settings</p>
      <h1>Your profile</h1>
      <Notice text={query.error ? explain(query.error) : undefined} />
      {!query.data && query.isPending && (
        <p role="status">Loading profile...</p>
      )}
      {query.data && (
        <form
          key={query.data.email}
          className="lv-panel lv-form lv-settings-form"
          onSubmit={(event) => {
            const values = formValues(event)
            void action.run(async () => {
              const profile = await write<Profile>(
                "/users/me/profile",
                {
                  ...values,
                  notification_enabled: values.notification_enabled === "on",
                },
                { authenticated: true, method: "PATCH" },
              )
              cache.setQueryData(["private", "profile"], profile)
              await cache.invalidateQueries({ queryKey: ["account"] })
              if (profile.theme === "system")
                useTheme
                  .getState()
                  .setTheme(
                    window.matchMedia("(prefers-color-scheme: dark)").matches
                      ? "dark"
                      : "light",
                  )
              else useTheme.getState().setTheme(profile.theme)
              action.setSuccess("Profile saved.")
            })
          }}
        >
          <label className="lv-field">
            Verified email
            <input value={query.data.email} readOnly />
          </label>
          <Field
            name="display_name"
            label="Display name"
            defaultValue={query.data.display_name}
          />
          <Field
            name="timezone"
            label="IANA time zone"
            defaultValue={query.data.timezone}
          />
          <div className="lv-field">
            <label htmlFor="profile-language">Language preference</label>
            <select
              id="profile-language"
              name="language"
              defaultValue={query.data.language}
            >
              <option value="en">English</option>
              <option value="hi">Hindi</option>
            </select>
          </div>
          <div className="lv-field">
            <label htmlFor="profile-theme">Theme</label>
            <select
              id="profile-theme"
              name="theme"
              defaultValue={query.data.theme}
            >
              <option value="system">System</option>
              <option value="light">Light</option>
              <option value="dark">Dark</option>
            </select>
          </div>
          <div className="lv-field">
            <label htmlFor="profile-preferred_currency">
              Currency preference
            </label>
            <select
              id="profile-preferred_currency"
              name="preferred_currency"
              defaultValue={query.data.preferred_currency}
            >
              {["USD", "INR", "EUR", "GBP", "CAD", "AUD", "JPY"].map(
                (currency) => (
                  <option key={currency}>{currency}</option>
                ),
              )}
            </select>
          </div>
          <label className="lv-check">
            <input
              type="checkbox"
              name="notification_enabled"
              defaultChecked={query.data.notification_enabled}
            />{" "}
            Save notification preference
          </label>
          <Notice text={action.error} />
          <Notice text={action.success} kind="success" />
          <Submit busy={action.busy}>Save profile</Submit>
        </form>
      )}
    </section>
  )
}

export function SecurityPage() {
  const person = useOutletContext<Account>()
  const cache = useQueryClient()
  const password = useAction()
  const factor = useAction()
  const [setup, setSetup] = useState<{
    manual_key: string
    qr_image: string
  } | null>(null)
  const [recovery, setRecovery] = useState<string[]>([])
  const refresh = () => cache.invalidateQueries({ queryKey: ["account"] })
  return (
    <section>
      <p className="lv-kicker">Protection</p>
      <h1>Security centre</h1>
      <p className="lv-muted">
        Email verified. Two-factor authentication{" "}
        {person.two_factor ? "enabled" : "off"}
      </p>
      <div className="lv-grid">
        <form
          className="lv-panel lv-form lv-settings-form"
          onSubmit={(event) => {
            const form = event.currentTarget
            const values = formValues(event)
            void password.run(async () => {
              await write(
                "/auth/change-password",
                { ...values, code: values.code || null },
                { authenticated: true },
              )
              form.reset()
              await refresh()
              password.setSuccess(
                "Password updated. Other sessions have ended.",
              )
            })
          }}
        >
          <h2>Change password</h2>
          <PasswordField
            name="current_password"
            label="Current password"
            mode="current-password"
          />
          <PasswordField name="password" label="New password" strength />
          <PasswordField name="confirm_password" label="Confirm new password" />
          {person.two_factor && <CodeField label="Authenticator code" />}
          <Notice text={password.error} />
          <Notice text={password.success} kind="success" />
          <Submit busy={password.busy}>Update password</Submit>
        </form>
        <section className="lv-panel lv-settings-form">
          <h2>Two-factor authentication</h2>
          <p className="lv-muted">
            Use an authenticator app. Sensitive changes require a fresh sign-in
            and your current password.
          </p>
          {setup && !person.two_factor ? (
            <form
              className="lv-form"
              onSubmit={(event) => {
                const values = formValues(event)
                void factor.run(async () => {
                  const result = await write<{ recovery_codes: string[] }>(
                    "/auth/2fa/confirm",
                    { code: values.code },
                    { authenticated: true },
                  )
                  setRecovery(result.recovery_codes)
                  setSetup(null)
                  await refresh()
                })
              }}
            >
              <img
                className="lv-qr"
                src={setup.qr_image}
                alt="Authenticator setup QR code"
              />
              <p className="lv-manual">
                Manual setup key <code>{setup.manual_key}</code>
              </p>
              <CodeField label="Code from your authenticator" />
              <Submit busy={factor.busy}>Confirm setup</Submit>
              <button
                type="button"
                className="lv-secondary"
                onClick={() => setSetup(null)}
              >
                Close setup
              </button>
            </form>
          ) : (
            <form
              className="lv-form"
              onSubmit={(event) => {
                const selected =
                  (event.nativeEvent as SubmitEvent).submitter?.getAttribute(
                    "value",
                  ) ?? "setup"
                const form = event.currentTarget
                const values = formValues(event)
                void factor.run(async () => {
                  const result = await write<{
                    manual_key?: string
                    qr_image?: string
                    recovery_codes?: string[]
                  }>(
                    "/auth/2fa/" + selected,
                    { ...values, code: values.code || null },
                    { authenticated: true },
                  )
                  form.reset()
                  if (result.manual_key && result.qr_image)
                    setSetup({
                      manual_key: result.manual_key,
                      qr_image: result.qr_image,
                    })
                  if (result.recovery_codes) setRecovery(result.recovery_codes)
                  if (selected === "disable") {
                    setRecovery([])
                    factor.setSuccess("Two-factor authentication disabled.")
                  }
                  await refresh()
                })
              }}
            >
              <PasswordField
                name="current_password"
                label="Current password"
                mode="current-password"
              />
              {person.two_factor && <CodeField label="Authenticator code" />}
              {!person.two_factor ? (
                <Submit busy={factor.busy}>Set up authenticator</Submit>
              ) : (
                <>
                  <button
                    className="lv-secondary"
                    type="submit"
                    value="recovery-codes/regenerate"
                    disabled={factor.busy}
                  >
                    Regenerate recovery codes
                  </button>
                  <button
                    className="lv-secondary lv-danger"
                    type="submit"
                    value="disable"
                    disabled={factor.busy}
                  >
                    Disable two-factor authentication
                  </button>
                </>
              )}
            </form>
          )}
          <Notice text={factor.error} />
          <Notice text={factor.success} kind="success" />
          {recovery.length > 0 && (
            <div className="lv-recovery">
              <h3>Save your recovery codes</h3>
              <p>Each code can be used once. These are shown only now.</p>
              <ul>
                {recovery.map((code) => (
                  <li key={code}>
                    <code>{code}</code>
                  </li>
                ))}
              </ul>
              <button
                type="button"
                className="lv-secondary"
                onClick={() => setRecovery([])}
              >
                I saved my codes
              </button>
            </div>
          )}
        </section>
      </div>
      <p className="lv-switch">
        <Link to="/app/sessions">Manage sessions and sign out of devices</Link>
      </p>
    </section>
  )
}

interface Device {
  id: string
  current: boolean
  device: string
  created_at: string
  last_activity_at: string
  expires_at: string
}
const localTime = (date: string) => new Date(date).toLocaleString()
export function SessionsPage() {
  const action = useAction()
  const query = useQuery({
    queryKey: ["private", "sessions"],
    queryFn: ({ signal }) => read<Device[]>("/auth/sessions", signal),
    retry: false,
  })
  const cache = useQueryClient()
  const navigate = useNavigate()
  function revoke(path: string, method: string, endsHere: boolean) {
    void action.run(async () => {
      await write(path, undefined, { authenticated: true, method })
      if (endsHere) {
        cache.setQueryData(["account"], null)
        cache.removeQueries({ queryKey: ["private"] })
        accountChannel?.postMessage("changed")
        navigate("/login", { replace: true })
      } else {
        action.setSuccess("Selected sessions ended.")
        await query.refetch()
      }
    })
  }
  return (
    <section>
      <p className="lv-kicker">Signed-in devices</p>
      <h1>Active sessions</h1>
      <p className="lv-muted">
        Device labels are approximate browser descriptions.
      </p>
      <Notice text={query.error ? explain(query.error) : action.error} />
      <Notice text={action.success} kind="success" />
      {query.isPending && <p role="status">Loading sessions...</p>}
      <ul className="lv-list">
        {query.data?.map((device) => (
          <li className="lv-panel lv-list-item" key={device.id}>
            <div>
              <h2>
                {device.device}
                {device.current ? " / Current session" : ""}
              </h2>
              <p>Signed in {localTime(device.created_at)}</p>
              <p>
                Last activity {localTime(device.last_activity_at)}. Expires{" "}
                {localTime(device.expires_at)}
              </p>
            </div>
            <button
              className="lv-secondary"
              type="button"
              disabled={action.busy}
              onClick={() =>
                revoke("/auth/sessions/" + device.id, "DELETE", device.current)
              }
            >
              End session
            </button>
          </li>
        ))}
      </ul>
      <div className="lv-form-links">
        <button
          className="lv-secondary"
          type="button"
          disabled={action.busy}
          onClick={() => revoke("/auth/logout-others", "POST", false)}
        >
          Sign out other devices
        </button>
        <button
          className="lv-secondary lv-danger"
          type="button"
          disabled={action.busy}
          onClick={() => revoke("/auth/logout-all", "POST", true)}
        >
          Sign out everywhere
        </button>
      </div>
    </section>
  )
}

interface EventEntry {
  event: string
  outcome: string
  created_at: string
}
export function ActivityPage() {
  const query = useQuery({
    queryKey: ["private", "activity"],
    queryFn: ({ signal }) =>
      read<EventEntry[]>("/users/me/security-activity", signal),
    retry: false,
  })
  return (
    <section>
      <p className="lv-kicker">Account history</p>
      <h1>Security activity</h1>
      <p className="lv-muted">Recent security actions for this account.</p>
      {query.isPending && <p role="status">Loading activity...</p>}
      <Notice text={(query.error && explain(query.error)) || undefined} />
      {query.data?.length === 0 && (
        <p className="lv-panel lv-tile">No account activity yet.</p>
      )}
      <ul className="lv-list">
        {query.data?.map((entry, index) => (
          <li
            className="lv-panel lv-list-item"
            key={entry.created_at + entry.event + index}
          >
            <div>
              <h2>{entry.event.replaceAll("_", " ")}</h2>
              <p>
                {entry.outcome} / {localTime(entry.created_at)}
              </p>
            </div>
            <Activity size={20} aria-hidden="true" />
          </li>
        ))}
      </ul>
    </section>
  )
}
