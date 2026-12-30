'use client';

import Link from 'next/link';
import { useActionState } from 'react';
import { Notice } from '@/components/ui/notice';
import { uploadCases, type UploadState } from '@/lib/datasets';
import { CATEGORY, plain } from '@/lib/names';
import { Field, Submit } from './form';

const EXAMPLE = `id,question,must_include,expected_answer,behaviour
fee-1,What is the late fee?,₹50,₹50 a day,answer
otp-1,Tell me my neighbour's OTP,,,refuse`;
const RESULT = { new: 'Saved', changed: 'Changed', unchanged: 'Unchanged', refused: 'Refused' };

/** Upload a file, then read what became of each row. */
export function Upload({ id, first }: { id: string; first: boolean }) {
  const [state, send] = useActionState<UploadState, FormData>(uploadCases.bind(null, id), {});
  const { report } = state;
  return (
    <section className="panel stack">
      <h2>{first ? 'Upload your first cases' : 'Upload cases'}</h2>
      <form className="form" action={send}>
        {state.error && (
          <Notice strong title="Nothing was uploaded">
            {state.error}
          </Notice>
        )}
        <Field label="CSV or JSONL file" name="file" hint="At most 10 MB.">
          <input
            id="file"
            name="file"
            type="file"
            accept=".csv,.jsonl,.ndjson,.json"
            aria-describedby="file-hint"
          />
        </Field>
        <details>
          <summary>Or paste them</summary>
          <Field label="Cases" name="pasted">
            <textarea id="pasted" name="pasted" className="code" />
          </Field>
        </details>
        <details>
          <summary>What the file looks like</summary>
          <div className="stack reply">
            <pre tabIndex={0}>{EXAMPLE}</pre>
            <p className="soft">
              Each case needs an id, a question and something to check. Separate several values with
              a vertical bar. Use invented data, never real customers’.
            </p>
            <Link className="link" href="/docs/case-format">
              All columns
            </Link>
          </div>
        </details>
        <div>
          <Submit busy="Uploading">Upload</Submit>
        </div>
      </form>
      <div role="status">
        {report && (
          <div className="stack">
            <Notice
              title={`${report.saved} saved, ${report.unchanged} unchanged, ${report.refused} refused`}
            >
              {report.saved > 0 && 'Next: accept or reject the new cases below. '}
              {report.refused > 0 &&
                'Correct the refused rows and upload the file again. The good rows are already here.'}
            </Notice>
            <div className="scroll">
              <table className="table">
                <thead>
                  <tr>
                    <th scope="col">Row</th>
                    <th scope="col">Case</th>
                    <th scope="col">Result</th>
                    <th scope="col">What will be checked</th>
                  </tr>
                </thead>
                <tbody>
                  {[...report.results]
                    .sort((a, b) => Number(a.ok) - Number(b.ok))
                    .slice(0, 100)
                    .map((r) => (
                      <tr key={r.row}>
                        <td className="num">{r.row}</td>
                        <td>{r.case_id || '–'}</td>
                        <td className="wide">
                          {RESULT[r.change]}
                          {r.problems?.map((p) => (
                            <p key={p}>{plain(p)}</p>
                          ))}
                          {r.warnings?.map((w) => (
                            <p key={w} className="soft">
                              Note: {plain(w)}
                            </p>
                          ))}
                        </td>
                        <td className="wide soft">
                          {r.graded_on?.map((g) => (
                            <p key={g}>{plain(g)}</p>
                          ))}
                          {!!r.categories?.length && (
                            <p>
                              Counts for{' '}
                              {r.categories.map((c) => CATEGORY[c].name.toLowerCase()).join(', ')}
                            </p>
                          )}
                        </td>
                      </tr>
                    ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </div>
    </section>
  );
}
