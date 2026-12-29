import Link from 'next/link';
import { Notice } from '@/components/ui/notice';
import type { components } from '@/lib/api/schema';
import { plural, when } from '@/lib/format';
import { OPEN, sentence } from '@/lib/names';
import { cancelRun, resumeRun } from '@/lib/runs';
import { ActionForm, Submit } from './form';
import { RunState } from './run-state';

/** Where a run is, why, and what to do about it. */
export function RunProgress({
  view,
  working,
}: {
  view: components['schemas']['RunView'];
  working: boolean;
}) {
  const { run, progress: p } = view;
  const open = OPEN.includes(p.state);
  const missing = p.state === 'done' && p.errors + p.not_answered > 0;
  const stopped = !open && p.state !== 'done';
  if (p.state === 'done' && !missing) return null;
  return (
    <section className="panel stack">
      <div className="row between">
        <div>
          <RunState state={p.state} />
          {open && (
            <>
              <progress value={p.done} max={p.total} aria-label="Answers done" />
              <p>
                {p.done} of {plural(p.total, 'answer')} done
              </p>
            </>
          )}
          {!open && (
            <p>
              {missing
                ? `${plural(p.errors + p.not_answered, 'case')} without a usable answer.`
                : `${p.done} of ${plural(p.total, 'answer')} done.`}
            </p>
          )}
          {p.message && <p className="soft">{sentence(p.message)}</p>}
          {p.resume_at && <p className="soft">It goes on by itself on {when(p.resume_at)}.</p>}
          {p.estimated_finish && (
            <p className="soft">It should finish on {when(p.estimated_finish)}.</p>
          )}
          {!p.resume_at && !(open && !working) && <p className="soft">{sentence(p.next_step)}</p>}
        </div>
      </div>
      {open && !working && (
        <Notice strong title="Nothing is working on this run">
          The worker isn’t running. Stop everything and start it again with{' '}
          <code>uv run trellis app start</code>.
        </Notice>
      )}
      <div className="row">
        {(stopped || missing || p.state === 'paused_for_quota') && (
          <ActionForm action={resumeRun.bind(null, run.id)}>
            <Submit busy="Starting">
              {missing ? 'Ask the missing cases again' : 'Resume now'}
            </Submit>
          </ActionForm>
        )}
        {p.state === 'target_unavailable' && run.spec.target_id && (
          <Link className="btn quiet" href={`/evals/systems/${run.spec.target_id}`}>
            Test the connection
          </Link>
        )}
        {open && (
          <ActionForm action={cancelRun.bind(null, run.id)}>
            <Submit quiet busy="Cancelling">
              Cancel the run
            </Submit>
          </ActionForm>
        )}
      </div>
    </section>
  );
}
