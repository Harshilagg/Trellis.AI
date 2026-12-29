import 'server-only';
import { headers } from 'next/headers';
import { notFound } from 'next/navigation';
import createClient from 'openapi-fetch';
import { sentence } from '@/lib/names';
import type { components, paths } from './schema';

/** The only way to data: trellis_api, called from the server, never from the browser. */
export const API_URL = process.env.TRELLIS_API_URL ?? 'http://127.0.0.1:8600';

export type Schemas = components['schemas'];

export async function api() {
  // the access password, if there is one: the browser sent it and the API asks for it too
  const authorization = (await headers()).get('authorization');
  return createClient<paths>({
    baseUrl: API_URL,
    cache: 'no-store',
    headers: authorization ? { authorization } : {},
  });
}

interface Reply<T> {
  data?: T;
  error?: unknown;
  response: Response;
}

/** What the API says is wrong. Its messages are written for people. */
export function messageOf(error: unknown): string {
  const text = (error as { error?: { message?: unknown } } | undefined)?.error?.message;
  return typeof text === 'string' && text
    ? sentence(text)
    : 'Something went wrong. The terminal that runs this says more.';
}

/** For pages: the data, or the right other page. */
export async function read<T>(call: Promise<Reply<T>>): Promise<T> {
  const { data, error, response } = await call;
  if (response.status === 404) notFound();
  if (!response.ok) throw new Error(messageOf(error));
  return data as T;
}

/** For forms: the data, or a message to show beside the form. */
export async function attempt<T>(
  call: Promise<Reply<T>>,
): Promise<{ data: T; error?: undefined } | { error: string }> {
  let reply: Reply<T>;
  try {
    reply = await call;
  } catch {
    return { error: "The API isn't answering. Check the terminal that runs it." };
  }
  if (!reply.response.ok) return { error: messageOf(reply.error) };
  return { data: reply.data as T };
}
