import { expect, test } from "@playwright/test"

test("administrator can suspend and restore a member without access to contents", async ({
  page,
}) => {
  const password = process.env.LIFEVAULT_ADMIN_FIXTURE_PASSWORD
  test.skip(!password, "Requires dedicated isolated administrator fixtures")
  if (
    !password ||
    !/^lifevault_test_browser_[a-f0-9]{8}$/.test(
      process.env.LIFEVAULT_BROWSER_DATABASE ?? "",
    )
  ) {
    throw new Error("Requires the isolated browser harness")
  }
  await page.goto("/login")
  await page.getByLabel("Email address").fill("administrator@example.invalid")
  await page.getByLabel("Password", { exact: true }).fill(password)
  await page.getByRole("button", { name: "Sign in", exact: true }).click()
  await page.getByRole("link", { name: "Administration" }).click()
  await expect(
    page.getByRole("heading", { name: "System overview" }),
  ).toBeVisible({ timeout: 30000 })
  await expect(page.getByText("postgresql", { exact: true })).toBeVisible()
  for (const label of ["Suspend", "Restore"]) {
    await page.getByRole("button", { name: label, exact: true }).click()
    await page
      .getByRole("dialog")
      .getByRole("button", { name: "Confirm change" })
      .click()
    await expect(page.getByRole("dialog")).toHaveCount(0)
    await expect(
      page.getByText("Account updated.", { exact: false }),
    ).toBeVisible()
  }
  await expect(page.getByRole("heading", { name: "Audit log" })).toBeVisible()
  await page.setViewportSize({ width: 390, height: 844 })
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= window.innerWidth,
    ),
  ).toBe(true)
})
