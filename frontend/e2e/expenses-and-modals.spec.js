import { test, expect } from "@playwright/test";
import { setupMockApi } from "./helpers/mockApi.js";
import {
  assertDateInputWidthParity,
  assertInputsAntiZoom,
  assertNoOverlap,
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

test.describe("Expenses, Category Details, and Modals", () => {
  test.beforeEach(async ({ page }) => {
    await page.clock.setFixedTime(new Date("2026-12-15T12:00:00Z"));
    await seedAuthToken(page);
    await setupMockApi(page);
  });

  test("ExpensesPage passes zero overflow and visual snapshot", async ({
    page,
  }) => {
    await page.goto("/expenses");

    await expect(page.getByText("Dezembro 2026")).toBeVisible();
    await expect(page.getByText("Por Categoria")).toBeVisible();
    await expect(page.getByText("Custos Fixos").first()).toBeVisible();

    await prepareForSnapshot(page);
    await expect(page).toHaveScreenshot("expenses-page.png", {
      animations: "disabled",
      maxDiffPixelRatio: 0.02,
    });

    await assertZeroOverflowAtViewports(page, LAYOUT_VIEWPORTS);
  });

  test("TransactionsPerCategoryPage passes zero overflow and visual snapshot", async ({
    page,
  }) => {
    await page.goto("/expenses/11000000?month=12&year=2026");

    await expect(
      page.getByRole("heading", { name: "Alimentos e bebidas" })
    ).toBeVisible();
    await expect(page.getByText(/Dezembro de 2026/i)).toBeVisible();

    await prepareForSnapshot(page);
    await expect(page).toHaveScreenshot("category-transactions-page.png", {
      animations: "disabled",
      maxDiffPixelRatio: 0.02,
    });

    await assertZeroOverflowAtViewports(page, LAYOUT_VIEWPORTS);

    const backButton = page.locator('div > button:has-text("Despesas")').first();
    const bottomNav = page.locator("nav").first();
    const addButton = page.getByRole("button", { name: "Adicionar Gasto" });
    const originalViewport = page.viewportSize();
    try {
      for (const vp of [
        { width: 414, height: 896 },
        { width: 768, height: 800 },
        { width: 900, height: 800 },
        { width: 1280, height: 800 },
      ]) {
        await page.setViewportSize(vp);
        await assertNoOverlap(page, backButton, bottomNav);
        await assertNoOverlap(page, addButton, bottomNav);
        await assertNoOverlap(page, backButton, addButton);
      }
    } finally {
      if (originalViewport) {
        await page.setViewportSize(originalViewport);
      }
    }
  });

  test("Fixed costs category page renders without horizontal overflow", async ({
    page,
  }) => {
    await page.goto("/expenses/custos-fixos");

    await expect(
      page.getByRole("heading", { name: "Custos Fixos" })
    ).toBeVisible();

    await assertZeroOverflowAtViewports(page, LAYOUT_VIEWPORTS);
  });

  test("AddTransactionPopUp passes anti-zoom, date width parity, zero overflow, and visual snapshot", async ({
    page,
  }) => {
    await page.goto("/expenses");
    await expect(page.getByText("Dezembro 2026")).toBeVisible();

    await page
      .getByRole("button", { name: "Nova Transação" })
      .first()
      .click();

    await expect(
      page.getByRole("heading", { name: "Nova Transação" })
    ).toBeVisible();
    await expect(page.locator("#description")).toBeVisible();
    await expect(page.locator("#date")).toHaveValue("2026-12-15");

    await assertInputsAntiZoom(page);
    await assertDateInputWidthParity(page, "#date", "#description", 1);

    await prepareForSnapshot(page);
    await expect(page).toHaveScreenshot("add-transaction-popup.png", {
      animations: "disabled",
      maxDiffPixelRatio: 0.02,
    });

    await assertZeroOverflowAtViewports(page, LAYOUT_VIEWPORTS);
  });

  test("TransactionInfoPopUp passes anti-zoom, date width parity, zero overflow, and visual snapshot", async ({
    page,
  }) => {
    await page.goto("/expenses/11000000?month=12&year=2026");
    await expect(
      page.getByRole("heading", { name: "Alimentos e bebidas" })
    ).toBeVisible();

    const firstCard = page
      .locator('[title="Clique para ver detalhes / ações"]')
      .first();
    await expect(firstCard).toBeVisible();
    await firstCard.click();

    const editBtn = page.locator('[title="Editar transação"]').first();
    await expect(editBtn).toBeVisible();
    await editBtn.click();

    await expect(
      page.getByRole("heading", { name: "Editar Transação" })
    ).toBeVisible();
    await expect(page.locator("#edit-desc")).toBeVisible();
    await expect(page.locator("#edit-date")).toBeVisible();

    await assertInputsAntiZoom(page);
    await assertDateInputWidthParity(page, "#edit-date", "#edit-desc", 1);

    await prepareForSnapshot(page);
    await expect(page).toHaveScreenshot("transaction-info-popup.png", {
      animations: "disabled",
      maxDiffPixelRatio: 0.02,
    });

    await assertZeroOverflowAtViewports(page, LAYOUT_VIEWPORTS);
  });

  test("Month navigation updates displayed month and Hoje badge returns to current month", async ({
    page,
  }) => {
    await page.goto("/expenses");
    await expect(page.getByText("Dezembro 2026")).toBeVisible();

    await page.locator('[title="Mês anterior"]').click();
    await expect(page.getByText("Novembro 2026")).toBeVisible();
    await expect(page.getByRole("button", { name: "Hoje" })).toBeVisible();

    await page.getByRole("button", { name: "Hoje" }).click();
    await expect(page.getByText("Dezembro 2026")).toBeVisible();
  });

  test("Category click adapts to viewport (mobile route navigation vs desktop split view)", async ({
    page,
  }) => {
    await page.goto("/expenses");
    await expect(page.getByText("Dezembro 2026")).toBeVisible();

    const foodCard = page.getByRole("heading", {
      name: "Alimentos e bebidas",
      level: 4,
    });
    await expect(foodCard).toBeVisible();
    await foodCard.click();

    const viewport = page.viewportSize();
    if (viewport && viewport.width >= 1024) {
      await expect(page).toHaveURL(/\/expenses$/);
      await expect(
        page.getByRole("heading", { name: "Alimentos e bebidas", level: 3 })
      ).toBeVisible();
      await expect(page.getByText(/transações no período/i)).toBeVisible();
    } else {
      await expect(page).toHaveURL(/\/expenses\/11000000\?month=12&year=2026/);
      await expect(
        page.getByRole("heading", { name: "Alimentos e bebidas" })
      ).toBeVisible();
    }
  });

  test("User can add, edit, and delete a transaction", async ({ page }) => {
    await page.goto("/expenses/11000000?month=12&year=2026");
    await expect(
      page.getByRole("heading", { name: "Alimentos e bebidas" })
    ).toBeVisible();

    // Add transaction
    await page.getByRole("button", { name: "Adicionar Gasto" }).click();
    await expect(
      page.getByRole("heading", { name: "Nova Transação" })
    ).toBeVisible();

    await page.locator("#description").fill("Café Especial");
    await page.locator("#amount").fill("67,80");
    await page.locator("#date").fill("2026-12-15");
    await page.locator("#category").selectOption("Alimentos e bebidas");
    await page
      .getByRole("button", { name: "+ Adicionar Transação" })
      .click();

    const createdCard = page
      .locator('[title="Clique para ver detalhes / ações"]')
      .filter({ hasText: "Café Especial" });
    await expect(createdCard).toBeVisible();
    await expect(createdCard).toContainText("R$ 67,80");

    // Flip card and open TransactionInfoPopUp to edit
    await createdCard.click();
    await createdCard.locator('[title="Editar transação"]').click();

    await expect(
      page.getByRole("heading", { name: "Editar Transação" })
    ).toBeVisible();

    await page.locator("#edit-desc").fill("Café Especial Editado");
    await page.locator("#edit-amount").fill("78,90");
    await page.getByRole("button", { name: "Salvar Alterações" }).click();

    const editedCard = page
      .locator('[title="Clique para ver detalhes / ações"]')
      .filter({ hasText: "Café Especial Editado" });
    await expect(editedCard).toBeVisible();
    await expect(editedCard).toContainText("R$ 78,90");

    // Card remains flipped after in-place update; reopen TransactionInfoPopUp and delete
    await editedCard.locator('[title="Editar transação"]').click();

    await expect(
      page.getByRole("heading", { name: "Editar Transação" })
    ).toBeVisible();

    page.once("dialog", (dialog) => dialog.accept());
    await page
      .getByRole("button", { name: "Excluir Transação", exact: true })
      .click();

    await expect(page.getByText("Café Especial Editado")).toHaveCount(0);
  });

  test("Fixed expense created in Dec 2026 does not alter Nov 2026 and supports scoped edit/cancel", async ({
    page,
  }) => {
    await page.goto("/expenses");
    await expect(page.getByText("Dezembro 2026")).toBeVisible();

    // Add a fixed expense starting in Dec 2026
    await page.getByRole("button", { name: "Nova Transação" }).first().click();
    await expect(page.getByRole("heading", { name: "Nova Transação" })).toBeVisible();

    await page.locator("#description").fill("Academia Mensal");
    await page.locator("#amount").fill("200,00");
    await page.locator("#date").fill("2026-12-05");
    await page.getByRole("switch").click();
    await expect(page.locator("#effective-until-month")).toBeVisible();
    await expect(page.locator("#effective-until-year")).toBeVisible();
    await assertInputsAntiZoom(page);
    await assertZeroOverflowAtViewports(page, LAYOUT_VIEWPORTS);

    await page.getByRole("button", { name: "+ Adicionar Transação" }).click();
    await expect(page.getByRole("heading", { name: "Nova Transação" })).toHaveCount(0);

    // Navigate to Nov 2026: Academia Mensal must NOT appear (Aluguel 1500 only aligned to Dec -> Nov fixed = R$ 0,00)
    await page.locator('[title="Mês anterior"]').click();
    await expect(page.getByText("Novembro 2026")).toBeVisible();
    await expect(page.getByText(/R\$\s*0,00/).first()).toBeVisible();

    // Go to Jan 2027: Academia Mensal (200) + Aluguel (1500) = 1.700,00
    await page.getByRole("button", { name: "Hoje" }).click();
    await expect(page.getByText("Dezembro 2026")).toBeVisible();
    await page.locator('[title="Próximo mês"]').click();
    await expect(page.getByText("Janeiro 2027")).toBeVisible();

    // Navigate to /expenses/custos-fixos?month=1&year=2027 to test scoped cancel from Jan 2027 onward
    await page.goto("/expenses/custos-fixos?month=1&year=2027");
    await expect(page.getByText("Academia Mensal")).toBeVisible();

    const academiaCard = page
      .locator('[title="Clique para ver detalhes / ações"]')
      .filter({ hasText: "Academia Mensal" });
    await academiaCard.click();
    await academiaCard.locator('[title="Excluir transação"]').click();

    await expect(page.getByRole("heading", { name: "Excluir Custo Fixo" })).toBeVisible();
    await assertInputsAntiZoom(page);
    await page.getByRole("button", { name: "Confirmar Exclusão" }).click();

    await expect(page.getByText("Academia Mensal")).toHaveCount(0);

    // Dec 2026 still preserves Academia Mensal
    await page.goto("/expenses/custos-fixos?month=12&year=2026");
    await expect(page.getByText("Academia Mensal")).toBeVisible();
  });

  test("Pending inbox banner navigates to /expenses/pending and bundles items", async ({
    page,
  }) => {
    await setupMockApi(page, {
      pendingTransactions: [
        {
          id: 501,
          pluggy_transaction_id: "ptx-501",
          pluggy_item_id: "item-1",
          pluggy_account_id: "acc-1",
          account_type: "CREDIT",
          account_name: "Nubank Crédito",
          description: "Uber Ida Bar",
          amount: 22.5,
          date: "2026-12-12T22:00:00",
          pluggy_status: "POSTED",
          review_status: "pending",
        },
        {
          id: 502,
          pluggy_transaction_id: "ptx-502",
          pluggy_item_id: "item-1",
          pluggy_account_id: "acc-1",
          account_type: "BANK",
          account_name: "Nubank Conta",
          description: "PIX Bar",
          amount: 40.0,
          date: "2026-12-12T23:00:00",
          pluggy_status: "PENDING",
          review_status: "pending",
        },
      ],
    });

    await page.goto("/expenses");
    await expect(page.getByTestId("pending-inbox-banner")).toBeVisible();
    await expect(page.getByText("2 transações pendentes")).toBeVisible();

    await page.getByRole("button", { name: "Revisar" }).click();
    await expect(page).toHaveURL(/\/expenses\/pending$/);
    await expect(page.getByText("Uber Ida Bar")).toBeVisible();
    await assertZeroOverflowAtViewports(page, LAYOUT_VIEWPORTS);

    await page.getByLabel("Selecionar Uber Ida Bar").check();
    await page.getByLabel("Selecionar PIX Bar").check();
    await expect(page.getByTestId("pending-selection-bar")).toBeVisible();

    await page.getByRole("button", { name: "Agrupar" }).click();
    await expect(page.getByRole("heading", { name: "Agrupar em Pacote" })).toBeVisible();
    await assertInputsAntiZoom(page);
    await page.locator("#bundle-desc").fill("Saída Sexta");
    await page.locator("#bundle-category").selectOption("Alimentos e bebidas");
    await page.getByRole("button", { name: "+ Criar Pacote" }).click();

    await expect(page.getByText("Tudo em dia!")).toBeVisible();

    await page.goto("/expenses/11000000?month=12&year=2026");
    const bundleCard = page
      .locator('[title="Clique para ver detalhes / ações"]')
      .filter({ hasText: "Saída Sexta" });
    await expect(bundleCard).toBeVisible();
    await expect(bundleCard).toContainText("2 itens");

    await bundleCard.click();
    await bundleCard.locator('[title="Editar transação"]').click();
    await expect(page.getByTestId("bundle-items-section")).toBeVisible();
    await expect(page.getByText("Itens do Pacote (2)")).toBeVisible();

    await page.getByLabel("Descrição do sub-item").fill("Gorjeta dinheiro");
    await page.getByLabel("Valor do sub-item").fill("7,50");
    await page.getByRole("button", { name: "+ Item" }).click();
    await expect(page.getByText("Itens do Pacote (3)")).toBeVisible();
  });
});
