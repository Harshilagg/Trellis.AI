import { NextResponse, type NextRequest } from 'next/server';
import { isLocalName, opens, password } from '@/lib/access';
import { movedTo } from '@/lib/moved';

const SAFE = new Set(['GET', 'HEAD', 'OPTIONS']);

function policy(nonce: string): string {
  const dev = process.env.NODE_ENV === 'development';
  return [
    "default-src 'none'",
    `script-src 'self' 'nonce-${nonce}' 'strict-dynamic'${dev ? " 'unsafe-eval'" : ''}`,
    `style-src 'self' ${dev ? "'unsafe-inline'" : `'nonce-${nonce}'`}`,
    "img-src 'self'",
    "font-src 'self'",
    "connect-src 'self'",
    "form-action 'self'",
    "base-uri 'none'",
    "frame-ancestors 'none'",
  ].join('; ');
}

/** The downloadable report is a page of its own: it may filter its rows, and reach nothing. */
const REPORT_POLICY =
  "sandbox allow-scripts; default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'";

/** Who may not come in, or null. There is no sign-in, so this is what keeps others out. */
function refuse(request: NextRequest): NextResponse | null {
  const host = request.headers.get('host');
  const secret = password();
  if (secret && !opens(request.headers.get('authorization'), secret))
    return new NextResponse('The access password is needed.', {
      status: 401,
      headers: { 'www-authenticate': 'Basic realm="Access password", charset="UTF-8"' },
    });
  if (!secret && !isLocalName(host))
    return new NextResponse('Not a local address.', { status: 421 });
  // a browser says which website a change comes from; only pages of this one may make any
  const origin = request.headers.get('origin');
  if (!SAFE.has(request.method) && origin !== null) {
    const from = URL.canParse(origin) ? new URL(origin).host : null;
    if (from !== host) return new NextResponse('Not from another website.', { status: 403 });
  }
  return null;
}

export function proxy(request: NextRequest) {
  const refused = refuse(request);
  if (refused) return refused;

  const { pathname } = request.nextUrl;
  const moved = movedTo(pathname);
  if (moved) return NextResponse.redirect(new URL(moved, request.url), 307);
  const nonce = Buffer.from(crypto.randomUUID()).toString('base64');
  const csp = pathname === '/sample-report.html' ? REPORT_POLICY : policy(nonce);
  const headers = new Headers(request.headers);
  headers.set('content-security-policy', csp);
  const response = NextResponse.next({ request: { headers } });
  response.headers.set('content-security-policy', csp);
  response.headers.set('referrer-policy', 'same-origin');
  response.headers.set('x-content-type-options', 'nosniff');
  if (/^\/(evals|security)(\/|$)/.test(pathname)) response.headers.set('cache-control', 'no-store');
  return response;
}

export const config = { matcher: '/((?!_next/static|fonts/|pictures/).*)' };
