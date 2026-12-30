import AxeBuilder from '@axe-core/playwright';
import { expect, test as base, type Page } from '@playwright/test';

const test = base.extend<{ problems: string[] }>({
  problems: [
    async ({ page }, use) => {
      const problems: string[] = [];
      page.on('console', (message) => {
        if (message.type() === 'error') problems.push(message.text());
      });
      page.on('pageerror', (error) => problems.push(String(error)));
      await use(problems);
      expect(problems).toEqual([]);
    },
    { auto: true },
  ],
});

const accessible = async (page: Page) => {
  const result = await new AxeBuilder({ page })
    .withTags(['wcag2a', 'wcag2aa', 'wcag21aa', 'wcag22aa'])
    .analyze();
  expect(result.violations.map((v) => `${v.id}: ${v.nodes[0]?.html}`)).toEqual([]);
};
const clock = (page: Page) => page.getByLabel('Running time');

test('the fleet puts the most urgent bearing first and opens it', async ({ page }) => {
  await page.goto('/');
  const rows = page.locator('tbody tr');
  await expect(rows.first()).toContainText('Plan now');
  await accessible(page);
  await page.getByText('No wear seen', { exact: true }).first().click();
  await expect(rows.first()).toContainText('No wear seen');
  await rows.first().getByRole('link').click();
  await expect(page).toHaveURL(/bearings\/Bearing/);
});

test('the address keeps the filter and the order', async ({ page }) => {
  await page.goto('/');
  await page.getByText('No wear seen', { exact: true }).first().click();
  await page.getByRole('button', { name: 'Bearing', exact: true }).click();
  await page.getByRole('button', { name: 'Bearing', exact: true }).click();
  await expect(page).toHaveURL(/status=healthy.*sort=name.*descending=true/);
  await expect(page.getByRole('link', { name: 'Fleet', exact: true })).toHaveAttribute(
    'data-status',
    'active',
  );
  const order = await page.locator('tbody tr').allTextContents();
  await page.reload();
  await expect(page.locator('tbody tr')).toHaveText(order);
  await page.goto('/?status=unknown');
  await expect(page.getByRole('radio', { name: 'All' })).toBeChecked();
});

test('the reasons behind a prediction appear on hover', async ({ page }) => {
  await page.goto('/');
  const cell = page.locator('tbody tr').first().locator('td').nth(1);
  await cell.hover();
  await expect(cell.getByRole('heading', { name: 'What weighed most' })).toBeVisible();
});

test('a replay runs from the start to the alert', async ({ page }) => {
  test.setTimeout(90_000);
  await page.goto('/bearings/Bearing1_3');
  await expect(page.getByRole('heading', { name: 'Bearing 1-3' })).toBeVisible();
  await accessible(page);
  await page.getByRole('button', { name: 'Restart the replay' }).click();
  await expect(clock(page)).toHaveText('0:00:00');
  await expect(page.getByText('Nothing to report so far.')).toBeVisible();
  await page.getByLabel('Replay speed').selectOption('1200');
  await page.getByRole('button', { name: 'Play', exact: true }).click();
  await expect(page.getByText('Alert: plan a replacement')).toBeVisible({ timeout: 60_000 });
  await page.getByRole('button', { name: 'Pause' }).click();
  await expect(page.getByRole('button', { name: 'Play', exact: true })).toBeVisible();
});

test('the assistant explains with a source and never names a part', async ({ page }) => {
  await page.goto('/bearings/Bearing1_3');
  await page.getByRole('button', { name: 'Explain' }).click();
  const panel = page.getByRole('region', { name: 'Assistant' });
  await expect(panel).toContainText(/damaged part cannot be identified/i);
  await expect(panel.locator('a[href^="#note-"]').first()).toBeVisible();
  await expect(panel).not.toContainText(/outer ring|inner ring|\bcage\b/i);
  await accessible(page);
});

test('a work order becomes a PDF', async ({ page, request }) => {
  await page.goto('/bearings/Bearing1_3');
  await page.getByRole('button', { name: 'Draft a work order' }).click();
  const link = page.getByRole('link', { name: 'Open the PDF' });
  await expect(link).toBeVisible();
  const pdf = await request.get((await link.getAttribute('href')) ?? '');
  expect(pdf.headers()['content-type']).toBe('application/pdf');
  expect((await pdf.body()).subarray(0, 4).toString()).toBe('%PDF');
});

test('the lab opens directly and is accessible', async ({ page }) => {
  await page.goto('/lab');
  await expect(page.getByRole('heading', { name: 'How the model was chosen' })).toBeVisible();
  await accessible(page);
});

test('the keyboard finds a bearing', async ({ page }) => {
  await page.goto('/lab');
  await expect(page.getByRole('button', { name: 'Find a bearing' })).toBeVisible();
  await page.keyboard.press('Control+k');
  await page.getByPlaceholder('Bearing or page').fill('3-3');
  await page.keyboard.press('Enter');
  await expect(page).toHaveURL(/Bearing3_3/);
});

test('an unknown bearing gets a clear answer', async ({ page, problems }) => {
  await page.goto('/bearings/Bearing9_9');
  await expect(page.getByRole('alert')).toBeVisible({ timeout: 15_000 });
  await expect(page.getByRole('button', { name: 'Try again' })).toBeVisible();
  problems.length = 0; // the browser logs the expected 404
});

for (const [name, width] of [
  ['phone', 390],
  ['laptop', 1366],
] as const) {
  test(`nothing overflows on a ${name}`, async ({ page }) => {
    await page.setViewportSize({ width, height: 800 });
    for (const path of ['/', '/bearings/Bearing1_3', '/lab']) {
      await page.goto(path);
      await expect(page.locator('h1')).toBeVisible();
      const extra = await page.evaluate('document.documentElement.scrollWidth - innerWidth');
      expect(extra, path).toBeLessThanOrEqual(0);
    }
  });
}
