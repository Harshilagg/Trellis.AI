import Link from 'next/link';
import { Notice } from '@/components/ui/notice';
import { Tag } from '@/components/ui/tag';
import type { components } from '@/lib/api/schema';
import { plural, when } from '@/lib/format';
import { plain, sentence, STATE } from '@/lib/names';

type RunView = components['schemas']['RunView'];
const ICON = {
  queued: 'clock',
  running: 'clock',
  paused_for_quota: 'pause',
  done: 'yes',
  failed: 'no',
  target_unavailable: 'pause',
  cancelled: 'dash',
} as const;

export function RunState({ state }: { state: RunView['progress']['state'] }) {
  return <Tag icon={ICON[state]}>{STATE[state] ?? state}</Tag>;
}

/** What a run is doing, and what to do about it. Nothing for a run that is simply done. */
export function RunNotice({ view, href }: { view: RunView; href: string }) {
  const { state, done, total, not_answered, resume_at, message, next_step } = view.progress;
  if (state === 'cancelled') return null;
  if (state === 'done' && !not_answered) return null;
  const name = `${view.run.subjects.join(', ')}, ${view.run.pack_name}`;
  const stopped = state === 'failed' || state === 'target_unavailable';
  const title =
    state === 'done'
      ? `${plural(not_answered, 'case')} not answered: ${name}`
      : `${STATE[state]}: ${name}`;
  const text =
    state === 'done'
      ? 'The system was unavailable for them, so they are not in the score. You can ask them again.'
      : [
          `${done} of ${plural(total, 'answer')} done.`,
          resume_at && `It goes on by itself on ${when(resume_at)}.`,
          stopped && message && sentence(message),
          !resume_at && plain(next_step),
        ]
          .filter(Boolean)
          .join(' ');
  return (
    <Notice
      strong={stopped}
      title={title}
      action={
        <Link className={stopped ? 'btn' : 'link'} href={href}>
          Open the run
        </Link>
      }
    >
      {text}
    </Notice>
  );
}
