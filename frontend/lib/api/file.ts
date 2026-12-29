import 'server-only';
import { headers } from 'next/headers';
import { API_URL } from './client';

/** Hands a file of the API on to the browser, always as a download. */
export async function download(path: string): Promise<Response> {
  const authorization = (await headers()).get('authorization');
  const reply = await fetch(API_URL + path, {
    cache: 'no-store',
    headers: authorization ? { authorization } : {},
  });
  if (!reply.ok) return new Response('This file is no longer here.', { status: reply.status });
  return new Response(reply.body, {
    headers: {
      'content-type': reply.headers.get('content-type') ?? 'application/octet-stream',
      'content-disposition': reply.headers.get('content-disposition') ?? 'attachment',
    },
  });
}
