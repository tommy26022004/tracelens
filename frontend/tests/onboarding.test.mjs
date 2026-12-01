import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { readdirSync } from 'node:fs';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';

const page = readFileSync(new URL('../src/routes/+page.svelte', import.meta.url), 'utf8');
const demo = readFileSync(new URL('../src/lib/demoPackage.ts', import.meta.url), 'utf8');

test('first-time visitors receive a repeatable guided tour', () => {
    assert.match(page, /60-second product tour/);
    assert.match(page, /tracelens-tour-seen-v1/);
    assert.match(page, /Take the 60-second tour/);
});

test('the sample package contains four clearly synthetic PDF types', () => {
    assert.match(page, /Quick sample · 4 PDFs/);
    assert.match(page, /Extended sample · 32 PDFs/);
    assert.match(page, /createDemoPackage\(\)/);
    assert.deepEqual(
        [...demo.matchAll(/name: '([^']+\.pdf)'/g)].map((match) => match[1]),
        [
            'demo_bank_statement.pdf',
            'demo_ssm_registration.pdf',
            'demo_audited_financials.pdf',
            'demo_tax_return.pdf'
        ]
    );
    assert.match(demo, /SYNTHETIC TEST DATA - NOT AN OFFICIAL FINANCIAL DOCUMENT/);
    assert.match(demo, /Statement of Account/);
    assert.match(demo, /Company Registration Profile/);
    assert.match(demo, /Financial Statements/);
    assert.match(demo, /Company Tax Return/);
    assert.match(demo, /Income computation summary/);
    assert.match(demo, /Statement reconciliation/);
    assert.match(demo, /const columns = \[52, 116, 385, 490, 543\]/);
});

test('the extended synthetic sample contains 32 valid bundled PDFs', () => {
    const root = fileURLToPath(new URL('../src/lib/fixtures/large-package/', import.meta.url));
    const paths = [];
    function collect(directory) {
        for (const item of readdirSync(directory, { withFileTypes: true })) {
            const path = join(directory, item.name);
            if (item.isDirectory()) collect(path);
            else if (item.name.endsWith('.pdf')) paths.push(path);
        }
    }
    collect(root);
    assert.equal(paths.length, 32);
    for (const path of paths) assert.equal(readFileSync(path).subarray(0, 5).toString(), '%PDF-');
    assert.match(page, /createLargeDemoPackage\(\)/);
});

test('assessment tabs use one explicit state transition and retain diagnostics', () => {
    assert.match(page, /function selectView\(viewId: string\)/);
    assert.match(page, /onclick=\{\(\) => selectView\(view.id\)\}/);
    assert.match(page, /No calculated metrics are available/);
});
