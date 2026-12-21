// Run: node --experimental-detect-module worker/test.mjs
import assert from 'node:assert';
import worker from './index.js';

async function dispatches(time, runs, listStatus = 200) {
  let sent = 0;
  globalThis.fetch = async (url, init) => {
    if (init.method === 'POST') { sent++; return new Response('{}'); }
    return new Response(JSON.stringify({ workflow_runs: runs }), { status: listStatus });
  };
  await worker.scheduled({ scheduledTime: Date.parse(time) }, { REPO: 'a/b', GITHUB_TOKEN: 'x' });
  return sent;
}
const run = (display_title, status, conclusion) => ({ display_title, status, conclusion });
const winter = '2026-12-22T13:00:00Z', email = 'Daily dashboard email';

assert.equal(await dispatches(winter, []), 1);
assert.equal(await dispatches('2026-12-22T12:00:00Z', []), 0); // 7 AM in winter
assert.equal(await dispatches('2026-07-01T12:00:00Z', []), 1); // 8 AM in summer
assert.equal(await dispatches('2026-07-01T13:00:00Z', []), 0); // 9 AM in summer
assert.equal(await dispatches(winter, [run(email, 'completed', 'success')]), 0);
assert.equal(await dispatches(winter, [run(email, 'in_progress', null)]), 0);
assert.equal(await dispatches(winter, [run(email, 'completed', 'failure')]), 1);
assert.equal(await dispatches(winter, [run('Rebuild page', 'completed', 'success')]), 1);
await assert.rejects(dispatches(winter, [], 401));
console.log('ok');
