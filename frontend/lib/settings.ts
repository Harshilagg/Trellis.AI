'use server';

import { revalidatePath } from 'next/cache';
import type { FormState } from '@/components/dashboard/form';
import { api, attempt } from '@/lib/api/client';

export async function saveSettings(_: FormState, data: FormData): Promise<FormState> {
  const saved = await attempt(
    (await api()).PUT('/api/v1/settings', {
      body: {
        retention_days: Number(data.get('retention_days')),
        allow_outside_processing: data.has('allow'),
        outside_providers: data.getAll('provider').map(String),
      },
    }),
  );
  if (saved.error !== undefined) return { error: saved.error };
  revalidatePath('/evals', 'layout');
  return { done: 'Saved.' };
}

export interface TokenState extends FormState {
  secret?: string; // shown once, never stored
}

export async function createToken(_: TokenState, data: FormData): Promise<TokenState> {
  const made = await attempt(
    (await api()).POST('/api/v1/tokens', { body: { name: String(data.get('name') ?? '').trim() } }),
  );
  if (made.error !== undefined) return { error: made.error };
  revalidatePath('/evals/settings');
  return { secret: made.data.secret };
}

export async function revokeToken(id: string): Promise<FormState> {
  const gone = await attempt(
    (await api()).DELETE('/api/v1/tokens/{token_id}', { params: { path: { token_id: id } } }),
  );
  if (gone.error !== undefined) return { error: gone.error };
  revalidatePath('/evals/settings');
  return {};
}

export async function deleteAll(_: FormState, data: FormData): Promise<FormState> {
  const gone = await attempt(
    (await api()).POST('/api/v1/delete-all-data', {
      body: { confirm: String(data.get('confirm') ?? '') },
    }),
  );
  if (gone.error !== undefined) return { error: gone.error };
  revalidatePath('/evals', 'layout');
  return { done: 'All your data was deleted.' };
}
