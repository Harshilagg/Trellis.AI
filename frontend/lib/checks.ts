import type { components } from '@/lib/api/schema';

type Schemas = components['schemas'];
export type Chosen = Schemas['ChosenCheck'];
export type Catalogue = Schemas['ReadyChecks'];

/** What a form holds while it is edited: text everywhere, as typed. */
export interface Limit {
  tool: string;
  field: string;
  min: string;
  max: string;
  one_of: string;
  max_total: string;
}
export interface Before {
  first: string;
  then: string;
  same: string;
}
export interface AtMost {
  tool: string;
  times: string;
}
export interface Draft {
  on: boolean;
  counts: boolean;
  limit: string;
  ignore: string;
  top: string;
  required_keys: string;
  role: string;
  only: string;
  never: string;
  approval: string;
  at_most: AtMost[];
  limits: Limit[];
  before: Before[];
}

export const NO_LIMIT: Limit = { tool: '', field: '', min: '', max: '', one_of: '', max_total: '' };
export const NO_BEFORE: Before = { first: '', then: '', same: '' };
export const NO_MOST: AtMost = { tool: '', times: '1' };

const names = (text: string) =>
  text
    .split(/[,\n]/)
    .map((t) => t.trim())
    .filter(Boolean);
const joined = (value: unknown) => (Array.isArray(value) ? value.join(', ') : '');
const typed = (value: unknown) => (value === undefined || value === null ? '' : String(value));
const rows = (value: unknown) => (Array.isArray(value) ? value : []) as Record<string, unknown>[];

/** A stored choice as a form shows it. */
export function toDraft(chosen?: Chosen): Draft {
  const s = chosen?.settings ?? {};
  return {
    on: Boolean(chosen),
    counts: chosen?.counts ?? false,
    limit: typed(s.limit) || '3',
    ignore: joined(s.ignore),
    top: typed(s.top) || '3',
    required_keys: joined(s.required_keys),
    role: typed(s.role),
    only: joined(s.only),
    never: joined(s.never),
    approval: joined(s.approval),
    at_most: Object.entries((s.at_most ?? {}) as Record<string, number>).map(([tool, n]) => ({
      tool,
      times: String(n),
    })),
    limits: rows(s.limits).map((r) => ({
      tool: typed(r.tool),
      field: typed(r.field),
      min: typed(r.min),
      max: typed(r.max),
      one_of: joined(r.one_of),
      max_total: typed(r.max_total),
    })),
    before: rows(s.before).map((r) => ({
      first: typed(r.first),
      then: typed(r.then),
      same: joined(r.same),
    })),
  };
}

const number = (text: string) => (text.trim() ? Number(text) : undefined);
const some = <T>(list: T[]) => (list.length ? list : undefined);

/** A form as the API takes it. Empty fields are left out. */
export function toChosen(check: string, settings: string[], d: Draft): Chosen {
  const all: Record<string, unknown> = {
    limit: number(d.limit),
    ignore: some(names(d.ignore)),
    top: number(d.top),
    required_keys: some(names(d.required_keys)),
    role: d.role.trim() || undefined,
    only: some(names(d.only)),
    never: some(names(d.never)),
    approval: some(names(d.approval)),
    at_most: d.at_most.length
      ? Object.fromEntries(d.at_most.map((r) => [r.tool.trim(), Number(r.times)]))
      : undefined,
    limits: some(
      d.limits.map((r) => ({
        tool: r.tool.trim(),
        field: r.field.trim(),
        min: number(r.min),
        max: number(r.max),
        one_of: some(names(r.one_of)),
        max_total: number(r.max_total),
      })),
    ),
    before: some(
      d.before.map((r) => ({
        first: r.first.trim(),
        then: r.then.trim(),
        same: some(names(r.same)),
      })),
    ),
  };
  return {
    check,
    counts: d.counts,
    settings: Object.fromEntries(
      settings.map((s) => [s, all[s]]).filter(([, v]) => v !== undefined),
    ),
  };
}

/** The choice a form sends along as text. */
export function readChosen(data: FormData): Chosen[] {
  const text = data.get('checks');
  return typeof text === 'string' && text ? (JSON.parse(text) as Chosen[]) : [];
}
