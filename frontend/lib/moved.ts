/** Where a page of the old /app address is now. Old bookmarks go on working. */
export function movedTo(pathname: string): string | null {
  const [, first, ...rest] = pathname.replace(/\/+$/, '').split('/');
  if (first !== 'app') return null;
  const [part, id, tab] = rest;
  if (part === 'security') return '/security';
  if (part === 'setup') return '/evals/setup';
  if (part !== 'systems') return '/evals';
  if (tab === 'security') return '/security';
  if (tab === 'cases') return `/evals/datasets?system=${id}`;
  return `/evals/${rest.join('/')}`;
}
