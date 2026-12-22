import { randomUUID } from "node:crypto"
import { spawn } from "node:child_process"
import { fileURLToPath } from "node:url"
import { readdir, readFile } from "node:fs/promises"
import { join } from "node:path"
import { expect, test } from "@playwright/test"

const image = Buffer.from(
  "iVBORw0KGgoAAAANSUhEUgAAABIAAAAMCAIAAADgcHrrAAAAHElEQVR4nGP81rSfgXTARIYehlFtWMBoSDKgAwDTZAJPesV1WwAAAABJRU5ErkJggg==",
  "base64",
)
const enabled = process.env.LIFEVAULT_VAULT_E2E === "1"

function invoicePdf() {
  const stream =
    "BT /F1 16 Tf 24 TL 50 740 Td (Synthetic tax invoice) Tj T* (Invoice number: E2E-100) Tj T* (Grand total: INR 100.00) Tj ET"
  const objects = [
    "<< /Type /Catalog /Pages 2 0 R >>",
    "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
    "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
    "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    "<< /Length " +
      Buffer.byteLength(stream) +
      " >>\nstream\n" +
      stream +
      "\nendstream",
  ]
  let text = "%PDF-1.4\n"
  const offsets = objects.map((object, index) => {
    const offset = text.length
    text += index + 1 + " 0 obj\n" + object + "\nendobj\n"
    return String(offset).padStart(10, "0") + " 00000 n \n"
  })
  const xref = text.length
  text +=
    "xref\n0 6\n0000000000 65535 f \n" +
    offsets.join("") +
    "trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n" +
    xref +
    "\n%%EOF\n"
  return Buffer.from(text)
}

test("encrypted vault upload, download, organisation, versions and recycle bin", async ({
  page,
}, info) => {
  test.skip(
    !enabled,
    "Requires a disposable database and an explicitly configured synthetic scanner",
  )
  const url = process.env.DATABASE_URL
  if (
    !url ||
    !new URL(url).pathname.startsWith("/lifevault_test_") ||
    process.env.VAULT_TEST_SCANNER !== "true"
  ) {
    throw new Error(
      "Vault browser tests require an isolated test database and scanner",
    )
  }
  test.setTimeout(240_000)
  const email = `${randomUUID()}@example.invalid`
  const password = "Synthetic river stones gather under starlight"
  await page.goto("/register")
  await page.getByLabel("Display name").fill("Synthetic Vault Owner")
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
      return !!token
    })
    .toBe(true)
  await page.goto("/verify-email#token=" + token)
  await page.getByRole("button", { name: "Verify email" }).click()
  await page.getByRole("link", { name: "Continue to sign in" }).click()
  await page.getByLabel("Email address").fill(email)
  await page.getByLabel("Password", { exact: true }).fill(password)
  await page.getByRole("button", { name: "Sign in", exact: true }).click()
  await page
    .getByRole("navigation")
    .getByRole("link", { name: "All documents" })
    .click()
  await expect(
    page.getByRole("heading", { name: "No documents found" }),
  ).toBeVisible()
  await page
    .getByRole("navigation")
    .getByRole("link", { name: "Folders" })
    .click()
  await page.getByLabel("Folder name").fill("Records")
  await page.getByRole("button", { name: "Create folder" }).click()
  await expect(page.getByRole("status")).toHaveText("Folder saved.")
  await page.getByLabel("Tag name").fill("Synthetic tag")
  await page.getByRole("button", { name: "Create tag" }).click()
  await expect(page.getByRole("status")).toHaveText("Tag saved.")
  await page
    .getByRole("navigation")
    .getByRole("link", { name: "All documents" })
    .click()
  await page.getByRole("button", { name: "Upload", exact: true }).click()
  await page
    .getByLabel("Choose vault files")
    .setInputFiles({ name: "pink.png", mimeType: "image/png", buffer: image })
  await page.getByLabel("Title for pink.png").fill("Synthetic archive")
  await page
    .locator("dialog select[name=folder]")
    .selectOption({ label: "Records" })
  await page
    .locator("dialog")
    .getByText("Synthetic tag", { exact: true })
    .click()
  await page.screenshot({
    path: info.outputPath("vault-upload-light.png"),
    fullPage: true,
  })
  const uploadResponse = page.waitForResponse(
    (response) =>
      new URL(response.url()).pathname === "/api/v1/vault/uploads" &&
      response.request().method() === "POST",
    { timeout: 60_000 },
  )
  await page.getByRole("button", { name: "Start upload" }).click()
  expect((await uploadResponse).status()).toBe(201)
  await expect(page.getByText("Encrypted and stored")).toBeVisible()
  await page.getByRole("button", { name: "Close upload" }).click()
  await page.getByRole("button", { name: "List view" }).click()
  await page.getByRole("button", { name: "Grid view" }).click()
  await expect(
    page.getByRole("link", { name: "Synthetic archive" }),
  ).toBeVisible()
  await page.screenshot({
    path: info.outputPath("vault-library-light.png"),
    fullPage: true,
  })
  await page.getByRole("link", { name: "Synthetic archive" }).click()
  await expect(page.getByAltText("Preview of Synthetic archive")).toBeVisible()
  const download = page.waitForEvent("download")
  await page.getByRole("button", { name: "Download", exact: true }).click()
  const file = await (await download).path()
  expect(await readFile(file)).toEqual(image)
  await page.getByRole("button", { name: "Edit details" }).click()
  await page.getByLabel("Document title").fill("Renamed archive")
  await page.getByRole("button", { name: "Save details" }).click()
  await expect(
    page.getByRole("heading", { name: "Renamed archive" }),
  ).toBeVisible()
  await page.getByRole("button", { name: "Favourite", exact: true }).click()
  await expect(
    page.getByRole("button", { name: "Remove favourite" }),
  ).toBeVisible()
  await page.getByRole("button", { name: "Upload new version" }).click()
  await page.getByLabel("Choose vault files").setInputFiles({
    name: "version.txt",
    mimeType: "text/plain",
    buffer: Buffer.from("Second synthetic document"),
  })
  const versionUpload = page.waitForResponse(
    (response) =>
      response.request().method() === "POST" &&
      new URL(response.url()).pathname === "/api/v1/vault/uploads",
    { timeout: 60_000 },
  )
  await page.getByRole("button", { name: "Start upload" }).click()
  expect((await versionUpload).status(), "version upload response").toBe(201)
  await expect(page.getByText("Encrypted and stored")).toBeVisible()
  await page.getByRole("button", { name: "Close upload" }).click()
  await expect(page.getByRole("button", { name: "Download v2" })).toBeVisible()
  await page.getByRole("button", { name: "Switch to dark theme" }).click()
  await page.setViewportSize({ width: 390, height: 844 })
  await page.screenshot({
    path: info.outputPath("vault-document-mobile-dark.png"),
    fullPage: true,
  })
  await page.getByRole("button", { name: "Move to recycle bin" }).click()
  await page.getByRole("button", { name: "Confirm", exact: true }).click()
  await expect(page.getByRole("heading", { name: "Recycle bin" })).toBeVisible()
  await page.getByRole("button", { name: "Restore", exact: true }).click()
  await expect(
    page.getByRole("heading", { name: "Recycle bin is empty" }),
  ).toBeVisible()
  if (process.env.LIFEVAULT_OCR_E2E !== "1") return
  await page.setViewportSize({ width: 1280, height: 900 })
  await page
    .getByRole("navigation")
    .getByRole("link", { name: "All documents" })
    .click()
  await page.getByRole("button", { name: "Upload", exact: true }).click()
  await page.getByLabel("Choose vault files").setInputFiles({
    name: "ocr-invoice.pdf",
    mimeType: "application/pdf",
    buffer: invoicePdf(),
  })
  await page
    .getByLabel("Title for ocr-invoice.pdf")
    .fill("Synthetic OCR invoice")
  const invoiceUpload = page.waitForResponse(
    (response) =>
      response.request().method() === "POST" &&
      new URL(response.url()).pathname === "/api/v1/vault/uploads",
    { timeout: 60_000 },
  )
  await page.getByRole("button", { name: "Start upload" }).click()
  expect((await invoiceUpload).status(), "synthetic PDF upload response").toBe(201)
  await expect(page.getByText("Encrypted and stored")).toBeVisible()
  await page.getByRole("button", { name: "Close upload" }).click()
  await page.getByRole("link", { name: "Synthetic OCR invoice" }).click()
  await expect(
    page.getByRole("heading", { name: "Synthetic OCR invoice", exact: true }),
  ).toBeVisible()
  await page.locator('a[href^="/app/ocr?version="]').click()
  await expect(page).toHaveURL(/\/app\/ocr\?version=/)
  await page.getByRole("button", { name: "Queue recognition" }).click()
  await expect(
    page.getByRole("heading", { name: "Review suggested fields" }),
  ).toBeVisible({ timeout: 45000 })
  const invoice = page.getByRole("group", { name: /invoice number/ })
  await invoice.getByRole("button", { name: "Show source" }).click()
  await expect(
    page.getByRole("img", { name: "Highlighted source evidence" }),
  ).toBeVisible()
  await page.getByRole("button", { name: "Zoom in" }).click()
  await expect(
    page.getByRole("img", { name: "Highlighted source evidence" }),
  ).toBeVisible()
  await page.getByRole("button", { name: "Reset zoom" }).click()
  await expect(invoice.getByLabel("Value", { exact: true })).toHaveValue(
    "E2E-100",
  )
  await invoice.getByLabel("Value", { exact: true }).fill("E2E-101")
  await page.getByRole("button", { name: "Approve review" }).click()
  await expect(page.getByText("Review verified")).toBeVisible()
  if (process.env.LIFEVAULT_FINANCE_E2E === "1") {
    const reviewUrl = page.url()
    await page.goto("/app/bills")
    await page.getByLabel("Title", { exact: true }).fill("Synthetic power bill")
    await page
      .getByRole("combobox", { name: "Category", exact: true })
      .selectOption({ label: "Electricity" })
    await page.getByLabel("Amount", { exact: true }).fill("100.50")
    await page.getByLabel("Currency code").fill("INR")
    await page.getByLabel("Due on").fill("2024-01-31")
    await page.getByRole("button", { name: "Create record" }).click()
    await page.getByRole("link", { name: "Synthetic power bill" }).click()
    await page.getByText("Record payment", { exact: true }).click()
    const payment = page
      .locator("details[open]")
      .filter({ hasText: "Record payment" })
    await payment.getByLabel("Amount", { exact: true }).fill("30.25")
    await payment.getByLabel("Paid on").fill("2024-01-31")
    await payment
      .getByRole("combobox", { name: "Category" })
      .selectOption({ label: "Housing" })
    await payment.getByRole("button", { name: "Save payment" }).click()
    await expect(page.getByText(/Outstanding 70\.2500/)).toBeVisible()
    await page.getByRole("link", { name: "Analytics", exact: true }).click()
    await page.getByLabel("From").fill("2024-01-01")
    await page.getByLabel("Through").fill("2024-02-01")
    await expect(
      page.getByText("30.2500", { exact: true }).first(),
    ).toBeVisible()
    await page.goto(reviewUrl)
    await expect(page.getByText("Review verified")).toBeVisible()
  }
  await expect(
    page.getByRole("heading", { name: "Correction history" }),
  ).toBeVisible()
  if (process.env.LIFEVAULT_ASSET_E2E !== "1") return
  await page
    .getByRole("link", { name: "Register asset from confirmed result" })
    .click()
  await page.getByRole("button", { name: "Load confirmed OCR" }).click()
  await expect(page.getByText(/Confirmed source loaded/)).toBeVisible()
  const next = page.getByRole("button", { name: "Continue", exact: true })
  await next.click()
  await next.click()
  await page.getByLabel("Asset name").fill("Synthetic OCR asset")
  await page.getByLabel("Brand", { exact: true }).fill("Synthetic brand")
  await next.click()
  await expect(page.getByLabel("Invoice number")).toHaveValue("E2E-101")
  await page.getByLabel("Recorded purchase price").fill("100.00")
  await page.getByLabel("Currency code").fill("INR")
  await next.click()
  await page.getByLabel("Warranty type").selectOption("manufacturer")
  await page.getByLabel("Warranty provider").fill("Synthetic warranty")
  await page.getByLabel("Start date", { exact: true }).fill("2024-01-31")
  await page.getByLabel("Confirm warranty start date").check()
  await page.getByLabel("Duration in months").fill("1")
  await next.click()
  await next.click()
  await page.getByLabel("I confirm these details").check()
  await page.getByRole("button", { name: "Create asset" }).click()
  await expect(
    page.getByRole("heading", { name: "Synthetic OCR asset" }),
  ).toBeVisible()
  await page.reload()
  await expect(
    page.getByRole("link", { name: "invoice document" }),
  ).toBeVisible()
  await page.getByText("Synthetic warranty / expired").click()
  await expect(page.getByText(/2024-02-29/)).toBeVisible()
  await page.getByLabel("Issue", { exact: true }).fill("Fictional power issue")
  await page.getByRole("button", { name: "Record claim" }).click()
  await expect(
    page.getByText("Fictional power issue", { exact: true }),
  ).toBeVisible()
  await page.getByText("Add service record", { exact: true }).click()
  await page.getByLabel("Service type").selectOption("warranty")
  await page.getByLabel("Service date", { exact: true }).fill("2025-05-01")
  await page
    .getByLabel("Service provider", { exact: true })
    .fill("Synthetic centre")
  await page.getByLabel("Recorded total", { exact: true }).fill("0")
  await page
    .locator("details")
    .filter({ has: page.getByText("Add service record", { exact: true }) })
    .getByLabel("Currency code", { exact: true })
    .fill("INR")
  await page.getByRole("button", { name: "Save service", exact: true }).click()
  await expect(page.getByText(/2025-05-01.*Synthetic centre/)).toBeVisible()
  await page.getByText("Schedule maintenance", { exact: true }).click()
  await page.getByLabel("Maintenance title").fill("Synthetic maintenance")
  await page.getByLabel("Due date", { exact: true }).fill("2025-01-31")
  await page
    .getByRole("combobox", { name: "Recurrence", exact: true })
    .selectOption("months")
  await page.getByRole("button", { name: "Save maintenance schedule" }).click()
  await page.getByText(/Synthetic maintenance.*2025-01-31/).click()
  await page
    .getByRole("combobox", { name: "Maintenance action", exact: true })
    .selectOption("complete")
  await page.getByLabel("Action or reschedule date").fill("2025-01-31")
  await page.getByRole("button", { name: "Apply maintenance action" }).click()
  await expect(
    page.getByText(/Synthetic maintenance.*2025-02-28/),
  ).toBeVisible()
  await page.getByRole("link", { name: "Edit asset", exact: true }).click()
  await next.click()
  await page.getByLabel("Asset name").fill("Updated synthetic asset")
  await next.click()
  await next.click()
  await page.getByLabel("I confirm these details").check()
  await page.getByRole("button", { name: "Save asset" }).click()
  await expect(
    page.getByRole("heading", { name: "Updated synthetic asset" }),
  ).toBeVisible()
  await page.getByRole("link", { name: "Assets", exact: true }).first().click()
  await page.getByLabel("Search assets").fill("Updated synthetic")
  await page.getByRole("button", { name: "Apply filters" }).click()
  await page.getByRole("button", { name: "List view" }).click()
  await expect(
    page.getByRole("link", { name: "Updated synthetic asset" }),
  ).toBeVisible()
  await page.getByRole("link", { name: "Register asset", exact: true }).click()
  await next.click()
  await next.click()
  await page.getByLabel("Asset name").fill("Synthetic manual asset")
  for (let step = 0; step < 4; step++) await next.click()
  await page.getByLabel("I confirm these details").check()
  await page.getByRole("button", { name: "Create asset" }).click()
  await expect(
    page.getByRole("heading", { name: "Synthetic manual asset" }),
  ).toBeVisible()
  if (process.env.LIFEVAULT_REMINDER_E2E === "1") {
    const executable =
      process.platform === "win32"
        ? "../../.venv/Scripts/python.exe"
        : "../../.venv/bin/python"
    const worker = spawn(
      fileURLToPath(new URL(executable, import.meta.url)),
      ["-m", "app.workers.reminders", "schedule"],
      {
        cwd: fileURLToPath(new URL("../../backend", import.meta.url)),
        env: { ...process.env, REMINDER_SMTP_ENABLED: "false" },
        stdio: "inherit",
      },
    )
    try {
      await page.goto("/app/notifications/settings")
      await page.getByLabel("Quiet hours start").fill("22:00")
      await page.getByLabel("Quiet hours end").fill("07:00")
      const saved = page.waitForResponse(
        (response) =>
          response.url().endsWith("/api/v1/notifications/preferences") &&
          response.request().method() === "PUT",
      )
      await page
        .getByRole("button", { name: "Save notification settings" })
        .click()
      expect((await saved).ok()).toBeTruthy()
      await page.reload()
      await expect(page.getByLabel("Quiet hours start")).toHaveValue("22:00")
      await page.goto("/app/reminders/new")
      await page
        .getByLabel("Title", { exact: true })
        .fill("Synthetic scheduled reminder")
      // A UTC-derived date with a local wall time can cross the two-day catch-up cutoff.
      const due = new Date(Date.now() - 10 * 60_000).toISOString()
      await page.getByLabel("Timezone", { exact: true }).fill("UTC")
      await page.getByLabel("Due date", { exact: true }).fill(due.slice(0, 10))
      await page.getByLabel("Due time").fill(due.slice(11, 16))
      await page.getByRole("button", { name: "Create reminder" }).click()
      await expect(
        page.getByRole("heading", { name: "Synthetic scheduled reminder" }),
      ).toBeVisible()
      await page.reload()
      await expect(
        page.getByRole("heading", { name: "Synthetic scheduled reminder" }),
      ).toBeVisible()
      await page.goto("/app/notifications")
      await expect(
        page.getByText("Synthetic scheduled reminder", { exact: true }).first(),
      ).toBeVisible({ timeout: 65000 })
      const note = page
        .getByRole("listitem")
        .filter({ hasText: "Synthetic scheduled reminder" })
      await note.getByRole("button", { name: "Mark read", exact: true }).click()
      await expect(
        note.getByRole("button", { name: "Mark unread", exact: true }),
      ).toBeVisible()
      await page.goto("/app/reminders/calendar")
      await expect(
        page.getByRole("button", { name: "Next month" }),
      ).toBeVisible()
      await page.getByRole("button", { name: "Next month" }).click()
      await page.getByRole("button", { name: "Previous month" }).click()
    } finally {
      worker.kill()
    }
  }
})
