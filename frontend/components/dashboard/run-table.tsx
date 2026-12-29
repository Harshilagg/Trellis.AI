import Link from 'next/link';
import type { components } from '@/lib/api/schema';
import { when } from '@/lib/format';
import { RunState } from './run-state';

type RunView = components['schemas']['RunView'];

export function RunTable({ runs }: { runs: RunView[] }) {
  return (
    <div className="scroll">
      <table className="table">
        <thead>
          <tr>
            <th scope="col">Tested</th>
            <th scope="col">Dataset</th>
            <th scope="col">Started</th>
            <th scope="col">Answers</th>
            <th scope="col">State</th>
          </tr>
        </thead>
        <tbody>
          {runs.map(({ run, progress }) => (
            <tr key={run.id}>
              <td>
                <Link className="link" href={`/evals/runs/${run.id}`}>
                  {run.subjects.join(', ')}
                  {run.spec.release_label && `, ${run.spec.release_label}`}
                </Link>
              </td>
              <td>
                {run.pack_name} ({run.cases})
              </td>
              <td className="num">{when(run.created_at)}</td>
              <td className="num">
                {progress.done} of {progress.total}
              </td>
              <td>
                <RunState state={progress.state} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
