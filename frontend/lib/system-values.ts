import type { Schemas } from '@/lib/api/client';
import type { Values } from '@/lib/systems';

/** A new system, with settings that suit most. */
export const BLANK: Values = {
  name: '',
  kind: 'chatbot',
  environment: 'test',
  format: 'openai',
  url: '',
  model: '',
  method: 'POST',
  template: '{"question": "{question}"}',
  answer: '',
  trace: '',
  header: 'Authorization',
  prefix: 'Bearer ',
  wait: '60',
  reset_address: '',
  reset_method: 'POST',
  cap: '500',
  system_prompt: '',
  context: '',
  steps: 'on',
};

/** A saved system as the form's texts. */
export function valuesOf(t: Schemas['Target']): Values {
  return {
    name: t.name,
    kind: t.kind ?? 'chatbot',
    environment: t.environment ?? 'test',
    format: t.request_format ?? 'openai',
    url: t.url,
    model: t.model ?? '',
    method: t.method ?? 'POST',
    template: t.request_template
      ? JSON.stringify(t.request_template, null, 2)
      : (BLANK.template ?? ''),
    answer: t.answer_path ?? '',
    trace: t.trace_path ?? '',
    header: t.auth_header ?? '',
    prefix: t.auth_prefix ?? '',
    reset_address: t.reset_url ?? '',
    reset_method: t.reset_method ?? 'POST',
    wait: String(t.timeout_s ?? 60),
    cap: String(t.daily_request_cap ?? 500),
    system_prompt: t.system_prompt ?? '',
    context: t.context ?? '',
    steps: t.store_traces === false ? 'off' : 'on',
  };
}
