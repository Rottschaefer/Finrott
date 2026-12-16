import { test, expect } from "@playwright/test";
import { setupMockApi } from "./helpers/mockApi.js";
import {
  assertInputsAntiZoom,
  assertZeroOverflowAtViewports,
  prepareForSnapshot,
} from "./helpers/layoutAssertions.js";

const LAYOUT_VIEWPORTS = [
  { width: 375, height: 812 },
  { width: 414, height: 896 },
  { width: 1280, height: 800 },
];

test.describe("Auth screens layout & user journeys", () => {
  test.beforeEach(async ({ page }) => {
    await page.clock.setFixedTime(new Date("2026-12-15T12:00:00Z"));
    await setupMockApi(page);
  });

  test("LoginPage passes anti-zoom, zero overflow, and visual snapshot", async ({
    page,
  }) => {
    await page.goto("/login");

    await expect(page.getByRole("heading", { name: "Finrott_" })).toBeVisible();
    await expect(page.locator("#email")).toBeVisible();
    await expect(page.locator("#password")).toBeVisible();

    await assertInputsAntiZoom(page);
    await prepareForSnapshot(page);
    await expect(page).toHaveScreenshot("login-page.png", {
      animations: "disabled",
      maxDiffPixelRatio: 0.02,
    });

    await assertZeroOverflowAtViewports(page, LAYOUT_VIEWPORTS);
  });

  test("SignUpPage passes anti-zoom, zero overflow, and visual snapshot", async ({
    page,
  }) => {
    await page.goto("/signup");

    await expect(page.getByRole("heading", { name: "Finrott_" })).toBeVisible();
    await expect(page.locator("#name")).toBeVisible();
    await expect(page.locator("#email")).toBeVisible();
    await expect(page.locator("#password")).toBeVisible();

    await assertInputsAntiZoom(page);
    await prepareForSnapshot(page);
    await expect(page).toHaveScreenshot("signup-page.png", {
      animations: "disabled",
      maxDiffPixelRatio: 0.02,
    });

    await assertZeroOverflowAtViewports(page, LAYOUT_VIEWPORTS);
  });

  test("User can log in and is redirected to /expenses", async ({ page }) => {
    await page.goto("/login");

    await page.locator("#email").fill("teste@finrott.com");
    await page.locator("#password").fill("senha123");
    await page.getByRole("button", { name: "Entrar" }).click();

    await expect(page).toHaveURL(/\/expenses$/);
    await expect(page.getByText("Dezembro 2026")).toBeVisible();
    await expect(page.getByText(/Total gasto em Dezembro/i)).toBeVisible();
  });

  test("User can navigate to /signup, register, and redirect to /expenses", async ({
    page,
  }) => {
    await page.goto("/login");

    await page
      .getByRole("button", { name: /Não tem uma conta\? Crie uma agora!/i })
      .click();
    await expect(page).toHaveURL(/\/signup$/);

    await page.locator("#name").fill("Eduardo");
    await page.locator("#email").fill("eduardo@finrott.com");
    await page.locator("#password").fill("segredo123");
    await page.getByRole("button", { name: "Criar Conta" }).click();

    await expect(page).toHaveURL(/\/expenses$/);
    await expect(page.getByText("Dezembro 2026")).toBeVisible();
  });
});
