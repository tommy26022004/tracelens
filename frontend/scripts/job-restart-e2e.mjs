import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { readFile } from 'node:fs/promises';
import path from 'node:path';

const api = process.env.TRACELENS_API_URL ?? 'http://localhost:8000';
const wait = (milliseconds) => new Promise((resolve) => setTimeout(resolve, milliseconds));
const fixture = path.resolve('../data/ordered_tests_v1/11_evidence_page_3/upload');
const files = ['bank.pdf', 'financials.pdf', 'management.pdf', 'ssm.pdf', 'tax.pdf'];
const form = new FormData();
for (const name of files) form.append('files', new Blob([await readFile(path.join(fixture, name))], { type: 'application/pdf' }), name);

const started = await fetch(`${api}/api/applications/analyse/jobs`, { method: 'POST', body: form });
assert.equal(started.status, 200);
const { job_id: jobId } = await started.json();
let before;
for (let attempt = 0; attempt < 30; attempt++) {
    before = await (await fetch(`${api}/api/applications/analyse/jobs/${jobId}`)).json();
    if (before.status === 'processing') break;
    await wait(250);
}
assert.equal(before.status, 'processing');
execFileSync('docker', ['compose', 'restart', 'backend'], { cwd: path.resolve('..'), stdio: 'ignore' });
let after;
for (let attempt = 0; attempt < 60; attempt++) {
    try {
        after = await (await fetch(`${api}/api/applications/analyse/jobs/${jobId}`)).json();
        if (after.status === 'failed') break;
    } catch {}
    await wait(500);
}
assert.equal(after?.status, 'failed');
assert.equal(after?.phase, 'interrupted');
assert.match(after?.error ?? '', /upload.*again/i);
assert.ok(after.progress < 100);
process.stdout.write(JSON.stringify({ case: 'JOB-001', jobId, before: before.status, after: after.status, phase: after.phase, progress: after.progress }) + '\n');
