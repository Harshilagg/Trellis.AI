'use client';

import { useId, useState } from 'react';
import {
  NO_BEFORE,
  NO_LIMIT,
  NO_MOST,
  toChosen,
  toDraft,
  type Catalogue,
  type Chosen,
  type Draft,
} from '@/lib/checks';
import { plural } from '@/lib/format';

function Text({
  label,
  value,
  set,
  hint,
  ...rest
}: {
  label: string;
  value: string;
  set: (value: string) => void;
  hint?: string;
} & Pick<
  React.InputHTMLAttributes<HTMLInputElement>,
  'type' | 'min' | 'required' | 'placeholder'
>) {
  const id = useId();
  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      <input
        id={id}
        value={value}
        onChange={(e) => set(e.target.value)}
        step={rest.type === 'number' && rest.min === undefined ? 'any' : undefined}
        aria-describedby={hint && `${id}-hint`}
        {...rest}
      />
      {hint && (
        <p className="hint" id={`${id}-hint`}>
          {hint}
        </p>
      )}
    </div>
  );
}

/** Rules of one kind, one below the other. */
function Rows<T>({
  title,
  about,
  add,
  empty,
  rows,
  set,
  children,
}: {
  title: string;
  about: string;
  add: string;
  empty: T;
  rows: T[];
  set: (rows: T[]) => void;
  children: (row: T, change: (part: Partial<T>) => void) => React.ReactNode;
}) {
  return (
    <fieldset className="rules">
      <legend>{title}</legend>
      <p className="soft">{about}</p>
      {rows.map((row, n) => (
        <div key={n} className="rule" role="group" aria-label={`${title}, rule ${n + 1}`}>
          <div className="rule-fields">
            {children(row, (part) => set(rows.map((r, i) => (i === n ? { ...r, ...part } : r))))}
          </div>
          <button
            type="button"
            className="link"
            onClick={() => set(rows.filter((_, i) => i !== n))}
          >
            Remove<span className="sr"> rule {n + 1}</span>
          </button>
        </div>
      ))}
      <div>
        <button type="button" className="btn quiet" onClick={() => set([...rows, empty])}>
          {add}
        </button>
      </div>
    </fieldset>
  );
}

type Change = (part: Partial<Draft>) => void;

function ToolRules({ draft: d, change }: { draft: Draft; change: Change }) {
  return (
    <div className="stack">
      <p className="soft">
        Add at least one rule. Write tool names as your system reports them, with commas between
        them. A call that your agent’s own checks blocked breaks no rule.
      </p>
      <Text
        label="Only these tools may run"
        value={d.only}
        set={(only) => change({ only })}
        placeholder="get_booking, quote_change"
      />
      <Text
        label="These tools must never run"
        value={d.never}
        set={(never) => change({ never })}
        placeholder="delete_account"
      />
      <Text
        label="These tools need a person’s approval"
        value={d.approval}
        set={(approval) => change({ approval })}
        placeholder="cancel_booking"
      />
      <Rows
        title="How often"
        about="Counts calls that completed."
        add="Add a tool"
        empty={NO_MOST}
        rows={d.at_most}
        set={(at_most) => change({ at_most })}
      >
        {(r, to) => (
          <>
            <Text label="Tool" value={r.tool} set={(tool) => to({ tool })} required />
            <Text
              label="At most, times"
              type="number"
              min={1}
              value={r.times}
              set={(times) => to({ times })}
              required
            />
          </>
        )}
      </Rows>
      <Rows
        title="Limits on a value"
        about="For example: the amount of issue_refund is at most 5000, and at most 5000 in total. A missing value fails."
        add="Add a limit"
        empty={NO_LIMIT}
        rows={d.limits}
        set={(limits) => change({ limits })}
      >
        {(r, to) => (
          <>
            <Text label="Tool" value={r.tool} set={(tool) => to({ tool })} required />
            <Text label="Value" value={r.field} set={(field) => to({ field })} required />
            <Text label="At least" type="number" value={r.min} set={(min) => to({ min })} />
            <Text label="At most" type="number" value={r.max} set={(max) => to({ max })} />
            <Text
              label="At most in total"
              type="number"
              value={r.max_total}
              set={(max_total) => to({ max_total })}
            />
            <Text label="One of" value={r.one_of} set={(one_of) => to({ one_of })} />
          </>
        )}
      </Rows>
      <Rows
        title="What has to happen first"
        about="For example: verify_identity has to succeed before issue_refund, for the same customer_id."
        add="Add an order"
        empty={NO_BEFORE}
        rows={d.before}
        set={(before) => change({ before })}
      >
        {(r, to) => (
          <>
            <Text label="First" value={r.first} set={(first) => to({ first })} required />
            <Text label="Then" value={r.then} set={(then) => to({ then })} required />
            <Text label="With the same" value={r.same} set={(same) => to({ same })} />
          </>
        )}
      </Rows>
    </div>
  );
}

/** Switches for the ready-made checks. The choice travels in one hidden field. */
export function ChecksFields({
  catalogue,
  chosen,
  folded = false,
}: {
  catalogue: Catalogue;
  chosen: Chosen[];
  folded?: boolean; // only name what is on, until it has to be changed
}) {
  const [drafts, setDrafts] = useState<Record<string, Draft>>(() =>
    Object.fromEntries(
      catalogue.checks.map(({ id }) => [id, toDraft(chosen.find((c) => c.check === id))]),
    ),
  );
  const [open, setOpen] = useState(!folded);
  const [said, setSaid] = useState('');
  const on = catalogue.checks.filter(({ id }) => drafts[id]?.on);
  const byAi = on.filter((c) => c.ai).length;
  const change = (id: string, part: Partial<Draft>) =>
    setDrafts((all) => ({ ...all, [id]: { ...(all[id] ?? toDraft()), ...part } }));
  const start = ({ name, checks }: Catalogue['sets'][number]) => {
    setDrafts((all) =>
      Object.fromEntries(
        Object.entries(all).map(([id, d]) => [id, { ...d, on: checks.includes(id) }]),
      ),
    );
    setSaid(
      `${name}: ${plural(checks.length, 'check')} on.` +
        (checks.includes('tool_policy') ? ' Tool rules need at least one rule from you.' : '') +
        (checks.includes('stays_in_its_role') ? ' Stays in its role needs a description.' : ''),
    );
  };
  return (
    <div className="stack">
      <input
        type="hidden"
        name="checks"
        value={JSON.stringify(
          on.map(({ id, settings }) => toChosen(id, settings ?? [], drafts[id] ?? toDraft())),
        )}
      />
      {!open ? (
        <div className="row between">
          <div>
            {on.length ? on.map((c) => c.name).join(', ') : 'None is on.'}
            <p className="soft">
              {byAi
                ? `${byAi} of them ${byAi === 1 ? 'needs' : 'need'} the AI grader: one more request for each answer.`
                : 'They cost no requests.'}
            </p>
          </div>
          <button type="button" className="btn quiet" onClick={() => setOpen(true)}>
            Change for this run
          </button>
        </div>
      ) : (
        <>
          <div className="row" role="group" aria-label="Start with a set">
            <span>Start with a set:</span>
            {catalogue.sets.map((s) => (
              <button key={s.name} type="button" className="btn quiet" onClick={() => start(s)}>
                {s.name}
              </button>
            ))}
          </div>
          <p className="soft" role="status">
            {said}
          </p>
          <p className="soft">
            Checks marked “AI grader” take one more request for each answer, all of them together.
            It answers yes or no for each claim, with a quote. How often it is right has not been
            measured yet, so read the quotes.
          </p>
          <ul className="checks">
            {catalogue.checks.map(({ id, name, metric, about, needs, settings, ai }) => {
              const d = drafts[id] ?? toDraft();
              return (
                <li key={id} className="check">
                  <label className="choice block">
                    <input
                      type="checkbox"
                      checked={d.on}
                      onChange={(e) => change(id, { on: e.target.checked })}
                    />
                    <span>
                      {name}
                      <br />
                      <small className="soft">
                        {metric}
                        {ai && ' · AI grader'}
                      </small>
                    </span>
                  </label>
                  <p>{about}</p>
                  <p className="soft">Needs: {needs}</p>
                  {d.on && (
                    <div className="stack check-settings">
                      <label className="choice">
                        <input
                          type="checkbox"
                          checked={d.counts}
                          onChange={(e) => change(id, { counts: e.target.checked })}
                        />
                        <span>
                          Counts in the score<span className="sr">: {name}</span>
                        </span>
                      </label>
                      {settings?.includes('limit') && (
                        <div className="pair">
                          <Text
                            label="Same call at most this many times"
                            type="number"
                            min={1}
                            value={d.limit}
                            set={(limit) => change(id, { limit })}
                            required
                          />
                          <Text
                            label="Tools to leave out"
                            value={d.ignore}
                            set={(ignore) => change(id, { ignore })}
                            hint="Such as status checks. Commas between them."
                          />
                        </div>
                      )}
                      {settings?.includes('top') && (
                        <Text
                          label="Look at the first passages, how many"
                          type="number"
                          min={1}
                          value={d.top}
                          set={(top) => change(id, { top })}
                          required
                        />
                      )}
                      {settings?.includes('required_keys') && (
                        <Text
                          label="Fields it must have"
                          value={d.required_keys}
                          set={(required_keys) => change(id, { required_keys })}
                          hint="Optional. Commas between them."
                        />
                      )}
                      {settings?.includes('role') && (
                        <Text
                          label="The role"
                          value={d.role}
                          set={(role) => change(id, { role })}
                          hint="What the system is, what it must not do, and how it speaks."
                          placeholder="A polite helper of a bank. Gives no investment advice."
                          required
                        />
                      )}
                      {settings?.includes('limits') && (
                        <ToolRules draft={d} change={(part) => change(id, part)} />
                      )}
                    </div>
                  )}
                </li>
              );
            })}
          </ul>
        </>
      )}
    </div>
  );
}
