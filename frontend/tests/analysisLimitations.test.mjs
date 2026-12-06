import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import ts from 'typescript';

const source = readFileSync(new URL('../src/lib/analysisLimitations.ts', import.meta.url), 'utf8');
const code = ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.ESNext } }).outputText;
const { analysisLimitations, assessmentOrigin } = await import(`data:text/javascript,${encodeURIComponent(code)}`);

test('fallback and partial retrieval are visible limitations independent of PDF success', () => {
    const result = {
        errors: [
            { node: 'assess_5c', message: 'LLM unavailable; used deterministic 5C fallback: quota' },
            { node: 'summarise', message: 'LLM unavailable; used deterministic summary fallback: quota' }
        ],
        retrieval: { status: 'partial' },
        package_inventory: { extracted_documents: 32, failed_documents: 0 }
    };
    const limitations = analysisLimitations(result);
    assert.equal(limitations.length, 3);
    assert.match(limitations.join(' '), /not mean the document is absent/);
    assert.match(assessmentOrigin(result), /not an AI-generated assessment/);
});

test('successful analysis without reported gaps has no extra warning', () => {
    assert.deepEqual(analysisLimitations({ errors: [], retrieval: { status: 'complete' } }), []);
    assert.match(assessmentOrigin({ errors: [] }), /AI-generated assessment/);
});
