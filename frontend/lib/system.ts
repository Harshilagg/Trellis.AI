import 'server-only';
import { cache } from 'react';
import { api, read } from './api/client';

/** One system, read once for a page and its layout. */
export const system = cache(async (id: string) =>
  read((await api()).GET('/api/v1/targets/{target_id}', { params: { path: { target_id: id } } })),
);

export type SystemProps = { params: Promise<{ id: string }> };
