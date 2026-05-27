import { expect, test, request } from '@playwright/test';

test('Schedule composer creates a schedule that appears in the list', async ({ page }) => {
  await page.goto('/');
  await page.waitForLoadState('networkidle');
  await page.getByRole('button', { name: 'New schedule' }).first().click();

  // Composer fields
  await page.locator('input.input').first().waitFor();
  // Schedule name
  await page.locator('input.input').first().fill('e2e: morning sweep');
  // Task title is second input
  await page.locator('input.input').nth(1).fill('e2e auto task');

  // Pick weekdays + 8am for cron determinism.
  // select order inside composer: [0] skill, [1] hour, [2] minute.
  await page.getByRole('button', { name: 'Weekdays' }).click();
  await page.locator('select.input').nth(1).selectOption('8');
  await page.locator('select.input').nth(2).selectOption('0');

  const dialog = page.getByRole('dialog');
  const [resp] = await Promise.all([
    page.waitForResponse((r) => r.url().endsWith('/api/schedules') && r.request().method() === 'POST'),
    dialog.getByRole('button', { name: 'Create' }).click(),
  ]);
  expect(resp.status()).toBe(200);

  // Verify by hitting the API directly (avoids depending on cache invalidation timing)
  const ctx = await request.newContext({ baseURL: new URL(page.url()).origin });
  const list = await ctx.get('/api/schedules');
  expect(list.status()).toBe(200);
  const json = await list.json();
  const found = json.items.find((s: { name: string }) => s.name === 'e2e: morning sweep');
  expect(found).toBeTruthy();
  expect(found.cron_expression).toBe('0 8 * * 0,1,2,3,4');

  // Cleanup
  const del = await ctx.delete(`/api/schedules/${found.id}`);
  expect(del.status()).toBe(200);
});
