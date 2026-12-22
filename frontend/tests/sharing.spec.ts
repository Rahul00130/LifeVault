import { randomUUID } from "node:crypto"
import { readdir, readFile } from "node:fs/promises"
import { join } from "node:path"
import { expect, test, type Page } from "@playwright/test"

function twoPagePdf() {
  const objects = [
    "<< /Type /Catalog /Pages 2 0 R >>",
    "<< /Type /Pages /Count 2 /Kids [3 0 R 4 0 R] >>",
    ...[5, 6].map(id => `<< /Type /Page /Parent 2 0 R /MediaBox [0 0 240 300] /Resources << >> /Contents ${id} 0 R >>`),
    ...["1 0 0", "0 0 1"].map(color => {
      const body = color + " rg 0 0 240 300 re f\n"
      return `<< /Length ${body.length} >>\nstream\n${body}endstream`
    }),
  ]
  let pdf = "%PDF-1.4\n"
  let table = "xref\n0 7\n0000000000 65535 f \n"
  objects.forEach((object, index) => {
    table += String(pdf.length).padStart(10, "0") + " 00000 n \n"
    pdf += `${index + 1} 0 obj\n${object}\nendobj\n`
  })
  return Buffer.from(pdf + table + "trailer\n<< /Size 7 /Root 1 0 R >>\nstartxref\n" + pdf.length + "\n%%EOF\n")
}

async function registerAccount(page: Page) {
  const email = `${randomUUID()}@example.invalid`
  const password = "Synthetic river stones gather under starlight"

  await page.goto("/register")
  await page.getByLabel("Display name").fill("Synthetic Sharing User")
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
    page.getByRole("heading", { name: /Welcome, Synthetic Sharing User/ }),
  ).toBeVisible()


  return email
}

test("sharing authentication and workspace navigation", async ({
  browser,
}) => {
  if (process.env.LIFEVAULT_SHARING_E2E !== "1") {
    throw new Error("Sharing test environment required")
  }

  const database = new URL(process.env.DATABASE_URL ?? "")

  expect(database.hostname).toBe("127.0.0.1")
  expect(["55432", "55433", "55434"]).toContain(database.port)
  expect(database.port).toBe(process.env.LIFEVAULT_BROWSER_PORT ?? "55433")
  expect(database.search).toBe("")
  expect(database.username).toBe("lifevault_app")
  expect(database.pathname).toMatch(
    new RegExp("^/lifevault_test_browser_[a-f0-9]{8}$"),
  )

  const ownerContext = await browser.newContext({
    baseURL: "http://127.0.0.1:5174",
    reducedMotion: "reduce",
    acceptDownloads: true,
  })
  const memberContext = await browser.newContext({
    baseURL: "http://127.0.0.1:5174",
    reducedMotion: "reduce",
    acceptDownloads: true,
  })

  try {
    const owner = await ownerContext.newPage()
    const member = await memberContext.newPage()

    const ownerEmail = await registerAccount(owner)
    const memberEmail = await registerAccount(member)

    expect(ownerEmail).not.toBe(memberEmail)


    // Family creation and invitation workflow
    const familyName = "Synthetic Family " + randomUUID().slice(0, 8)

    await owner.goto("/app/sharing/family")

    await owner.getByLabel("Family name", { exact: true })
      .fill(familyName)

    await owner.getByRole("button", {
      name: "Create family",
      exact: true,
    }).click()

    await expect(
      owner.getByText("Family group created.", { exact: true }),
    ).toBeVisible()

    await owner.getByRole("button", {
      name: "Manage family",
      exact: true,
    }).click()

    await expect(
      owner.getByText("Your role: owner", { exact: true }),
    ).toBeVisible()

    await owner.getByLabel("Invite by email").fill(memberEmail)

    await owner.getByRole("button", {
      name: "Create invitation",
      exact: true,
    }).click()

    await expect(
      owner.getByText("Invitation created.", { exact: true }),
    ).toBeVisible()

    const invitation = await owner
      .locator('input[aria-label="Invitation token"][readonly]')
      .inputValue()

    expect(invitation).toHaveLength(43)


    member.on("response", async (response) => {
      const pathname = new URL(response.url()).pathname

      if (
        pathname !== "/api/v1/family/invitations/accept" ||
        response.request().method() !== "POST"
      ) {
        return
      }

      console.log("INVITATION API STATUS:", response.status())
      console.log(
        "INVITATION RESPONSE TYPE:",
        response.headers()["content-type"],
      )

      try {
        const body = await response.json()
        const code = body.code ?? body.error?.code ?? body.detail?.code

        if (
          typeof code === "string" &&
          /^[a-zA-Z0-9_-]{1,100}$/.test(code)
        ) {
          console.log("INVITATION ERROR CODE:", code)
        }
      } catch {
        console.log("INVITATION RESPONSE WAS NOT JSON.")
      }
    })

    await member.goto("/app/sharing/family")

    await member.getByLabel("Invitation token", { exact: true })
      .fill(invitation)

    await member.getByRole("button", {
      name: "Accept invitation",
      exact: true,
    }).click()

    await expect(
      member.getByText("Family invitation accepted.", { exact: true }),
    ).toBeVisible()

    await member.getByRole("button", {
      name: "Manage family",
      exact: true,
    }).click()

    await expect(
      member.getByText("Your role: member", { exact: true }),
    ).toBeVisible()

    await expect(
      member.getByRole("button", { name: "Create invitation" }),
    ).toHaveCount(0)

    await owner.reload()

    await owner.getByRole("button", {
      name: "Manage family",
      exact: true,
    }).click()

    await owner.getByRole("button", {
      name: "Make manager",
      exact: true,
    }).click()

    await expect(
      owner.getByText("Member role updated.", { exact: true }),
    ).toBeVisible()

    await member.reload()

    await member.getByRole("button", {
      name: "Manage family",
      exact: true,
    }).click()

    await expect(
      member.getByText("Your role: manager", { exact: true }),
    ).toBeVisible()

    await owner.getByRole("button", {
      name: "Make member",
      exact: true,
    }).click()

    await expect(
      owner.getByText("Member role updated.", { exact: true }),
    ).toBeVisible()

    await member.reload()

    await member.getByRole("button", {
      name: "Manage family",
      exact: true,
    }).click()

    await expect(
      member.getByText("Your role: member", { exact: true }),
    ).toBeVisible()

    async function openProfiles(page: Page) {
      await page.goto("/app/sharing/profiles")
      await page.getByLabel("Select family").selectOption({ label: familyName })
    }

    await openProfiles(owner)
    const profileName = "Synthetic linked profile"
    await owner.getByLabel("Display name", { exact: true }).fill(profileName)
    await owner.getByRole("button", { name: "Create profile" }).click()
    await expect(owner.getByText("Family profile created.")).toBeVisible()
    await owner.getByRole("button", { name: "Manage profile" }).click()
    const link = owner.getByLabel("Link family member")
    const other = link.locator('option:not([value=""])').filter({ hasNotText: /^You$/ })
    await expect(other).toHaveCount(1)
    await link.selectOption({ label: await other.innerText() })
    await owner.getByRole("button", { name: "Link account" }).click()
    await expect(owner.getByText("Account linked.")).toBeVisible()

    await openProfiles(member)
    await member.getByRole("button", { name: "Manage profile" }).click()
    await member.getByRole("button", { name: "Grant consent" }).click()
    await expect(member.getByText("Consent recorded.")).toBeVisible()
    const empty = owner.getByText("No family profiles found.")
    await openProfiles(owner)
    await expect(empty).toBeVisible()

    const grantee = member.getByRole("combobox", { name: /^Family member/ })
    await expect(grantee.locator('option:not([value=""])')).toHaveCount(1)
    await grantee.selectOption({ index: 1 })
    await member.getByRole("combobox", { name: /^Permission/ }).selectOption("view_profile")
    await member.getByRole("button", { name: "Grant permission" }).click()
    await expect(member.getByText("Permission granted.")).toBeVisible()
    await openProfiles(owner)
    await expect(owner.getByRole("heading", { name: profileName })).toBeVisible()

    member.once("dialog", dialog => dialog.accept())
    await member.getByRole("button", { name: "Withdraw consent" }).click()
    await expect(member.getByText("Consent withdrawn.")).toBeVisible()
    await openProfiles(owner)
    await expect(empty).toBeVisible()

    const png = await owner.evaluate(() => {
      const canvas = document.createElement("canvas")
      canvas.width = 32
      canvas.height = 24
      const context = canvas.getContext("2d")!
      context.fillStyle = "#ec4899"
      context.fillRect(0, 0, 32, 24)
      return canvas.toDataURL().slice("data:image/png;base64,".length)
    })
    const bytes = Buffer.from(png, "base64")
    const origin = "http://127.0.0.1:5174"
    const csrf = await owner.request.get(origin + "/api/v1/auth/csrf")
    expect(csrf.ok()).toBeTruthy()
    const upload = await owner.request.post(origin + "/api/v1/vault/uploads", {
      headers: { Origin: origin, "X-CSRF-Token": (await csrf.json()).csrf },
      multipart: {
        metadata: JSON.stringify({ title: "Synthetic rose", upload_id: randomUUID() }),
        file: { name: "rose.png", mimeType: "application/octet-stream", buffer: bytes },
      },
    })
    expect(upload.status()).toBe(201)
    const uploaded = await upload.json()
    await owner.goto("/app/vault/documents/" + uploaded.id)
    await expect(owner.getByRole("heading", { name: "Document health" })).toBeVisible()
    await owner.getByText("Redact preview", { exact: true }).click()
    await owner.getByRole("slider", { name: "left", exact: true }).press("Home")
    const maskedDownload = owner.waitForEvent("download")
    await owner.getByRole("button", { name: "Download redacted PNG" }).click()
    const masked = await readFile(await (await maskedDownload).path())
    const pixels = await owner.evaluate(async data => {
      const bitmap = await createImageBitmap(new Blob([new Uint8Array(data)], { type: "image/png" }))
      const canvas = document.createElement("canvas")
      canvas.width = bitmap.width
      canvas.height = bitmap.height
      const ctx = canvas.getContext("2d")!
      ctx.drawImage(bitmap, 0, 0)
      bitmap.close()
      const pixel = (x: number, y: number) =>
        Array.from(ctx.getImageData(x, y, 1, 1).data)
      return [pixel(0, Math.floor(canvas.height * 0.3)), pixel(0, 0)]
    }, Array.from(masked))
    expect(pixels).toEqual([[0, 0, 0, 255], [236, 72, 153, 255]])

    async function selectVersion() {
      for (const name of ["Select document", "Document version"]) {
        const select = owner.getByRole("combobox", { name, exact: true })
        await expect(select.locator('option:not([value=""])')).toHaveCount(1)
        await select.selectOption({ index: 1 })
      }
    }

    await owner.goto("/app/sharing/outgoing")
    await selectVersion()
    await owner.getByRole("combobox", { name: "Family group", exact: true }).selectOption({ label: familyName })
    const recipient = owner.getByRole("combobox", { name: "Recipient", exact: true })
    await expect(recipient.locator('option:not([value=""])')).toHaveCount(1)
    await recipient.selectOption({ index: 1 })
    await owner.getByLabel("Access permission").selectOption("download")
    await owner.getByRole("button", { name: "Grant access" }).click()
    await expect(owner.getByText("Document access granted.")).toBeVisible()
    await member.goto("/app/sharing/incoming")
    await member.getByRole("button", { name: "Secure preview" }).click()
    await expect(member.getByAltText(/Shared document preview/)).toBeVisible()
    const download = member.waitForEvent("download")
    await member.getByRole("button", { name: "Download document" }).click()
    expect((await readFile(await (await download).path())).equals(bytes)).toBe(true)
    owner.once("dialog", dialog => dialog.accept())
    await owner.getByRole("button", { name: "Revoke access" }).click()
    await expect(owner.getByText("Document access revoked.")).toBeVisible()
    await member.reload()
    await expect(member.getByRole("heading", { name: /^(No shared documents|Shared document)$/ })).toBeVisible()
    await expect(member.getByRole("button", { name: "Download document" })).toHaveCount(0)

    await owner.goto("/app/sharing/links")
    await selectVersion()
    const passphrase = randomUUID()
    await owner.getByLabel(/Password protection/).fill(passphrase)
    await owner.getByLabel(/Maximum successful/).fill("1")
    await owner.getByRole("button", { name: "Generate secure link" }).click()
    await expect(owner.getByText("Secure link created.")).toBeVisible()
    const url = new URL(await owner.getByLabel("Generated secure link").inputValue())
    expect(url.origin).toBe(origin)
    const visitor = await browser.newPage()
    try {
      await visitor.goto(url.href)
      const view = visitor.getByRole("button", { name: "View document" })
      const password = visitor.getByLabel(/Link password/)
      const denied = visitor.getByText(/Document access unavailable/)
      await password.fill(randomUUID())
      await view.click()
      await expect(denied).toBeVisible()
      await password.fill(passphrase)
      await view.click()
      await expect(visitor.getByAltText("Secure shared document preview")).toBeVisible()
      await password.fill(passphrase)
      await view.click()
      await expect(denied).toBeVisible()
    } finally {
      await visitor.close()
    }
    owner.once("dialog", dialog => dialog.accept())
    await owner.getByRole("button", { name: "Revoke link" }).click()
    await expect(owner.getByText("Secure link revoked.")).toBeVisible()

    await owner.goto("/app/sharing/emergency")
    await selectVersion()
    await owner.getByRole("combobox", { name: "Family group" }).selectOption({ label: familyName })
    const trusted = owner.getByRole("combobox", { name: "Trusted person", exact: true })
    await expect(trusted.locator('option:not([value=""])')).toHaveCount(1)
    await trusted.selectOption({ index: 1 })
    const waiting = owner.getByRole("combobox", { name: "Mandatory waiting period" })
    await expect(waiting.locator('option[value="0"]')).toHaveCount(0)
    await waiting.selectOption("3600")
    await owner.getByRole("button", { name: "Authorize emergency access" }).click()
    await expect(owner.getByText("Emergency authorization created.")).toBeVisible()
    await member.goto("/app/sharing/emergency")
    await member.getByRole("button", { name: "Available access" }).click()
    member.once("dialog", dialog => dialog.accept())
    await member.getByRole("button", { name: "Request access" }).click()
    await expect(member.getByText("Emergency access requested.")).toBeVisible()
    await owner.getByRole("button", { name: "Received requests" }).click()
    const alert = owner.waitForEvent("dialog").then(async dialog => {
      const message = dialog.message()
      await dialog.dismiss()
      return message
    })
    await owner.getByRole("button", { name: "Approve", exact: true }).click()
    expect(await alert).toBe("The waiting period has not completed.")
    owner.once("dialog", dialog => dialog.accept())
    await owner.getByRole("button", { name: "Revoke request" }).click()
    await expect(owner.getByText("Emergency request revoked.")).toBeVisible()
    await owner.getByRole("button", { name: "Trusted people" }).click()
    owner.once("dialog", dialog => dialog.accept())
    await owner.getByRole("button", { name: "Revoke authorization" }).click()
    await expect(owner.getByText("Emergency authorization revoked.")).toBeVisible()

    const freshCsrf = await owner.request.get(origin + "/api/v1/auth/csrf")
    const pdf = await owner.request.post(origin + "/api/v1/vault/uploads", {
      headers: { Origin: origin, "X-CSRF-Token": (await freshCsrf.json()).csrf },
      multipart: {
        metadata: JSON.stringify({ title: "Invoice 123", upload_id: randomUUID() }),
        file: { name: "invoice.pdf", mimeType: "application/pdf", buffer: twoPagePdf() },
      },
    })
    expect(pdf.status()).toBe(201)
    await owner.goto("/app/vault/documents/" + (await pdf.json()).id)
    await owner.getByRole("button", { name: /Apply suggested category/ }).click()
    await expect(owner.getByText("Category saved.")).toBeVisible()
    await owner.getByText("Redact PDF", { exact: true }).click()
    const savePdf = owner.getByRole("button", { name: "Download redacted PDF" })
    await expect(savePdf).toBeDisabled()
    await owner.getByRole("button", { name: "Confirm page" }).click()
    await expect(owner.getByText(/Page 2 of 2/)).toBeVisible()
    await owner.getByLabel("Leave this page unmasked").check()
    await owner.getByRole("button", { name: "Confirm page" }).click()
    const pdfDownload = owner.waitForEvent("download")
    await savePdf.click()
    const redacted = await readFile(await (await pdfDownload).path())
    expect(redacted.subarray(0, 5).toString()).toBe("%PDF-")

    const routes = [
      "/app/sharing",
      "/app/sharing/family",
      "/app/sharing/profiles",
      "/app/sharing/incoming",
      "/app/sharing/outgoing",
      "/app/sharing/links",
      "/app/sharing/emergency",
    ]

    for (const page of [owner, member]) {
      for (const route of routes) {
        await page.goto(route)

        await expect.poll(
          () => new URL(page.url()).pathname,
        ).toBe(route)

        await expect(
          page.getByRole("heading").first(),
        ).toBeVisible()
      }
    }

    for (const width of [360, 390, 768, 1366, 1920]) {
      await owner.setViewportSize({
        width,
        height: 900,
      })

      for (const route of routes) {
        await owner.goto(route)

        await expect(
          owner.getByRole("heading").first(),
        ).toBeVisible()

        await expect.poll(
          () => owner.evaluate(
            () => document.documentElement.scrollWidth <=
              document.documentElement.clientWidth,
          ),
          { message: `Overflow on ${route} at ${width}px` },
        ).toBe(true)
      }
    }
  } finally {
    await ownerContext.close()
    await memberContext.close()
  }
})
