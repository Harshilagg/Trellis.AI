import { createHash, timingSafeEqual } from 'node:crypto';

/** The rules that trellis_api/auth.py has too, so that neither part can be reached around the other. */
const SHORTEST = 12;
const LOCAL = new Set(['127.0.0.1', 'localhost']);

export const password = () => process.env.TRELLIS_ACCESS_PASSWORD || null;
export const nameOf = (host: string | null) => (host ?? '').replace(/:\d+$/, '').toLowerCase();

/** Without a password only these names are answered: no website can point its own name here. */
export const isLocalName = (host: string | null) => LOCAL.has(nameOf(host));

/** Why the server may not listen there, or null. */
export function refusal(address: string | null, secret: string | null): string | null {
  const host = (address ?? '0.0.0.0').replace(/^\[|\]$/g, ''); // Next.js listens everywhere unless told
  if (host === 'localhost' || host === '::1' || /^127\.\d+\.\d+\.\d+$/.test(host)) return null;
  if (!secret)
    return `other computers could reach ${host}: set TRELLIS_ACCESS_PASSWORD first, or use -H 127.0.0.1`;
  if (secret.length < SHORTEST)
    return `TRELLIS_ACCESS_PASSWORD needs at least ${SHORTEST} characters`;
  return null;
}

const digest = (text: string) => createHash('sha256').update(text).digest();

/** Whether a Basic authorization header holds the password. The name in it doesn't matter. */
export function opens(header: string | null, secret: string): boolean {
  const sent = /^basic (.+)$/i.exec(header ?? '')?.[1];
  if (!sent) return false;
  const text = Buffer.from(sent, 'base64').toString('utf8');
  return timingSafeEqual(digest(text.slice(text.indexOf(':') + 1)), digest(secret));
}
