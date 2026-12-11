import { expect, test } from "@playwright/test"

test("connects to the live API and persists the theme", async ({ page }) => {
  const response = page.waitForResponse("http://127.0.0.1:8000/api/v1/health")
  await page.goto("/")
  expect((await response).ok()).toBeTruthy()
  await expect(page.getByRole("status")).toHaveText("API connected")
  const button = page.getByRole("button", { name: "Switch to dark theme" })
  await button.click()
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark")
  await page.reload()
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark")
})

test("shows a failed request and retries against the live API", async ({
  page,
}) => {
  const url = "http://127.0.0.1:8000/api/v1/health"
  await page.route(url, (route) => route.abort())
  await page.goto("/")
  await expect(page.getByRole("status")).toHaveText("API disconnected")
  await page.unroute(url)
  await page.getByRole("button", { name: "Retry connection" }).click()
  await expect(page.getByRole("status")).toHaveText("API connected")
})
