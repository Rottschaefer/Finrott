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

async function seedAuthToken(page) {
  await page.addInitScript(() => {
    localStorage.setItem("token", JSON.stringify("e2e-jwt-token"));
  });
}

test.describe("Accounts page & AddAccountPopUp", () => {
  test.beforeEach(async ({ page }) => {
    await page.clock.setFixedTime(new Date("2026-12-15T12:00:00Z"));
    await seedAuthToken(page);
    await setupMockApi(page);
  });

  test("AccountsPage passes zero overflow and visual snapshot", async ({
    page,
  }) => {
    await page.goto("/accounts");

    await expect(
      page.getByRole("heading", { name: "Contas Bancárias" })
    ).toBeVisible();
    await expect(page.getByText("Saldo Disponível").first()).toBeVisible();

    await prepareForSnapshot(page);
    await expect(page).toHaveScreenshot("accounts-page.png", {
      animations: "disabled",
      maxDiffPixelRatio: 0.02,
    });

    await assertZeroOverflowAtViewports(page, LAYOUT_VIEWPORTS);
  });

  test("AddAccountPopUp passes anti-zoom, zero overflow, and visual snapshot", async ({
    page,
  }) => {
    await page.goto("/accounts");
    await expect(
      page.getByRole("heading", { name: "Contas Bancárias" })
    ).toBeVisible();

    await page.getByRole("button", { name: "Nova Conta" }).click();
    await expect(
      page.getByRole("heading", { name: "Adicionar Conta" })
    ).toBeVisible();
    await expect(page.locator("#bank_name")).toBeVisible();
    await expect(page.locator("#balance")).toBeVisible();

    await assertInputsAntiZoom(page);

    await prepareForSnapshot(page);
    await expect(page).toHaveScreenshot("add-account-popup.png", {
      animations: "disabled",
      maxDiffPixelRatio: 0.02,
    });

    await assertZeroOverflowAtViewports(page, LAYOUT_VIEWPORTS);
  });

  test("User can navigate to /accounts via Menu and create a new account", async ({
    page,
  }) => {
    await page.goto("/expenses");
    await expect(page.getByText("Dezembro 2026")).toBeVisible();

    await page.getByRole("button", { name: "Contas" }).click();
    await expect(page).toHaveURL(/\/accounts$/);
    await expect(
      page.getByRole("heading", { name: "Contas Bancárias" })
    ).toBeVisible();

    await page.getByRole("button", { name: "Nova Conta" }).click();
    await expect(
      page.getByRole("heading", { name: "Adicionar Conta" })
    ).toBeVisible();

    await page.locator("#bank_name").fill("Banco Inter");
    await page.locator("#balance").fill("2500,75");
    await page.locator('[title="Laranja Inter/Itaú"]').click();
    await page.getByRole("button", { name: "+ Cadastrar Conta" }).click();

    await expect(page.getByText("Banco Inter")).toBeVisible();
    await expect(page.getByText("R$ 2.500,75")).toBeVisible();
  });

  test("Privacy mode eye toggle masks values across /accounts and /expenses without overflow", async ({
    page,
  }) => {
    await page.goto("/accounts");
    await expect(
      page.getByRole("heading", { name: "Contas Bancárias" })
    ).toBeVisible();

    await page.getByRole("button", { name: "Ocultar valores" }).click();
    await expect(
      page.getByRole("button", { name: "Mostrar valores" })
    ).toBeVisible();
    await expect(page.getByText("R$ ••••").first()).toBeVisible();

    await assertZeroOverflowAtViewports(page, LAYOUT_VIEWPORTS);

    await page.getByRole("button", { name: "Despesas" }).click();
    await expect(page).toHaveURL(/\/expenses$/);
    await expect(
      page.getByRole("button", { name: "Mostrar valores" })
    ).toBeVisible();
    await expect(page.getByText("R$ ••••").first()).toBeVisible();

    await assertZeroOverflowAtViewports(page, LAYOUT_VIEWPORTS);
  });
});
