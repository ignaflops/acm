import { expect, test } from '@playwright/test';

test('CollapsibleSection state persists across reload', async ({ page }) => {
  await page.goto('/');
  await page.waitForLoadState('networkidle');

  // Tokens section is open by default. Collapse it.
  const tokensHeader = page.getByRole('button', { name: /TOKENS/i }).first();
  await expect(tokensHeader).toBeVisible();
  await expect(tokensHeader).toHaveAttribute('aria-expanded', 'true');
  await tokensHeader.click();
  await expect(tokensHeader).toHaveAttribute('aria-expanded', 'false');

  await page.reload();
  await page.waitForLoadState('networkidle');

  const tokensHeaderAfter = page.getByRole('button', { name: /TOKENS/i }).first();
  await expect(tokensHeaderAfter).toBeVisible();
  await expect(tokensHeaderAfter).toHaveAttribute('aria-expanded', 'false');

  // Re-open so we leave UI state clean
  await tokensHeaderAfter.click();
  await expect(tokensHeaderAfter).toHaveAttribute('aria-expanded', 'true');
});
