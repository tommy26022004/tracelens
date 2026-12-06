import { chromium } from 'playwright';

const baseUrl = process.env.TRACELENS_URL ?? 'http://localhost:5173';
const runs = Number(process.env.TRACELENS_E2E_RUNS ?? '3');
const sampleSize = process.env.TRACELENS_E2E_SAMPLE === 'large' ? 32 : 4;
const browser = await chromium.launch({ headless: true, channel: 'chrome' });
const outcomes = [];

try {
    for (let index = 0; index < runs; index += 1) {
        const context = await browser.newContext();
        await context.addInitScript(() => localStorage.setItem('tracelens-tour-seen-v1', 'true'));
        const page = await context.newPage();
        page.on('pageerror', (error) => process.stderr.write(`Browser error: ${error.message}\n`));
        page.on('requestfailed', (request) => process.stderr.write(`Request failed: ${request.method()} ${request.url()} ${request.failure()?.errorText}\n`));
        page.on('response', (response) => {
            if (response.status() >= 400) process.stderr.write(`HTTP ${response.status()}: ${response.url()}\n`);
        });
        page.on('console', (message) => {
            if (message.type() === 'error') process.stderr.write(`Console error: ${message.text()}\n`);
        });
        const started = Date.now();
        try {
            await page.goto(baseUrl, { waitUntil: 'domcontentloaded', timeout: 30_000 });
            await page.waitForLoadState('load');
            await page.waitForTimeout(3000);
            const closeTour = page.getByRole('button', { name: 'Close', exact: true });
            if (await closeTour.isVisible()) await closeTour.click();
            const sampleButton = page.getByRole('button', { name: sampleSize === 32 ? 'Extended sample · 32 PDFs' : 'Quick sample · 4 PDFs' });
            const loadedNotice = page.getByText(`${sampleSize}/${sampleSize} synthetic sample PDFs loaded`, { exact: false });
            await sampleButton.click();
            try {
                await loadedNotice.waitFor({ timeout: 10_000 });
            } catch {
                await sampleButton.click();
                await loadedNotice.waitFor({ timeout: 60_000 });
            }
            process.stdout.write(`Loaded ${sampleSize}-PDF sample; starting analysis\n`);
            await page.getByRole('button', { name: 'Analyse package' }).click();
            process.stdout.write('Analysis request submitted\n');
            await page.getByRole('heading', { name: 'Credit assessment dashboard' }).waitFor({ timeout: sampleSize === 32 ? 300_000 : 180_000 });
            await page.getByText('Human verification required').first().waitFor();
            const dashboard = await page.locator('body').innerText();
            if (!dashboard.includes(`${sampleSize} / ${sampleSize} processed`)) throw new Error(`Expected ${sampleSize} processed PDFs`);
            if (sampleSize === 32 && dashboard.includes('lacks management accounts')) throw new Error('Contradictory management-accounts absence claim');
            if (sampleSize === 32 && dashboard.includes('retrieved set does not contain management accounts')) throw new Error('Ambiguous management-accounts retrieval claim');
            await page.locator('[data-view="evidence"]').click();
            await page.getByText('Sources cited or retrieved').first().waitFor();
            await page.locator('details[open] ul button').first().click();
            await page.getByText('SOURCE CITATION').waitFor();
            await page.getByRole('link', { name: /Open original PDF/ }).waitFor();
            outcomes.push({ run: index + 1, sampleSize, applicationId: dashboard.match(/Application ID:\s*([\da-f-]{36})/)?.[1], passed: true, seconds: (Date.now() - started) / 1000 });
        } catch (error) {
            outcomes.push({ run: index + 1, passed: false, error: String(error), pageText: (await page.locator('body').innerText()).slice(-2500) });
            throw error;
        } finally {
            await context.close();
        }
    }
} finally {
    await browser.close();
    process.stdout.write(`${JSON.stringify(outcomes, null, 2)}\n`);
}
