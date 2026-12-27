import { createClient } from '@/lib/supabase/server';

// Supabase pauses Free projects that get too little database activity over a
// week, which takes the whole app down. The cron jobs in vercel.json call this
// route a few times a day so the project always has some. It only reads one
// public row, so it needs no secret.
export async function GET() {
  const supabase = await createClient();
  const { data, error } = await supabase.from('questions').select('id').limit(1);
  const ok = !error && data.length === 1;
  if (!ok) console.error('keep-alive: database check failed', error?.message ?? 'no question found');
  return Response.json({ ok }, { status: ok ? 200 : 503, headers: { 'Cache-Control': 'no-store' } });
}
