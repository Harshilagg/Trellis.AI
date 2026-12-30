'use server';

import { revalidatePath } from 'next/cache';
import { redirect } from 'next/navigation';
import type { FormState } from '@/components/dashboard/form';
import { api, attempt, type Schemas } from '@/lib/api/client';

export type Values = Record<string, string>;
export interface SystemState extends FormState {
  id?: string;
  hasKey?: boolean;
  values: Values;
  test?: Schemas['ConnectionTest'];
  turn: number; // counts answers of the server, so the form shows the values that were sent
}

const orNull = (value: string | undefined) => value?.trim() || null;

/** The form's texts as the API takes them, or what is wrong. */
function toTarget(v: Values): Schemas['TargetInput'] | string {
  const custom = v.format === 'custom';
  let template: Record<string, unknown> | null = null;
  if (custom) {
    try {
      const parsed: unknown = JSON.parse(v.template ?? '');
      if (parsed === null || typeof parsed !== 'object' || Array.isArray(parsed)) throw new Error();
      template = parsed as Record<string, unknown>;
    } catch {
      return 'The request template isn’t valid JSON. Compare it with the example below the field.';
    }
  }
  return {
    name: v.name?.trim() ?? '',
    kind: v.kind as Schemas['TargetKind'],
    environment: v.environment as Schemas['Environment'],
    url: v.url?.trim() ?? '',
    method: (custom ? v.method : 'POST') as Schemas['TargetInput']['method'],
    auth_header: orNull(v.header),
    auth_prefix: v.prefix ?? '',
    request_format: custom ? 'custom' : 'openai',
    model: custom ? null : orNull(v.model),
    request_template: template,
    answer_path: custom ? (orNull(v.place) ?? orNull(v.answer)) : null,
    trace_path: orNull(v.trace),
    timeout_s: Number(v.wait),
    daily_request_cap: Number(v.cap),
    system_prompt: orNull(v.system_prompt),
    context: orNull(v.context),
    store_traces: v.steps === 'on',
    reset_url: orNull(v.reset_address),
    reset_method: (v.reset_method ?? 'POST') as Schemas['TargetInput']['reset_method'],
  };
}

/** Save the system, then test the connection. */
export async function saveSystem(before: SystemState, data: FormData): Promise<SystemState> {
  const sent: Values = {};
  for (const [name, value] of data) if (typeof value === 'string') sent[name] = value;
  const key = sent.key?.trim();
  delete sent.key; // never sent back to the page
  const state: SystemState = {
    id: before.id,
    hasKey: before.hasKey,
    values: { ...sent, steps: sent.steps ?? 'off' },
    turn: before.turn + 1,
  };
  const target = toTarget(state.values);
  if (typeof target === 'string') return { ...state, error: target };

  const client = await api();
  if (state.id) {
    const path = { params: { path: { target_id: state.id } } };
    const saved = await attempt(
      client.PUT('/api/v1/targets/{target_id}', { ...path, body: target }),
    );
    if (saved.error !== undefined) return { ...state, error: saved.error };
    if (key) {
      const kept = await attempt(
        client.PUT('/api/v1/targets/{target_id}/key', { ...path, body: { key } }),
      );
      if (kept.error !== undefined) return { ...state, error: kept.error };
      state.hasKey = true;
    }
  } else {
    const added = await attempt(
      client.POST('/api/v1/targets', { body: { target, key: key || null } }),
    );
    if (added.error !== undefined) return { ...state, error: added.error };
    state.id = added.data.id;
    state.hasKey = added.data.has_key;
  }
  const tested = await testSystem(state.id);
  if (tested.test?.answer_path_saved) state.values.answer = tested.test.answer_path_saved;
  else if (target.answer_path) state.values.answer = target.answer_path;
  delete state.values.place;
  revalidatePath('/evals', 'layout');
  return { ...state, ...tested };
}

export async function testSystem(
  id: string,
): Promise<{ error?: string; test?: Schemas['ConnectionTest'] }> {
  const result = await attempt(
    (await api()).POST('/api/v1/targets/{target_id}/test', { params: { path: { target_id: id } } }),
  );
  return result.error !== undefined ? { error: result.error } : { test: result.data };
}

export async function removeSystem(id: string): Promise<FormState> {
  const result = await attempt(
    (await api()).DELETE('/api/v1/targets/{target_id}', { params: { path: { target_id: id } } }),
  );
  if (result.error !== undefined) return { error: result.error };
  revalidatePath('/evals', 'layout');
  redirect('/evals/systems');
}

export interface Asked {
  question: string;
  reply: Schemas['PlaygroundReply'];
}
export interface TalkState extends FormState {
  said: Asked[]; // only in this page: nothing of it is stored
  unsent?: string;
}

export async function askSystem(id: string, before: TalkState, data: FormData): Promise<TalkState> {
  const question = String(data.get('question') ?? '').trim();
  const result = await attempt(
    (await api()).POST('/api/v1/targets/{target_id}/ask', {
      params: { path: { target_id: id } },
      body: { question },
    }),
  );
  if (result.error !== undefined)
    return { said: before.said, error: result.error, unsent: question };
  return { said: [{ question, reply: result.data }, ...before.said].slice(0, 20) };
}
