import { randomUUID } from "node:crypto"
import { readdir, readFile } from "node:fs/promises"
import { join } from "node:path"
import { expect, test } from "@playwright/test"

const enabled = process.env.LIFEVAULT_DISCOVERY_E2E === "1"

test("universal search, analytics studio, report downloads and privacy mode", async ({
  page,
}, info) => {
  test.skip(
    !enabled,
    "Requires an isolated disposable PostgreSQL test environment",
  )
  const url = process.env.DATABASE_URL
  if (!url || !new URL(url).pathname.startsWith("/lifevault_test_")) {
    throw new Error(
      "Discovery browser tests require an isolated lifevault_test_ database",
    )
  }
  test.setTimeout(240_000)
  const email = `${randomUUID()}@example.invalid`
  const password = "Synthetic river stones gather under starlight"

  await page.goto("/register")
  await page.getByLabel("Display name").fill("Synthetic Discovery Owner")
  await page.getByLabel("Email address").fill(email)
  await page.getByLabel("Password", { exact: true }).fill(password)
  await page.getByLabel("Confirm password").fill(password)
  await page.getByRole("checkbox").check()
  await page.getByRole("button", { name: "Create account" }).click()
  await expect(page).toHaveURL(/verify-pending/)

  const directory = process.env.AUTH_MAIL_DIRECTORY ?? ""
  let token: string | undefined
  await expect
    .poll(async () => {
      for (const file of await readdir(directory).catch(() => [])) {
        const raw = (await readFile(join(directory, file), "utf8"))
          .replace(/=\r?\n/g, "")
          .replace(/=3D/g, "=")
        if (raw.includes(email) && raw.includes("Verify your email"))
          token = raw.match(/#token=([A-Za-z0-9_-]{43})/)?.[1]
      }
      return Boolean(token)
    })
    .toBe(true)

  await page.goto("/verify-email#token=" + token)
  await page.getByRole("button", { name: "Verify email" }).click()
  await page.getByRole("link", { name: "Continue to sign in" }).click()
  await page.getByLabel("Email address").fill(email)
  await page.getByLabel("Password", { exact: true }).fill(password)
  await page.getByRole("button", { name: "Sign in", exact: true }).click()
  await expect(
    page.getByRole("heading", { name: /Welcome, Synthetic Discovery Owner/ }),
  ).toBeVisible()

  // Seed synthetic expense + bill via real UI
  await page.goto("/app/expenses")
  const today = new Date().toISOString().slice(0, 10)

  const expenseForm = page.locator("form").filter({
    has: page.getByRole("button", {
      name: "Create record",
      exact: true,
    }),
  })

  await expect(expenseForm).toHaveCount(1)

  await expenseForm.getByLabel("Title", { exact: true })
    .fill("Synthetic Laptop Service")

  await expenseForm.getByRole("combobox", {
    name: "Category",
    exact: true,
  }).selectOption({ label: "Housing" })

  await expenseForm.getByLabel("Amount", { exact: true })
    .fill("250.00")

  await expenseForm.getByLabel("Currency code", { exact: true })
    .fill("INR")

  await expenseForm.getByLabel("Expense date", { exact: true })
    .fill(today)

  await expenseForm.getByRole("button", {
    name: "Create record",
    exact: true,
  }).click()

  await expect(page.getByText("Synthetic Laptop Service")).toBeVisible()

  await page.goto("/app/bills")

  const billForm = page.locator("form").filter({
    has: page.getByRole("button", {
      name: "Create record",
      exact: true,
    }),
  })

  await expect(billForm).toHaveCount(1)

  await billForm.getByLabel("Title", { exact: true })
    .fill("Synthetic Power Utility")

  await billForm.getByRole("combobox", {
    name: "Category",
    exact: true,
  }).selectOption({ label: "Electricity" })

  await billForm.getByLabel("Amount", { exact: true })
    .fill("800.00")

  await billForm.getByLabel("Currency code", { exact: true })
    .fill("INR")

  await billForm.getByLabel("Due on", { exact: true })
    .fill(today)

  await billForm.getByRole("button", {
    name: "Create record",
    exact: true,
  }).click()

  await expect(page.getByText("Synthetic Power Utility")).toBeVisible()

// Ctrl+K remains functional and Ctrl+/ opens /app/search
  await page.goto("/app")

  await expect(page).toHaveURL(/\/app\/?$/)

  await expect(
    page.getByRole("heading", {
      name: /Welcome, Synthetic Discovery Owner/,
    }),
  ).toBeVisible()

  await expect(
    page.getByRole("button", {
      name: "Quick navigation (Ctrl+K)",
      exact: true,
    }),
  ).toBeVisible()

  await page.keyboard.press("Control+k")
  const palette = page.getByRole("dialog", { name: "Quick navigation" })
  await expect(palette).toBeVisible()
  await page.keyboard.press("Escape")
  await expect(palette).not.toBeVisible()

  await page.keyboard.press("Control+/")
  await expect(page).toHaveURL(/\/app\/search/)
  await expect(
    page.getByRole("heading", { name: "Universal record search" }),
  ).toBeVisible()

  // Natural language query interpretation + filters
  await page
    .getByLabel("Search records")
    .fill("bakaya bills above 500 rupees")
  await page.getByRole("button", { name: "Search", exact: true }).click()
  await expect(page.getByText(/Interpreted filters/)).toBeVisible()
  await expect(
    page.getByRole("link", { name: "Synthetic Power Utility" }),
  ).toBeVisible()

  // Search filters + saved search persistence
  await page.getByLabel("Search records").fill("Laptop")
  await page.getByLabel("Record type").selectOption("expenses")
  await page.getByText("Advanced search filters", { exact: true }).click()
  await page.getByLabel("Currency").fill("INR")
  await page.getByRole("button", { name: "Search", exact: true }).click()
  await expect(
    page.getByRole("link", { name: "Synthetic Laptop Service" }),
  ).toBeVisible()

  await page.getByLabel("Saved search name").fill("Laptop INR")
  await page.getByRole("button", { name: "Save or update named search" }).click()
  await expect(
    page.getByRole("button", { name: "Laptop INR", exact: true }),
  ).toBeVisible()
  await page.reload()
  await expect(
    page.getByRole("button", { name: "Laptop INR", exact: true }),
  ).toBeVisible()

  // Privacy mode masks values
  await page.getByRole("button", { name: "Conceal private values" }).click()
  await expect(
    page.getByText(/Private values and history are concealed visually/),
  ).toBeVisible()
  await page.getByRole("button", { name: "Show private values" }).click()

  // Analytics Studio: charts, currency/category filters, period comparison
  await page.goto("/app/analytics")
  await expect(
    page.getByRole("heading", { name: "Analytics studio" }),
  ).toBeVisible()
  await page.getByLabel("Currency").fill("INR")
  await page.getByRole("button", { name: "Show analytics" }).click()
  await expect(page.getByText("Net expenditure (INR)")).toBeVisible()
  await expect(page.getByText("INR 250.0000").first()).toBeVisible()
  await expect(page.getByLabel("Chart view")).toBeVisible()
  await page.getByLabel("Chart view").selectOption("breakdown")

  const trends = page.getByRole("region", {
    name: "Financial trends",
    exact: true,
  })

  await expect(trends).toBeVisible()

  const aggregation = trends.locator("select").filter({
    has: page.locator('option[value="yearly"]'),
  })

  await expect(aggregation).toHaveCount(1)
  await expect(aggregation).toBeEnabled()

  await aggregation.selectOption("yearly")
  await expect(aggregation).toHaveValue("yearly")

  await expect(
    trends.getByRole("table", {
      name: "Financial breakdown in INR",
    }),
  ).toBeVisible()

  await expect(
    trends.getByText(/INR.*yearly/),
  ).toBeVisible()
  await page.getByRole("button", { name: "Compare preceding period" }).click()
  await expect(page.getByText(/Period comparison/)).toBeVisible()

  // Report Builder: plaintext warning, saved report persistence, CSV/XLSX/PDF downloads
  await page.goto("/app/reports")
  await expect(
    page.getByText(/contain plaintext data outside LifeVault/),
  ).toBeVisible()
  await page.getByLabel("Report title").fill("Synthetic Monthly Report")
  await page.getByLabel("Currency").fill("INR")
  await page.getByRole("button", { name: "Save or update report" }).click()
  await expect(
    page.getByRole("button", { name: /Synthetic Monthly Report/ }),
  ).toBeVisible()
  await page.reload()
  await expect(
    page.getByRole("button", { name: /Synthetic Monthly Report/ }),
  ).toBeVisible()

  for (const [format, prefix] of [
    ["csv", "Report,Section"],
    ["xlsx", "PK"],
    ["pdf", "%PDF-"],
  ] as const) {
    await page.getByLabel("File format").selectOption(format)
    const dlPromise = page.waitForEvent("download")
    await page.getByRole("button", { name: "Download report" }).click()
    const dl = await dlPromise
    const filePath = await dl.path()
    const bytes = await readFile(filePath!)
    expect(bytes.subarray(0, prefix.length).toString("utf8")).toBe(prefix)
  }

  // Dark theme & responsive mobile layout (390px) without horizontal overflow
  await page.getByRole("button", { name: "Switch to dark theme" }).click()
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark")
  await page.setViewportSize({ width: 390, height: 844 })
  const overflow = await page.evaluate(
    () =>
      document.documentElement.scrollWidth >
      document.documentElement.clientWidth,
  )
  if (overflow) {
    const diagnostics = await page.evaluate(() => {
      const viewport = document.documentElement.clientWidth

      return {
        viewport,
        documentWidth: document.documentElement.scrollWidth,
        bodyWidth: document.body.scrollWidth,
        elements: Array.from(document.querySelectorAll("body *"))
          .map((element) => {
            const rect = element.getBoundingClientRect()
            const style = getComputedStyle(element)

            return {
              tag: element.tagName,
              className: element.getAttribute("class"),
              id: element.id,
              width: Math.round(rect.width),
              left: Math.round(rect.left),
              right: Math.round(rect.right),
              scrollWidth: element.scrollWidth,
              clientWidth: element.clientWidth,
              display: style.display,
              minWidth: style.minWidth,
              maxWidth: style.maxWidth,
              overflowX: style.overflowX,
              whiteSpace: style.whiteSpace,
              text: element.textContent?.trim().slice(0, 80),
            }
          })
          .filter((item) =>
            item.width > 0 &&
            (item.right > viewport + 1 || item.left < -1)
          )
          .sort((a, b) => b.right - a.right)
          .slice(0, 30),
      }
    })

    console.log(
      "MOBILE OVERFLOW DIAGNOSTICS:",
      JSON.stringify(diagnostics, null, 2),
    )
  }

  expect(overflow).toBe(false)

  for (const width of [360, 390, 768, 1024, 1366, 1920]) {
    await page.setViewportSize({ width, height: 900 })

    await expect.poll(
      () => page.evaluate(() =>
        document.documentElement.scrollWidth <=
        document.documentElement.clientWidth
      ),
      { message: `Page overflow at ${width}px` },
    ).toBe(true)

    const bell = page.locator(".lv-notification-bell")
    const summary = bell.locator("summary")
    const panel = bell.locator(":scope > section")

    await expect(summary).toBeVisible()

    if (await bell.getAttribute("open") !== null) {
      await summary.click()
    }

    await expect(panel).not.toBeVisible()

    await summary.click()
    await expect(panel).toBeVisible()

    await expect.poll(async () => {
      return panel.evaluate((element) => {
        const rect = element.getBoundingClientRect()
        const viewport = document.documentElement.clientWidth

        return rect.left >= -1 &&
          rect.right <= viewport + 1
      })
    }, {
      message: `Notification dropdown overflow at ${width}px`,
    }).toBe(true)

    await expect(
      panel.getByRole("link", {
        name: "View all notifications",
      }),
    ).toBeVisible()

    await summary.focus()
    await page.keyboard.press("Escape")
    await expect(panel).not.toBeVisible()

    console.log(`Responsive verification passed: ${width}px`)
  }

  await page.setViewportSize({ width: 390, height: 844 })
  await page.screenshot({
    path: info.outputPath("discovery-reports-mobile-dark.png"),
    fullPage: true,
  })
})
