import AxeBuilder from '@axe-core/playwright';
import { expect, test } from '@playwright/test';

test('every story is accessible', async ({ page, request }) => {
  const index = (await (await request.get('/index.json')).json()) as {
    entries: Record<string, { id: string }>;
  };
  const stories = Object.values(index.entries);
  expect(stories.length).toBeGreaterThanOrEqual(15);
  for (const { id } of stories) {
    await page.goto(`/iframe.html?id=${id}&viewMode=story`);
    await page.locator('#storybook-root > *').first().waitFor({ state: 'attached' });
    const { violations } = await new AxeBuilder({ page }).include('#storybook-root').analyze();
    expect(
      violations.map((v) => v.id),
      id,
    ).toEqual([]);
  }
});
