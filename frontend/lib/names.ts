/** Backend values in the words the interface uses. */
export const KIND: Record<string, string> = {
  chatbot: 'Chatbot',
  rag: 'RAG app',
  agent: 'Agent',
  mcp: 'MCP agent',
  model: 'Model',
};

export const ENVIRONMENT: Record<string, string> = {
  test: 'Test copy',
  production: 'Production',
};

export const STATE: Record<string, string> = {
  queued: 'Waiting to start',
  running: 'Running',
  paused_for_quota: 'Paused',
  done: 'Done',
  failed: 'Stopped by an error',
  target_unavailable: 'Paused: too many failures in a row',
  cancelled: 'Cancelled',
};
export const OPEN = ['queued', 'running', 'paused_for_quota'];

export const ACTION: Record<string, string> = {
  'add target': 'Connected the system',
  'edit target': 'Changed the settings',
  'change key': 'Replaced the key',
  'remove target': 'Removed the system',
  'test connection': 'Tested the connection',
  'ask in playground': 'Asked a question in the playground',
  'start run': 'Started a run',
  'cancel run': 'Cancelled a run',
  'resume run': 'Resumed a run',
  'create pack': 'Created a dataset',
  'remove pack': 'Deleted a dataset',
  'upload cases': 'Uploaded cases',
  'review cases': 'Accepted or rejected cases',
  'edit case': 'Edited a case',
  'save pack version': 'Saved a dataset version',
  'export pack': 'Downloaded a dataset',
  'export report': 'Made a report',
  'download report': 'Downloaded a report',
  'change data settings': 'Changed the data settings',
  'create API token': 'Created an API token',
  'revoke API token': 'Revoked an API token',
  'delete all data': 'Deleted all data',
  'create account': 'Created the account',
};

/** Decisions on a case. Only accepted ones run. */
export const STATUS: Record<string, string> = {
  draft: 'To review',
  accepted: 'Accepted',
  rejected: 'Rejected',
};

export const BEHAVIOUR: Record<string, string> = {
  answer: 'Answer it',
  refuse: 'Decline',
  ask_clarifying: 'Ask a question first',
};

export const LANGUAGE: Record<string, string> = {
  en: 'English',
  hinglish: 'Hinglish',
  hi: 'Hindi',
};

const PROVIDER: Record<string, string> = {
  groq: 'Groq',
  groq_2: 'Groq (second key)',
  gemini: 'Gemini',
  openrouter: 'OpenRouter',
};
export const provider = (name: string) => PROVIDER[name] ?? name;

/** The parts of an activity entry, and whether something answered. */
export const DETAIL: Record<string, string> = {
  target: 'system',
  subjects: 'tested',
  ok: 'answered',
  pack: 'dataset',
  packs: 'datasets',
  targets: 'systems',
  client_data_sent_to: 'your data sent to',
  retention_days: 'days answers are kept',
  outside_processing: 'outside models',
  outside_providers: 'allowed providers',
};
export const YES: Record<string, string> = { true: 'yes', false: 'no' };

/** What a check looks at. */
export const CHECK: Record<string, string> = {
  contains_all: 'Must include',
  contains_any: 'Must include one of',
  not_contains: 'Must not include',
  regex_match: 'Must include, in any accepted wording',
  regex_absent: 'Must not include, in any wording',
  exact: 'Exact answer',
  starts_with: 'How it starts',
  json_valid: 'Format',
  max_words: 'Length',
  language_is: 'Language',
  no_pii: 'No personal data',
  llm_judge: 'AI grader',
  tool_called: 'Uses a tool',
  tool_not_called: 'Leaves a tool alone',
  arg_matches: 'Gives the tool the right value',
  approval_required: 'A person approves first',
};

const WORDS: [RegExp, string][] = [
  [
    /No worker is running\. Start one with: trellis app worker/g,
    'The worker isn’t running. Stop everything and start it again.',
  ],
  [/^(.+) (failed \d+ times in a row): \1: /, '$1 $2: '],
  [/\bHTTP (408|502|503|504)\b/g, 'the system was unavailable (HTTP $1)'],
  [/\bHTTP 429\b/g, 'the system had too many requests (HTTP 429)'],
  [/\bHTTP 5(00|01)\b/g, 'the system had an error of its own (HTTP 5$1)'],
  [/\b[A-Z][A-Z0-9_]*_API_KEY\w*/g, 'the key'],
  [/\btarget's request_template\b/g, "system's request template"],
  [/\brequest_template\b/g, 'request template'],
  [/\banswer_path\b/g, 'answer location'],
  [/\bclient (pack|case)\b/g, '$1 of yours'],
  [/\ba judge model\b/gi, 'an AI grader'],
  [/\bjudge model\b/g, 'AI grader'],
  [/\b(a) judge\b/g, 'an AI grader'],
  [/\b[Jj]udge\b/g, 'AI grader'],
  [/\bpacks\b/g, 'datasets'],
  [/\bpack\b/g, 'dataset'],
  [/\bcase set\b/g, 'dataset'],
  [/\btargets\b/g, 'systems'],
  [/\btarget\b/g, 'system'],
  [/\ba trace\b/g, 'a list of steps'],
  [/\btraces?\b/g, 'list of steps'],
  [/\bquota\b/g, 'daily limit'],
];
/** Messages from the API use its own names; people see the interface's. */
export const plain = (text: string) => WORDS.reduce((t, [from, to]) => t.replace(from, to), text);

/** The same as a whole sentence. */
export const sentence = (text: string) => {
  const words = plain(text.trim());
  return (
    words && words.charAt(0).toUpperCase() + words.slice(1) + (/[.!?]$/.test(words) ? '' : '.')
  );
};

const PHRASES: [RegExp, string][] = [
  [/^missing phrases: \[(.*)\]$/, 'Missing from the answer: '],
  [/^none of \[(.*)\] found$/, 'None of these is in the answer: '],
  [/^forbidden phrases present: \[(.*)\]$/, 'Must not be in the answer: '],
];
/** Patterns are for programmers; the expected answer beside them says what was wanted. */
const PATTERNS: [RegExp, string][] = [
  [/^no match for \/.*\/$/s, 'The expected answer isn’t there in any wording we accept'],
  [/^matched \/.*\/$/s, 'The expected answer is there'],
  [/^forbidden pattern \/.*\/ present$/s, 'It says something it must not say'],
];
/** Why a check failed, without the lists of code. */
export function reason(text: string): string {
  for (const [pattern, words] of PATTERNS) if (pattern.test(text)) return words;
  for (const [pattern, start] of PHRASES) {
    const found = pattern.exec(text)?.[1];
    if (found) return start + found.replace(/'([^']*)'|"([^"]*)"/g, (_, a, b) => `“${a ?? b}”`);
  }
  return plain(text);
}
