import assert from 'node:assert/strict';
import path from 'node:path';
import { chromium } from 'playwright';

const site = process.env.TRACELENS_URL ?? 'http://localhost:5173';
const fixture = path.resolve('../data/ordered_tests_v1/11_evidence_page_3/upload');
const files = ['bank.pdf', 'financials.pdf', 'management.pdf', 'ssm.pdf', 'tax.pdf'];
const browser = await chromium.launch({ channel: 'chrome', headless: true });
try {
    const page = await browser.newPage();
    await page.goto(site, { waitUntil: 'networkidle' });
    const closeTour = page.getByRole('button', { name: 'Close product tour' });
    if (await closeTour.isVisible()) await closeTour.click();
    await page.locator('input[type=file]').setInputFiles(files.map((file) => path.join(fixture, file)));
    await page.getByRole('button', { name: 'Analyse package' }).click();
    await page.getByRole('heading', { name: 'Credit assessment dashboard' }).waitFor({ timeout: 600_000 });
    await page.getByRole('button', { name: 'Documents & Evidence' }).click();
    await page.getByText(/Sources cited or retrieved/).waitFor();
    const source = page.getByRole('button', { name: /management\.pdf.*p\. 3/ }).first();
    await source.click();
    await page.getByText('Source citation', { exact: true }).waitFor();
    const sourcePage = page.getByRole('button', { name: 'Page 3' });
    await sourcePage.waitFor();
    const modal = page.getByRole('dialog', { name: 'Source citation' });
    const text = await modal.textContent();
    assert.match(text ?? '', /65%/);
    assert.match(text ?? '', /70%/);
    const applicationId = (await page.getByText(/^Application ID:/).textContent())?.replace('Application ID:', '').trim();
    process.stdout.write(JSON.stringify({ case: 'SRC-001', applicationId, sourcePage: 3, values: ['65%', '70%'] }) + '\n');
} finally {
    await browser.close();
}
