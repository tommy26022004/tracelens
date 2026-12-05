import assert from 'node:assert/strict';
import { chromium } from 'playwright';

const site = process.env.TRACELENS_URL ?? 'http://localhost:5173';
const api = process.env.TRACELENS_API_URL ?? 'http://localhost:8000';
const history = await (await fetch(`${api}/api/history?limit=100`)).json();
const browser = await chromium.launch({ channel: 'chrome', headless: true });
try {
    const page = await browser.newPage();
    let selected;
    for (const entry of history.items.filter((item) => item.category === 'analysis' && item.status === 'completed')) {
        await page.goto(`${site}/?saved=${entry.id}`, { waitUntil: 'networkidle' });
        await page.getByRole('heading', { name: 'Document readiness advisor' }).waitFor();
        if (await page.getByText('Related supplied evidence (not proof of the missing item)').count()) {
            selected = entry;
            break;
        }
    }
    assert.ok(selected, 'No completed run has a review action with cited related evidence');
    const sourceButton = page.locator('[aria-labelledby="readiness-title"] li').getByRole('button', { name: /page \d/ }).first();
    await sourceButton.click();
    await page.getByText('Source citation', { exact: true }).waitFor();
    const original = page.getByRole('link', { name: /Open original PDF/ });
    await original.waitFor();
    const href = await original.getAttribute('href');
    assert.match(href ?? '', /source-pdfs\/.+#page=\d+/);
    process.stdout.write(JSON.stringify({ run_id: selected.application_id, source_url: href }) + '\n');
} finally {
    await browser.close();
}
