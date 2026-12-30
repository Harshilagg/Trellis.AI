'use server';

import { revalidatePath } from 'next/cache';
import { redirect } from 'next/navigation';
import type { FormState } from '@/components/dashboard/form';
import { api, attempt, type Schemas } from '@/lib/api/client';
import { readChosen } from '@/lib/checks';

const text = (data: FormData, name: string) => String(data.get(name) ?? '').trim();
const texts = (data: FormData, name: string) => data.getAll(name).map(String).filter(Boolean);

/** The form as the API takes it, or what is missing. */
function toSpec(data: FormData): Schemas['RunSpec'] | string {
  const compare = text(data, 'what') === 'models';
  const models = compare ? texts(data, 'model') : [];
  const system = compare ? '' : text(data, 'system');
  if (compare && !models.length) return 'Choose at least one model.';
  if (!compare && !system) return 'Choose a system.';
  const [dataset, version] = text(data, 'dataset').split('@');
  const areas = texts(data, 'area');
  if (!dataset && !areas.length) return 'Choose a dataset.';
  const sector = text(data, 'sector');
  const whole = areas.length === Number(text(data, 'areas'));
  return {
    target_id: system || null,
    models,
    client_pack: dataset ? { pack_id: dataset, version: version ? Number(version) : null } : null,
    trellis: areas.length
      ? whole
        ? [{ sector }]
        : areas.map((subsector) => ({ sector, subsector }))
      : [],
    judge: data.has('grader'),
    release_label: text(data, 'release') || null,
    repeats: Number(text(data, 'repeats')) || 1,
    max_cases: Number(text(data, 'most')) || null,
    system_prompt: text(data, 'system_prompt') || null,
    context: text(data, 'context') || null,
    checks: readChosen(data),
  };
}

export interface PlanState extends FormState {
  estimate?: Schemas['Estimate'];
  turn: number;
}

/** Shows what a run would take, or starts it. Only starting sends anything to a system. */
export async function planRun(before: PlanState, data: FormData): Promise<PlanState> {
  const turn = before.turn + 1;
  const spec = toSpec(data);
  if (typeof spec === 'string') return { error: spec, turn };
  const client = await api();
  if (data.get('do') !== 'start') {
    const found = await attempt(client.POST('/api/v1/runs/estimate', { body: spec }));
    return found.error !== undefined
      ? { error: found.error, turn }
      : { estimate: found.data, turn };
  }
  const started = await attempt(client.POST('/api/v1/runs', { body: spec }));
  if (started.error !== undefined) return { ...before, error: started.error, turn };
  revalidatePath('/evals', 'layout');
  redirect(`/evals/runs/${started.data.run.id}`);
}

export async function cancelRun(id: string): Promise<FormState> {
  const result = await attempt(
    (await api()).POST('/api/v1/runs/{run_id}/cancel', { params: { path: { run_id: id } } }),
  );
  revalidatePath('/evals', 'layout');
  return { error: result.error };
}

export async function resumeRun(id: string): Promise<FormState> {
  const result = await attempt(
    (await api()).POST('/api/v1/runs/{run_id}/resume', { params: { path: { run_id: id } } }),
  );
  revalidatePath('/evals', 'layout');
  return { error: result.error };
}

export async function makeReport(id: string, _: FormState, data: FormData): Promise<FormState> {
  const made = await attempt(
    (await api()).POST('/api/v1/runs/{run_id}/reports', {
      params: { path: { run_id: id } },
      body: { format: data.get('format') === 'json' ? 'json' : 'html' },
    }),
  );
  if (made.error !== undefined) return { error: made.error };
  revalidatePath('/evals', 'layout');
  redirect('/evals/reports');
}
