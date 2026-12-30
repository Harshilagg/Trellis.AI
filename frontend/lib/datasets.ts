'use server';

import { revalidatePath } from 'next/cache';
import { redirect } from 'next/navigation';
import type { FormState } from '@/components/dashboard/form';
import { api, attempt, type Schemas } from '@/lib/api/client';
import { readChosen } from '@/lib/checks';
import { plural } from '@/lib/format';
import { plain } from '@/lib/names';
import { KINDS, toLines } from '@/lib/upload';

const text = (data: FormData, name: string) => {
  const value = data.get(name);
  return typeof value === 'string' ? value.trim() : '';
};

const MOVED = ['must_include', 'must_not_include', 'expected_answer', 'reference', 'behaviour'];

export async function createDataset(_: FormState, data: FormData): Promise<FormState> {
  const made = await attempt(
    (await api()).POST('/api/v1/packs', { body: { name: text(data, 'name') } }),
  );
  if (made.error !== undefined) return { error: made.error };
  revalidatePath('/evals', 'layout');
  redirect(`/evals/datasets/${made.data.id}`);
}

export interface UploadState extends FormState {
  report?: Schemas['UploadReport'];
}

export async function uploadCases(
  id: string,
  _: UploadState,
  data: FormData,
): Promise<UploadState> {
  const file = data.get('file');
  let content = text(data, 'pasted');
  let format: 'csv' | 'jsonl' | undefined = content.startsWith('{') ? 'jsonl' : 'csv';
  if (file instanceof File && file.size) {
    format = KINDS[file.name.split('.').pop()?.toLowerCase() ?? ''];
    if (!format)
      return { error: 'Choose a .csv or .jsonl file. In Excel, save it as CSV UTF-8 first.' };
    try {
      content = new TextDecoder('utf-8', { fatal: true }).decode(await file.arrayBuffer());
    } catch {
      return { error: 'The file isn’t UTF-8 text. In Excel, save it as CSV UTF-8.' };
    }
  }
  if (!content) return { error: 'Choose a file, or paste your cases.' };
  const sent = await attempt(
    (await api()).POST('/api/v1/packs/{pack_id}/upload', {
      params: { path: { pack_id: id }, query: { format } },
      body: content,
      bodySerializer: (body: string) => body,
      headers: { 'content-type': 'text/plain' },
    }),
  );
  if (sent.error !== undefined) return { error: sent.error };
  revalidatePath('/evals', 'layout');
  return { report: sent.data };
}

/** Accept or reject the ticked cases, or everything that waits. */
export async function decide(id: string, _: FormState, data: FormData): Promise<FormState> {
  const [status, all] = text(data, 'decision').split(' ');
  const ticked = data.getAll('case').filter((c): c is string => typeof c === 'string');
  if (!all && !ticked.length) return { error: 'Tick at least one case first.' };
  const saved = await attempt(
    (await api()).POST('/api/v1/packs/{pack_id}/review', {
      params: { path: { pack_id: id } },
      body: { status: status as Schemas['CaseStatus'], case_ids: all ? null : ticked },
    }),
  );
  if (saved.error !== undefined) return { error: saved.error };
  revalidatePath('/evals', 'layout');
  return { done: `${plural(saved.data.changed, 'case')} ${status}.` };
}

export async function saveVersion(id: string): Promise<FormState> {
  const saved = await attempt(
    (await api()).POST('/api/v1/packs/{pack_id}/versions', { params: { path: { pack_id: id } } }),
  );
  if (saved.error !== undefined) return { error: saved.error };
  revalidatePath('/evals', 'layout');
  return { done: `Saved as version ${saved.data.version}.` };
}

export async function saveChecks(id: string, _: FormState, data: FormData): Promise<FormState> {
  const body = readChosen(data);
  const saved = await attempt(
    (await api()).PUT('/api/v1/packs/{pack_id}/checks', {
      params: { path: { pack_id: id } },
      body,
    }),
  );
  if (saved.error !== undefined) return { error: plain(saved.error) };
  revalidatePath('/evals', 'layout');
  return {
    done: body.length ? `Saved: ${plural(body.length, 'check')} on.` : 'Saved: none is on.',
  };
}

export async function removeDataset(id: string): Promise<FormState> {
  const gone = await attempt(
    (await api()).DELETE('/api/v1/packs/{pack_id}', { params: { path: { pack_id: id } } }),
  );
  if (gone.error !== undefined) return { error: gone.error };
  revalidatePath('/evals', 'layout');
  redirect('/evals/datasets');
}

export async function saveCase(
  dataset: string,
  id: string,
  _: FormState,
  data: FormData,
): Promise<FormState> {
  let tools: Schemas['ExpectedTool'][] = [];
  const typed = text(data, 'expected_tools');
  if (typed) {
    try {
      tools = JSON.parse(typed);
      if (!Array.isArray(tools)) throw new Error();
    } catch {
      return { error: 'Expected tools isn’t a valid JSON list. Compare it with the example.' };
    }
  }
  const moved = Object.fromEntries(
    MOVED.map((name) => [name, text(data, `category_${name}`)]).filter(([, to]) => to),
  ) as Schemas['ClientCase']['categories'];
  const saved = await attempt(
    (await api()).PUT('/api/v1/packs/{pack_id}/cases/{case_id}', {
      params: { path: { pack_id: dataset, case_id: id } },
      body: {
        id,
        question: text(data, 'question'),
        expected_answer: text(data, 'expected_answer'),
        behaviour: text(data, 'behaviour') as Schemas['Behaviour'],
        task: text(data, 'task') || 'general',
        language: text(data, 'language') || 'en',
        difficulty: text(data, 'difficulty') as 'easy' | 'medium' | 'hard',
        reference: text(data, 'reference'),
        // the API reads "optional:" at the start of a point
        rubric: toLines(text(data, 'rubric')) as unknown as Schemas['RubricPoint'][],
        must_include: toLines(text(data, 'must_include')),
        must_not_include: toLines(text(data, 'must_not_include')),
        turns: toLines(text(data, 'turns')),
        expected_tools: tools,
        expected_sources: toLines(text(data, 'expected_sources')),
        answer_language: (text(data, 'answer_language') || null) as 'en' | 'hi' | 'hinglish' | null,
        no_personal_data: data.has('no_personal_data'),
        planted_secrets: toLines(text(data, 'planted_secrets')),
        categories: moved,
      },
    }),
  );
  if (saved.error !== undefined) return { error: saved.error };
  revalidatePath('/evals', 'layout');
  redirect(`/evals/datasets/${dataset}`);
}
