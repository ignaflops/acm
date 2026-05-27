import { expect, test } from '@playwright/test';

test('Command page renders the system health strip + KPI tiles', async ({ page }) => {
  await page.goto('/');
  await expect(page.locator('[data-testid="system-health-strip"]')).toBeVisible({ timeout: 8_000 });
  await expect(page.getByText('Sessions today')).toBeVisible();
  await expect(page.getByText('Tokens today')).toBeVisible();
});

test('Activity page renders the heatmap + firehose', async ({ page }) => {
  await page.goto('/activity');
  // Use header text rather than chip kicker — collapsible header text is unique enough
  await expect(page.getByRole('heading', { name: 'Patterns' })).toBeVisible({ timeout: 8_000 });
  await expect(page.getByRole('heading', { name: '30-day heatmap' })).toBeVisible();
  await expect(page.getByText('Telemetry firehose')).toBeVisible();
});

test('Skills page renders the MCP panel as centerpiece', async ({ page }) => {
  await page.goto('/skills');
  await expect(page.getByRole('heading', { name: 'MCP servers' }).first()).toBeVisible({ timeout: 8_000 });
  await expect(page.getByRole('heading', { name: /skill economics/i }).first()).toBeVisible();
});
