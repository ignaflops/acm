import { expect, test } from '@playwright/test';

test('⌘K opens command palette, Escape closes it', async ({ page }) => {
  await page.goto('/');
  await page.waitForLoadState('networkidle');
  // Use Ctrl on the headless browser; AppShell listens for both metaKey and ctrlKey.
  await page.keyboard.press('Control+k');
  const input = page.getByTestId('palette-input');
  await expect(input).toBeVisible();
  await expect(page.getByRole('dialog', { name: 'Command palette' })).toBeVisible();

  await page.keyboard.press('Escape');
  await expect(input).toBeHidden();
});

test('palette filters actions by typed query', async ({ page }) => {
  await page.goto('/');
  await page.keyboard.press('Control+k');
  await page.getByTestId('palette-input').fill('schedule');
  await expect(page.getByRole('option', { name: /new schedule/i })).toBeVisible();
});
