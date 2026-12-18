import { expect } from '@playwright/test';

export async function assertInputsAntiZoom(page) {
  const violations = await page.evaluate(() => {
    const controls = Array.from(
      document.querySelectorAll('input, select, textarea')
    );
    const bad = [];

    for (const el of controls) {
      if (el.tagName === 'INPUT' && el.type === 'hidden') continue;
      const style = window.getComputedStyle(el);
      const rect = el.getBoundingClientRect();
      const isVisible =
        el.getClientRects().length > 0 &&
        style.display !== 'none' &&
        style.visibility !== 'hidden' &&
        rect.width > 0 &&
        rect.height > 0;

      if (!isVisible) continue;

      const fontSize = parseFloat(style.fontSize);
      if (!Number.isFinite(fontSize) || fontSize < 16) {
        bad.push({
          tag: el.tagName.toLowerCase(),
          id: el.id || null,
          name: el.getAttribute('name') || null,
          type: el.getAttribute('type') || null,
          fontSize: style.fontSize,
        });
      }
    }

    return bad;
  });

  expect(
    violations,
    `Expected all visible form controls to have font-size >= 16px, found: ${JSON.stringify(violations)}`
  ).toEqual([]);
}

export async function assertDateInputWidthParity(
  page,
  dateSelector,
  siblingSelector,
  tolerancePx = 1
) {
  const dateLocator = page.locator(dateSelector).first();
  const siblingLocator = page.locator(siblingSelector).first();

  await expect(dateLocator).toBeVisible();
  await expect(siblingLocator).toBeVisible();

  const dateRect = await dateLocator.boundingBox();
  const siblingRect = await siblingLocator.boundingBox();

  expect(dateRect, `Missing boundingBox for ${dateSelector}`).not.toBeNull();
  expect(
    siblingRect,
    `Missing boundingBox for ${siblingSelector}`
  ).not.toBeNull();
  expect(dateRect.width).toBeGreaterThan(0);
  expect(siblingRect.width).toBeGreaterThan(0);

  const diff = Math.abs(dateRect.width - siblingRect.width);
  expect(
    diff,
    `Date input width (${dateRect.width}px) vs sibling (${siblingRect.width}px) exceeded ${tolerancePx}px`
  ).toBeLessThanOrEqual(tolerancePx);
}

export async function assertNoHorizontalOverflow(page) {
  const metrics = await page.evaluate(() => ({
    scrollWidth: document.documentElement.scrollWidth,
    innerWidth: window.innerWidth,
  }));

  expect(
    metrics.scrollWidth,
    `Horizontal overflow detected: scrollWidth=${metrics.scrollWidth} > innerWidth=${metrics.innerWidth}`
  ).toBeLessThanOrEqual(metrics.innerWidth);
}

export async function assertZeroOverflowAtViewports(
  page,
  viewports = [
    { width: 375, height: 812 },
    { width: 414, height: 896 },
    { width: 1280, height: 800 },
  ]
) {
  const originalViewport = page.viewportSize();

  try {
    for (const vp of viewports) {
      await page.setViewportSize({ width: vp.width, height: vp.height });
      await page.evaluate(
        () =>
          new Promise((resolve) =>
            requestAnimationFrame(() => requestAnimationFrame(resolve))
          )
      );
      await assertNoHorizontalOverflow(page);
    }
  } finally {
    if (originalViewport) {
      await page.setViewportSize(originalViewport);
      await page.evaluate(
        () =>
          new Promise((resolve) =>
            requestAnimationFrame(() => requestAnimationFrame(resolve))
          )
      );
    }
  }
}

export async function assertNoOverlap(page, targetA, targetB) {
  const locA = (typeof targetA === 'string' ? page.locator(targetA) : targetA).first();
  const locB = (typeof targetB === 'string' ? page.locator(targetB) : targetB).first();

  await expect(locA).toBeVisible();
  await expect(locB).toBeVisible();

  const boxA = await locA.boundingBox();
  const boxB = await locB.boundingBox();

  expect(boxA, 'Missing boundingBox for targetA').not.toBeNull();
  expect(boxB, 'Missing boundingBox for targetB').not.toBeNull();

  const separated =
    boxA.x + boxA.width <= boxB.x + 1 ||
    boxB.x + boxB.width <= boxA.x + 1 ||
    boxA.y + boxA.height <= boxB.y + 1 ||
    boxB.y + boxB.height <= boxA.y + 1;

  expect(
    separated,
    `Expected elements not to overlap: boxA=${JSON.stringify(boxA)} vs boxB=${JSON.stringify(boxB)}`
  ).toBe(true);
}

export async function prepareForSnapshot(page) {
  await page.evaluate(async () => {
    if (document.fonts && document.fonts.ready) {
      await document.fonts.ready;
    }
    await new Promise((resolve) =>
      requestAnimationFrame(() => requestAnimationFrame(resolve))
    );
  });
}
