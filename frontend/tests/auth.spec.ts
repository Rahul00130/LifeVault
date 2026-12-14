import { createHmac, randomUUID } from "node:crypto"
import { readdir, readFile } from "node:fs/promises"
import { join } from "node:path"
import { expect, test } from "@playwright/test"

const enabled = process.env.LIFEVAULT_AUTH_E2E === "1"
const mail = process.env.AUTH_MAIL_DIRECTORY ?? ""
const password = "Synthetic river stones gather under starlight"
const resetPassword = "Evening lanterns keep warm winter stories"

function code(base32: string) {
  const alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567"
  let bits = ""
  for (const c of base32)
    bits += alphabet.indexOf(c).toString(2).padStart(5, "0")
  const key = Buffer.from(
    Array.from({ length: Math.floor(bits.length / 8) }, (_, i) =>
      parseInt(bits.slice(i * 8, i * 8 + 8), 2),
    ),
  )
  const clock = Buffer.alloc(8)
  clock.writeBigUInt64BE(BigInt(Math.floor(Date.now() / 30000)))
  const digest = createHmac("sha1", key).update(clock).digest()
  const offset = (digest.at(-1) ?? 0) & 15
  return ((digest.readUInt32BE(offset) & 0x7fffffff) % 1000000)
    .toString()
    .padStart(6, "0")
}

async function captured(address: string, subject: string) {
  let token: string | undefined
  await expect
    .poll(
      async () => {
        const files = await readdir(mail).catch(() => [])
        for (const f of files) {
          const body = (await readFile(join(mail, f), "utf8"))
            .replace(/=\r?\n/g, "")
            .replace(/=3D/g, "=")
          if (body.includes(address) && body.includes(subject))
            token = body.match(/#token=([A-Za-z0-9_-]{43})/)?.[1]
        }
        return Boolean(token)
      },
      { timeout: 10000 },
    )
    .toBe(true)
  return token
}

test("real account lifecycle, profile, rotation, recovery and authenticator", async ({
  page,
  context,
}, testInfo) => {
  test.skip(
    !enabled,
    "Requires the explicitly isolated PostgreSQL authentication harness",
  )
  test.setTimeout(180000)
  const database = process.env.DATABASE_URL
  if (!database || !new URL(database).pathname.startsWith("/lifevault_test_")) {
    throw new Error(
      "Account browser tests require an isolated LifeVault database",
    )
  }
  const email = `${randomUUID()}@example.invalid`
  await page.goto("/app")
  await expect(page).toHaveURL(/\/login$/)
  await page.goto("/")
  await page.getByRole("link", { name: "Create account" }).click()
  await page.screenshot({
    path: testInfo.outputPath("registration.png"),
    fullPage: true,
  })
  await page.getByLabel("Display name").fill("Synthetic Vault")
  await page.getByLabel("Email address").fill(email)
  await page.getByLabel("Password", { exact: true }).fill(password)
  await page.getByLabel("Confirm password").fill(password)
  await page.getByRole("checkbox").check()
  await page.getByRole("button", { name: "Create account" }).click()
  await expect(page).toHaveURL(/verify-pending/)
  await page.goto(
    "/verify-email#token=" + (await captured(email, "Verify your email")),
  )
  await page.getByRole("button", { name: "Verify email" }).click()
  await expect(page.getByRole("status")).toHaveText(/Email verified/)
  await page.getByRole("link", { name: "Continue to sign in" }).click()
  await page.getByLabel("Email address").fill(email)
  await page.getByLabel("Password", { exact: true }).fill(password)
  const captureTiming = process.env.LIFEVAULT_DASHBOARD_TIMING === "1"
  const timings = new Map<string, number[]>()
  if (captureTiming) {
    page.on("requestfinished", (request) => {
      const path = new URL(request.url()).pathname
      if (
        !/^\/api\/v1\/(auth\/(login|me|refresh)|dashboard\/[a-z]+)$/.test(path)
      )
        return
      const duration = request.timing().responseEnd
      if (duration >= 0)
        timings.set(path, [...(timings.get(path) ?? []), Math.round(duration)])
    })
  }
  const signedInAt = Date.now()
  await page.getByRole("button", { name: "Sign in", exact: true }).click()
  await expect(
    page.getByRole("heading", { name: "Welcome, Synthetic Vault" }),
  ).toBeVisible()
  if (process.env.LIFEVAULT_DASHBOARD_E2E === "1") {
    await expect(
      page.getByRole("heading", { name: "Document vault", exact: true }),
    ).toBeVisible()
    await expect(page.getByText("No active documents.")).toBeVisible()
    const coldVault = Date.now() - signedInAt
    if (captureTiming) {
      const warm = []
      for (let sample = 0; sample < 3; sample++) {
        const navigation = page.getByRole("navigation", {
          name: "Account navigation",
        })
        await navigation
          .getByRole("link", { name: "Profile", exact: true })
          .click()
        await expect(page).toHaveURL(/\/app\/profile/)
        const start = Date.now()
        await navigation
          .getByRole("link", { name: "Overview", exact: true })
          .click()
        await expect(page).toHaveURL(/\/app$/)
        const route = Date.now() - start
        await expect(
          page.getByRole("heading", { name: "Welcome, Synthetic Vault" }),
        ).toBeVisible()
        const meaningful = Date.now() - start
        await expect(page.getByText("No active documents.")).toBeVisible()
        const vault = Date.now() - start
        await expect(page.locator(".lv-dashboard-widget [role=status]")).toHaveCount(0)
        warm.push({ route, meaningful, vault, settled: Date.now() - start })
      }
      console.log(
        "Warm dashboard navigation samples (ms)",
        JSON.stringify(warm),
      )
    }
    if (captureTiming) {
      console.log("Dashboard sign-in to vault visibility (ms)", coldVault)
      console.log(
        "Browser request durations (ms)",
        JSON.stringify(Object.fromEntries(timings)),
      )
      const scripts = await page.evaluate(() => performance.getEntriesByType("resource")
        .filter((entry) => /\/assets\/(page-|spending-chart-).*\.js$/.test(new URL(entry.name).pathname))
        .map((entry) => Math.round(entry.duration)))
      console.log("Dashboard route and chart script resource durations (ms)", JSON.stringify(scripts))
    }
    if (process.env.LIFEVAULT_DASHBOARD_RESPONSIVE === "1") {
      const viewport = page.viewportSize()
      for (const width of [360, 390, 768, 1024, 1366, 1920]) {
        await page.setViewportSize({ width, height: 900 })
        await expect(
          page.getByRole("heading", { name: "Document vault" }),
        ).toBeVisible()
        expect(
          await page.evaluate(() => ({
            viewport: window.innerWidth,
            overflow:
              document.documentElement.scrollWidth >
              document.documentElement.clientWidth,
          })),
        ).toEqual({ viewport: width, overflow: false })
      }
      if (viewport) await page.setViewportSize(viewport)
      await page.getByText("Upcoming responsibilities", { exact: true }).click()
      await page.getByLabel("Responsibility range").selectOption("90")
      await expect(
        page.getByText("No matching source deadlines."),
      ).toBeVisible()
      await page.getByText("Upcoming responsibilities", { exact: true }).click()
    }
    if (process.env.LIFEVAULT_DASHBOARD_RESPONSIVE === "1") {
      const origin = new URL(page.url()).origin
      const csrf = await page.request.get("/api/v1/auth/csrf")
      expect(csrf.ok()).toBeTruthy()
      const headers = {
        Origin: origin,
        "X-CSRF-Token": (await csrf.json()).csrf,
      }
      const catalog = await page.request.get("/api/v1/finance/catalog")
      expect(catalog.ok()).toBeTruthy()
      const summary = await page.request.get("/api/v1/dashboard/summary")
      const today = (await summary.json()).date
      const refs = await catalog.json()
      for (const currency of ["INR", "USD"]) {
        const expense = await page.request.post("/api/v1/finance/expenses", {
          headers,
          data: {
            request_id: randomUUID(),
            title: "Synthetic chart expense",
            currency,
            amount: "12",
            occurred_on: today,
            category_id: refs.expenses[0].id,
          },
        })
        expect(expense.status()).toBe(201)
      }
      const asset = await page.request.post("/api/v1/assets", {
        headers,
        data: {
          request_id: randomUUID(),
          name: "Synthetic missing model",
          brand: "Fixture",
        },
      })
      expect(asset.status()).toBe(201)
      await page.reload()
      await page
        .getByRole("combobox", { name: "Currency", exact: true })
        .selectOption("USD")
      await page
        .getByLabel("Chart view")
        .selectOption("Net spending by category")
      await expect(
        page.getByText("Net spending by category in USD", { exact: true }),
      ).toBeVisible()
      const insight = page
        .getByRole("listitem")
        .filter({ hasText: "Review asset information" })
      await insight
        .getByRole("button", { name: "Dismiss", exact: true })
        .click()
      await expect(
        page.getByText("Dismissed insights", { exact: true }),
      ).toBeVisible()
      await page.reload()
      await page.getByText("Dismissed insights", { exact: true }).click()
      await insight
        .getByRole("button", { name: "Restore", exact: true })
        .click()
      await expect(
        insight.getByRole("button", { name: "Dismiss", exact: true }),
      ).toBeVisible()
    }
    await page.getByText("Customize dashboard", { exact: true }).click()
    await page
      .getByRole("combobox", { name: "Layout preset" })
      .selectOption("minimal")
    const saved = page.waitForResponse(
      (r) =>
        r.url().endsWith("/api/v1/dashboard/layout") &&
        r.request().method() === "PUT",
    )
    await page.getByRole("button", { name: "Save layout", exact: true }).click()
    expect((await saved).ok()).toBeTruthy()
    await page.reload()
    await expect(
      page.getByRole("heading", { name: "Calendar and agenda" }),
    ).toBeVisible()
    await expect(
      page.getByRole("heading", { name: "Document vault", exact: true }),
    ).toHaveCount(0)
    await page
      .getByRole("button", { name: "Conceal dashboard details" })
      .click()
    await expect(
      page.getByRole("heading", { name: "Welcome to LifeVault" }),
    ).toBeVisible()
    await expect(
      page.getByRole("heading", { name: "Calendar and agenda" }),
    ).toHaveCount(0)
    await page
      .getByRole("button", { name: "Show private dashboard details" })
      .click()
    await page.keyboard.press("Control+k")
    const palette = page.getByRole("dialog", { name: "Quick navigation" })
    await expect(palette).toBeVisible()
    await palette.getByLabel("Find a page").fill("security")
    await expect(
      palette.getByRole("link", { name: "Account security" }),
    ).toBeVisible()
    await page.keyboard.press("Escape")
    await expect(palette).not.toBeVisible()
  }
  await page.screenshot({ path: testInfo.outputPath("account-light.png") })
  await page.getByRole("link", { name: "Profile", exact: true }).click()
  await page.getByLabel("Display name").fill("Verified Synthetic")
  await page.getByLabel("Theme", { exact: true }).selectOption("dark")
  await page.getByRole("button", { name: "Save profile" }).click()
  await expect(page.getByRole("status")).toHaveText("Profile saved.")
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark")
  await context.clearCookies({ name: "lv_access" })
  await page.reload()
  await expect(page.getByLabel("Display name")).toHaveValue(
    "Verified Synthetic",
  )
  await page.getByRole("button", { name: "Sign out", exact: true }).click()
  await page.getByRole("link", { name: "Forgot password?" }).click()
  const reset = page.getByRole("region", { name: "Reset your password" })
  await expect(
    reset.getByRole("heading", { name: "Reset your password" }),
  ).toBeVisible()
  await reset.getByLabel("Email address").fill(email)
  await page.getByRole("button", { name: "Request reset link" }).click()
  await expect(page.getByRole("status")).toHaveText(/reset email was requested/)
  await page.goto(
    "/reset-password#token=" + (await captured(email, "Reset your password")),
  )
  await page.getByLabel("New password", { exact: true }).fill(resetPassword)
  await page.getByLabel("Confirm new password").fill(resetPassword)
  await page.getByRole("button", { name: "Set new password" }).click()
  await page.getByRole("link", { name: "Continue to sign in" }).click()
  await page.getByLabel("Email address").fill(email)
  await page.getByLabel("Password", { exact: true }).fill(resetPassword)
  await page.getByRole("button", { name: "Sign in", exact: true }).click()
  await page.getByRole("link", { name: "Security", exact: true }).click()
  const two = page
    .locator("section")
    .filter({
      has: page.getByRole("heading", {
        name: "Two-factor authentication",
        exact: true,
      }),
    })
    .filter({ has: page.getByRole("button", { name: "Set up authenticator" }) })
    .last()
  await two.getByLabel("Current password").fill(resetPassword)
  await page.getByRole("button", { name: "Set up authenticator" }).click()
  await expect(page.getByAltText("Authenticator setup QR code")).toBeVisible()
  const secret =
    (await page.locator(".lv-manual code").textContent())?.trim() ?? ""
  await page.getByLabel("Code from your authenticator").fill(code(secret))
  await page.getByRole("button", { name: "Confirm setup" }).click()
  const recovery =
    (await page.locator(".lv-recovery code").first().textContent())?.trim() ??
    ""
  await page.getByRole("button", { name: "I saved my codes" }).click()
  await page.getByRole("button", { name: "Sign out", exact: true }).click()
  await page.getByLabel("Email address").fill(email)
  await page.getByLabel("Password", { exact: true }).fill(resetPassword)
  await page.getByRole("button", { name: "Sign in", exact: true }).click()
  await expect(page).toHaveURL(/\/challenge$/)
  await page.getByRole("button", { name: "Use a recovery code" }).click()
  await page.getByLabel("Recovery code", { exact: true }).fill(recovery)
  await page.getByRole("button", { name: "Verify and sign in" }).click()
  await expect(
    page.getByRole("heading", { name: "Welcome, Verified Synthetic" }),
  ).toBeVisible()
  await page.setViewportSize({ width: 390, height: 844 })
  await page.getByRole("button", { name: "Toggle account navigation" }).click()
  await page.getByRole("link", { name: "Sessions", exact: true }).click()
  await expect(
    page.getByRole("heading", { name: "Active sessions" }),
  ).toBeVisible()
  await page.screenshot({
    path: testInfo.outputPath("sessions-mobile-dark.png"),
  })
  await page.getByRole("button", { name: "Sign out everywhere" }).click()
  await expect(page).toHaveURL(/\/login$/)
})
