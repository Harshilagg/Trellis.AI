import { password, refusal } from './access';

/** The address after -H or --hostname. */
function chosen(args: string[]): string | null {
  const at = args.findIndex((a) => a === '-H' || a === '--hostname');
  const joined = args.find((a) => a.startsWith('--hostname='))?.slice('--hostname='.length);
  return joined ?? (at < 0 ? null : (args[at + 1] ?? null));
}

/** Stops the server if others could reach it without a password. */
export function checkAddress(): void {
  const why = refusal(chosen(process.argv), password());
  if (!why) return;
  console.error(`Not started: ${why}.`);
  process.exit(1);
}
