import type { components } from './api/schema';
import { when } from './format';

/** One line that tells runs apart in a list. */
export const runLabel = (run: components['schemas']['Run']) =>
  [run.subjects.join(', '), run.spec.release_label, run.pack_name, when(run.created_at)]
    .filter(Boolean)
    .join(', ');
