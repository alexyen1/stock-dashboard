// Add/remove stocks from the dashboard page: checks the passphrase, then starts the "tickers" GitHub workflow,
// which looks the stock up, edits config.yml and rebuilds the page. GET /status reports how that run went.
// It also starts the daily email on a timer (see daily()).
// shortcut: no rate limit on passphrase guesses; fine with a long random passphrase, add Cloudflare rate limiting if it's ever short.

const SYMBOL = /^[A-Z0-9.^=-]{1,15}$/;

const reply = (env, body, status = 200) => new Response(body == null ? null : JSON.stringify(body), {
  status,
  headers: {
    'content-type': 'application/json',
    'access-control-allow-origin': env.ALLOWED_ORIGIN,
    'access-control-allow-methods': 'GET, POST',
    'access-control-allow-headers': 'content-type',
  },
});

const github = (env, path, init = {}) => fetch(`https://api.github.com/repos/${env.REPO}${path}`, {
  ...init,
  headers: {
    authorization: `Bearer ${env.GITHUB_TOKEN}`,
    accept: 'application/vnd.github+json',
    'user-agent': 'stock-dashboard-worker',
    'content-type': 'application/json',
  },
});

async function samePassphrase(given, real) {
  const enc = new TextEncoder();
  const [a, b] = await Promise.all([given, real].map(s => crypto.subtle.digest('SHA-256', enc.encode(s))));
  return crypto.subtle.timingSafeEqual(a, b);
}

async function request(req, env) {
  let b;
  try { b = await req.json(); } catch { return reply(env, { error: 'Bad request.' }, 400); }
  if (typeof b.passphrase !== 'string' || !(await samePassphrase(b.passphrase, env.PASSPHRASE))) {
    return reply(env, { error: 'Wrong passphrase.' }, 403);
  }
  const symbol = String(b.symbol || '').trim().toUpperCase();
  if (!['add', 'remove'].includes(b.action) || !SYMBOL.test(symbol)) {
    return reply(env, { error: "That doesn't look like a stock symbol." }, 400);
  }
  // Percent below/above today's price; the workflow turns them into dollar levels.
  const pct = (v, max) => (v === '' || v == null ? '' : Number(v) > 0 && Number(v) < max ? String(Number(v)) : null);
  const below_pct = pct(b.below_pct, 100), above_pct = pct(b.above_pct, 1000);
  if (below_pct === null || above_pct === null) {
    return reply(env, { error: 'Percentages must be more than 0, and under 100 for "falls below".' }, 400);
  }

  const id = crypto.randomUUID();
  const inputs = { action: b.action, symbol, request_id: id };
  if (b.action === 'add') Object.assign(inputs, { name: String(b.name || '').trim().slice(0, 60), below_pct, above_pct });
  const r = await github(env, '/actions/workflows/tickers.yml/dispatches', {
    method: 'POST', body: JSON.stringify({ ref: 'main', inputs }),
  });
  if (!r.ok) return reply(env, { error: `GitHub refused the request (${r.status}). Check the Worker's GITHUB_TOKEN.` }, 502);
  return reply(env, { id }, 202);
}

async function status(url, env) {
  const id = url.searchParams.get('id') || '';
  if (!/^[0-9a-f-]{36}$/.test(id)) return reply(env, { error: 'Bad id.' }, 400);
  const runs = await (await github(env, '/actions/workflows/tickers.yml/runs?event=workflow_dispatch&per_page=20')).json();
  const run = (runs.workflow_runs || []).find(r => r.display_title.includes(`[${id}]`));
  if (!run) return reply(env, { state: 'queued' });
  if (run.status !== 'completed') return reply(env, { state: 'running' });

  // The workflow prints one "RESULT: ..." line; read it from the job log for a plain-language message.
  let message = '';
  const jobs = await (await github(env, `/actions/runs/${run.id}/jobs`)).json();
  if (jobs.jobs?.length) {
    const r = await github(env, `/actions/jobs/${jobs.jobs[0].id}/logs`, { redirect: 'manual' });
    const where = r.headers.get('location'); // signed log URL; must be fetched without our GitHub token
    const log = where ? await (await fetch(where)).text() : '';
    message = [...log.matchAll(/RESULT: (.*)/g)].pop()?.[1].trim() || '';
  }
  const ok = run.conclusion === 'success';
  return reply(env, { state: ok ? 'done' : 'failed', message: message || (ok ? 'Done.' : "Something went wrong; see the repo's Actions tab.") });
}

// Cron ticks every 15 minutes from 8:00 to 8:45 AM Eastern; each one starts the daily email unless today's is running or done.
async function daily(time, env) {
  const hour = new Intl.DateTimeFormat('en-US', { timeZone: 'America/New_York', hour: 'numeric', hourCycle: 'h23' }).format(time);
  if (Number(hour) !== 8) return; // the cron is in UTC, so it covers both the summer and winter hour
  const since = `${new Date(time).toISOString().slice(0, 10)}T05:00:00Z`;
  const list = await github(env, `/actions/workflows/daily.yml/runs?per_page=100&created=${encodeURIComponent('>=' + since)}`);
  if (!list.ok) throw new Error(`GitHub refused to list runs (${list.status})`);
  const { workflow_runs } = await list.json();
  if (workflow_runs.some(r => r.display_title.includes('email') && (r.status !== 'completed' || r.conclusion === 'success'))) return;
  const r = await github(env, '/actions/workflows/daily.yml/dispatches', {
    method: 'POST', body: JSON.stringify({ ref: 'main', inputs: { email: 'true' } }),
  });
  if (!r.ok) throw new Error(`GitHub refused to start the daily email (${r.status})`);
}

export default {
  async scheduled(event, env) {
    await daily(event.scheduledTime, env);
  },
  async fetch(req, env) {
    if (!env.PASSPHRASE || env.PASSPHRASE.length < 12 || !env.GITHUB_TOKEN) {
      return reply(env, { error: 'The Worker is missing its PASSPHRASE (12+ characters) or GITHUB_TOKEN secret.' }, 500);
    }
    const url = new URL(req.url);
    if (req.method === 'OPTIONS') return reply(env, null, 204);
    if (req.method === 'POST' && url.pathname === '/tickers') return request(req, env);
    if (req.method === 'GET' && url.pathname === '/status') return status(url, env);
    return reply(env, { error: 'Not found.' }, 404);
  },
};
