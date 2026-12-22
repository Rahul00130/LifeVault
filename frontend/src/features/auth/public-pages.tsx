import { useEffect, useState } from "react"
import { Link, Navigate, useLocation, useNavigate } from "react-router"
import { useQueryClient } from "@tanstack/react-query"
import { CheckCircle2, KeyRound, Mail } from "lucide-react"
import { z } from "zod"
import {
  accountChannel,
  AuthError,
  pendingChallenge,
  write,
} from "@/services/auth"
import {
  AuthLayout,
  CodeField,
  Field,
  formValues,
  Notice,
  PasswordField,
  Submit,
  useAction,
} from "./components"

const credentials = z.object({
  email: z.string().trim().email(),
  password: z.string().min(1).max(128),
})
const enrollment = credentials.extend({
  display_name: z.string().trim().min(1).max(80),
  password: z.string().min(15).max(128),
  confirm_password: z.string().min(15).max(128),
  accept_terms: z.literal("on"),
})
function valid<S extends z.ZodType>(validator: S, value: unknown): z.output<S> {
  const result = validator.safeParse(value)
  if (!result.success)
    throw new Error("Check the highlighted fields and try again.")
  return result.data
}

function useSignedIn() {
  const navigate = useNavigate()
  const cache = useQueryClient()
  return () => {
    void cache.invalidateQueries({ queryKey: ["account"] })
    accountChannel?.postMessage("changed")
    navigate("/app", { replace: true })
  }
}

export function LoginPage() {
  const action = useAction()
  const navigate = useNavigate()
  const signedIn = useSignedIn()
  return (
    <AuthLayout
      title="Welcome back"
      description={
        import.meta.env.DEV && import.meta.env.VITE_LIFEVAULT_MODE === "demo"
          ? "Use demo@example.invalid. Copy the demo password in PowerShell with .\\scripts\\demo-login.ps1"
          : "Sign in to your LifeVault account."
      }
    >
      <form
        className="lv-form"
        onSubmit={(event) => {
          const values = formValues(event)
          void action.run(async () => {
            const result = await write<{ status: string; challenge?: string }>(
              "/auth/login",
              valid(credentials, values),
            )
            if (result.status === "factor_required" && result.challenge) {
              pendingChallenge(result.challenge)
              navigate("/challenge")
            } else signedIn()
          })
        }}
      >
        <Field
          name="email"
          label="Email address"
          type="email"
          autoComplete="username"
        />
        <PasswordField
          name="password"
          label="Password"
          mode="current-password"
        />
        <div className="lv-form-links">
          <Link to="/forgot-password">Forgot password?</Link>
          <Link to="/verify-pending">Verify email</Link>
        </div>
        <Notice text={action.error} />
        <Submit busy={action.busy}>Sign in</Submit>
      </form>
      <p className="lv-switch">
        New to LifeVault? <Link to="/register">Create an account</Link>
      </p>
    </AuthLayout>
  )
}

export function RegisterPage() {
  const action = useAction()
  const navigate = useNavigate()
  return (
    <AuthLayout
      title="Create your vault"
      description="Set up your LifeVault account and verify your email."
    >
      <form
        className="lv-form"
        onSubmit={(event) => {
          const values = formValues(event)
          void action.run(async () => {
            const input = valid(enrollment, values)
            if (input.password !== input.confirm_password)
              throw new Error("Your passwords do not match.")
            await write("/auth/register", { ...input, accept_terms: true })
            navigate("/verify-pending", {
              state: { email: input.email, sent: true },
            })
          })
        }}
      >
        <Field name="display_name" label="Display name" autoComplete="name" />
        <Field
          name="email"
          label="Email address"
          type="email"
          autoComplete="email"
        />
        <PasswordField name="password" label="Password" strength />
        <PasswordField name="confirm_password" label="Confirm password" />
        <label className="lv-check">
          <input type="checkbox" name="accept_terms" required />
          <span>
            I accept the{" "}
            <Link to="/notice">development terms and privacy notice</Link>.
          </span>
        </label>
        <Notice text={action.error} />
        <Submit busy={action.busy}>Create account</Submit>
      </form>
      <p className="lv-switch">
        Already have an account? <Link to="/login">Sign in</Link>
      </p>
    </AuthLayout>
  )
}

export function VerifyPendingPage() {
  const action = useAction()
  const location = useLocation()
  const [deadline, setDeadline] = useState(() =>
    location.state?.sent ? Date.now() + 60000 : 0,
  )
  const [clock, setClock] = useState(Date.now)
  useEffect(() => {
    if (!deadline) return
    const timer = window.setInterval(() => setClock(Date.now()), 1000)
    return () => window.clearInterval(timer)
  }, [deadline])
  const remaining = Math.max(0, Math.ceil((deadline - clock) / 1000))
  return (
    <AuthLayout
      title="Check your inbox"
      description="Open the LifeVault verification link. It confirms you can access this email address."
    >
      <div className="lv-message">
        <Mail size={23} />{" "}
        <span>
          For local development, open the captured message in the private mail
          folder configured by your workspace owner.
        </span>
      </div>
      <form
        className="lv-form"
        onSubmit={(event) => {
          const { email } = formValues(event)
          void action.run(async () => {
            try {
              const result = await write<{ retry_after: number }>(
                "/auth/resend-verification",
                { email },
              )
              setDeadline(Date.now() + result.retry_after * 1000)
              setClock(Date.now())
              action.setSuccess(
                "If verification is still needed, a new email was requested.",
              )
            } catch (error) {
              if (error instanceof AuthError && error.status === 429) {
                setDeadline(Date.now() + (error.retryAfter || 60) * 1000)
                setClock(Date.now())
              }
              throw error
            }
          })
        }}
      >
        <Field
          name="email"
          label="Email address"
          type="email"
          defaultValue={location.state?.email}
        />
        <Notice text={action.success} kind="success" />
        <Notice text={action.error} />
        <Submit busy={action.busy || remaining > 0}>
          {remaining ? `Resend in ${remaining}s` : "Resend verification email"}
        </Submit>
      </form>
      <p className="lv-switch">
        <Link to="/login">Back to sign in</Link>
      </p>
    </AuthLayout>
  )
}

function useFragmentToken() {
  const [token] = useState(() =>
    new URLSearchParams(window.location.hash.slice(1)).get("token"),
  )
  useEffect(() => {
    if (window.location.hash)
      window.history.replaceState(
        window.history.state,
        "",
        window.location.pathname + window.location.search,
      )
  }, [])
  return token
}

export function VerifyPage() {
  const token = useFragmentToken()
  const action = useAction()
  return (
    <AuthLayout
      title="Verify your email"
      description="Confirm this link to activate your LifeVault account."
    >
      {!token && (
        <Notice text="This verification link is incomplete. Request a fresh one." />
      )}
      <Notice text={action.error} />
      <Notice kind="success" text={action.success} />
      {token && !action.success && (
        <form
          className="lv-form"
          onSubmit={(event) => {
            event.preventDefault()
            void action.run(async () => {
              const reply = await write<{ status: string }>(
                "/auth/verify-email",
                { token },
              )
              action.setSuccess(
                reply.status === "already_verified"
                  ? "Your email is already verified."
                  : "Email verified. You can now sign in.",
              )
            })
          }}
        >
          <Submit busy={action.busy}>Verify email</Submit>
        </form>
      )}
      <p className="lv-switch">
        <Link to={action.success ? "/login" : "/verify-pending"}>
          {action.success ? "Continue to sign in" : "Request another link"}
        </Link>
      </p>
    </AuthLayout>
  )
}

export function ForgotPage() {
  const action = useAction()
  return (
    <AuthLayout
      title="Reset your password"
      description="Enter your email and follow the secure link in the message."
    >
      <form
        className="lv-form"
        onSubmit={(event) => {
          const { email } = formValues(event)
          void action.run(async () => {
            await write("/auth/forgot-password", { email })
            action.setSuccess(
              "If the account is eligible, a reset email was requested. Check your inbox or local capture.",
            )
          })
        }}
      >
        <Field
          name="email"
          label="Email address"
          type="email"
          autoComplete="email"
        />
        <Notice text={action.error} />
        <Notice text={action.success} kind="success" />
        <Submit busy={action.busy}>Request reset link</Submit>
      </form>
      <p className="lv-switch">
        <Link to="/login">Back to sign in</Link>
      </p>
    </AuthLayout>
  )
}

export function ResetPage() {
  const token = useFragmentToken()
  const action = useAction()
  const navigate = useNavigate()
  return (
    <AuthLayout
      title="Choose a new password"
      description="Existing sessions will end when your password changes."
    >
      {!token && (
        <Notice text="This reset link is incomplete. Request a fresh one." />
      )}
      {token && (
        <form
          className="lv-form"
          onSubmit={(event) => {
            const values = formValues(event)
            void action.run(async () => {
              if (values.password !== values.confirm_password)
                throw new Error("Your passwords do not match.")
              await write("/auth/reset-password", { ...values, token })
              navigate("/reset-success", {
                replace: true,
                state: { completed: true },
              })
            })
          }}
        >
          <PasswordField name="password" label="New password" strength />
          <PasswordField name="confirm_password" label="Confirm new password" />
          <Notice text={action.error} />
          <Submit busy={action.busy}>Set new password</Submit>
        </form>
      )}
      <p className="lv-switch">
        <Link to="/forgot-password">Request a new link</Link>
      </p>
    </AuthLayout>
  )
}

export function ResetSuccessPage() {
  const location = useLocation()
  if (!location.state?.completed) return <Navigate to="/login" replace />
  return (
    <AuthLayout
      title="Password updated"
      description="Use your new password on the next sign-in."
    >
      <div className="lv-message">
        <CheckCircle2 size={22} /> Existing sessions have ended.
      </div>
      <Link className="lv-primary" to="/login">
        Continue to sign in
      </Link>
    </AuthLayout>
  )
}

export function ChallengePage() {
  const action = useAction()
  const signIn = useSignedIn()
  const [recovery, setRecovery] = useState(false)
  const token = pendingChallenge()
  if (!token) return <Navigate to="/login" replace />
  return (
    <AuthLayout
      title="Verify it's you"
      description="Enter an authenticator code or an unused recovery code."
    >
      <div className="lv-message">
        <KeyRound size={22} /> Two-factor authentication is enabled for this
        account.
      </div>
      <form
        className="lv-form"
        onSubmit={(event) => {
          const { code } = formValues(event)
          void action.run(async () => {
            await write("/auth/2fa/challenge", {
              challenge: token,
              code: code?.trim(),
            })
            pendingChallenge("")
            signIn()
          })
        }}
      >
        <CodeField
          label={recovery ? "Recovery code" : "Six-digit authenticator code"}
        />
        <Notice text={action.error} />
        <Submit busy={action.busy}>Verify and sign in</Submit>
      </form>
      <p className="lv-switch">
        <button
          className="lv-text-button"
          type="button"
          onClick={() => setRecovery(!recovery)}
        >
          {recovery ? "Use an authenticator app" : "Use a recovery code"}
        </button>
      </p>
      <p className="lv-switch">
        <Link to="/login">Back to sign in</Link>
      </p>
    </AuthLayout>
  )
}

export function NoticePage() {
  return (
    <AuthLayout
      title="Development notice"
      description="Privacy and usage terms for this development workspace."
    >
      <p className="lv-muted">
        Use synthetic data only. LifeVault stores the email, display name and
        settings you give it, alongside credential hashes and security activity
        needed to operate your account. The configured email provider receives
        account notifications. Local capture stores them on this machine.
      </p>
      <p className="lv-muted">
        This build supports account access and settings. Document upload and
        encryption features are planned. Contact the workspace maintainer to
        remove development data.
      </p>
      <p className="lv-switch">
        <Link to="/register">Return to registration</Link>
      </p>
    </AuthLayout>
  )
}
