/** Runs once when the server starts, also when Next.js is started without `trellis app start`. */
export async function register() {
  if (process.env.NEXT_RUNTIME !== 'nodejs') return;
  if (process.env.NEXT_PHASE === 'phase-production-build') return;
  const { checkAddress } = await import('./lib/start-check');
  checkAddress();
}
