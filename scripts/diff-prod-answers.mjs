// Read-only: compare every question's correctAnswer in PROD Supabase against
// the local content/ files. Catches "fixed locally but never re-seeded" drift.
// Paginates around the PostgREST 1000-row cap.
import { readFileSync, readdirSync } from 'node:fs';

const env = Object.fromEntries(
  readFileSync(new URL('../.env.local', import.meta.url), 'utf8')
    .split('\n')
    .filter((l) => l.includes('=') && !l.trim().startsWith('#'))
    .map((l) => [l.slice(0, l.indexOf('=')).trim(), l.slice(l.indexOf('=') + 1).trim()]),
);
const URL_ = env.NEXT_PUBLIC_SUPABASE_URL;
const KEY = env.SUPABASE_SERVICE_ROLE_KEY || env.NEXT_PUBLIC_SUPABASE_ANON_KEY;

// ---- local ----
const qdir = new URL('../content/questions/', import.meta.url);
const local = new Map();
for (const f of readdirSync(qdir).filter((f) => f.endsWith('.json'))) {
  for (const q of JSON.parse(readFileSync(new URL(f, qdir), 'utf8'))) {
    local.set(q.id, { ...q, _file: f });
  }
}

// ---- prod (paginated) ----
const PAGE = 500;
const remote = new Map();
for (let from = 0; ; from += PAGE) {
  const res = await fetch(
    `${URL_}/rest/v1/questions?select=id,section,type,stem,choices,correct_answer,explanation&order=id`,
    { headers: { apikey: KEY, Authorization: `Bearer ${KEY}`, Range: `${from}-${from + PAGE - 1}` } },
  );
  if (!res.ok) { console.error('fetch failed', res.status, await res.text()); process.exit(1); }
  const rows = await res.json();
  for (const r of rows) remote.set(r.id, r);
  if (rows.length < PAGE) break;
}

console.log(`local: ${local.size} questions | prod: ${remote.size} questions`);

// Key-order-insensitive: PostgREST returns jsonb with its own key ordering.
const sortKeys = (v) =>
  v === null || typeof v !== 'object'
    ? v
    : Array.isArray(v)
      ? v.map(sortKeys)
      : Object.fromEntries(Object.keys(v).sort().map((k) => [k, sortKeys(v[k])]));
const norm = (v) => JSON.stringify(sortKeys(v));
let drift = 0, missing = 0, extra = 0;

for (const [id, q] of local) {
  const r = remote.get(id);
  if (!r) { missing++; if (missing <= 15) console.log(`  MISSING IN PROD  ${id}  (${q._file})`); continue; }
  if (norm(q.correctAnswer) !== norm(r.correct_answer)) {
    drift++;
    console.log(`\n  ANSWER DRIFT  ${id}  (${q._file})`);
    console.log(`     local: ${norm(q.correctAnswer)}`);
    console.log(`     prod : ${norm(r.correct_answer)}`);
  }
  const lc = norm((q.choices ?? []).map((c) => `${c.key}:${c.text}`));
  const rc = norm((r.choices ?? []).map((c) => `${c.key}:${c.text}`));
  if (lc !== rc) {
    drift++;
    console.log(`\n  CHOICES DRIFT  ${id}  (${q._file})`);
    console.log(`     local: ${lc.slice(0, 220)}`);
    console.log(`     prod : ${rc.slice(0, 220)}`);
  }
}
for (const id of remote.keys()) if (!local.has(id)) { extra++; if (extra <= 15) console.log(`  EXTRA IN PROD (stale row)  ${id}`); }

console.log(`\nsummary: ${drift} drifted, ${missing} missing in prod, ${extra} stale-only-in-prod`);
