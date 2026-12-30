import type { Metadata } from 'next';
import { RunForm } from '@/components/dashboard/run-form';
import { isReady } from '@/components/dashboard/system-card';
import { Title } from '@/components/dashboard/title';
import { api, read } from '@/lib/api/client';
import { one, type QueryProps } from '@/lib/paging';

export const metadata: Metadata = { title: 'New run' };

export default async function NewRun({ searchParams }: QueryProps) {
  const query = await searchParams;
  const client = await api();
  const [systems, models, settings, packs, catalogue, checks] = await Promise.all([
    read(client.GET('/api/v1/targets')),
    read(client.GET('/api/v1/models')),
    read(client.GET('/api/v1/settings')),
    read(client.GET('/api/v1/packs')),
    read(client.GET('/api/v1/catalogue')),
    read(client.GET('/api/v1/checks')),
  ]);
  const datasets = await Promise.all(
    packs.map(async ({ id, name, checks: chosen = [] }) => {
      const path = { pack_id: id };
      const [accepted, versions] = await Promise.all([
        read(
          client.GET('/api/v1/packs/{pack_id}/cases', {
            params: { path, query: { status: 'accepted' } },
          }),
        ),
        read(client.GET('/api/v1/packs/{pack_id}/versions', { params: { path } })),
      ]);
      return { id, name, accepted: accepted.length, versions: versions.reverse(), checks: chosen };
    }),
  );
  const ready = catalogue.filter((row) => row.cases > 0);
  const areas = [...new Set(ready.map((row) => row.subsector))].map((name) => ({
    name,
    cases: ready.filter((row) => row.subsector === name).reduce((sum, row) => sum + row.cases, 0),
  }));
  const wanted = one(query, 'dataset');
  const known = datasets.some((d) => d.id === wanted && d.accepted) ? wanted : '';
  return (
    <>
      <Title
        title="New run"
        about="Choose what to test and with which cases. You see what it takes before it starts."
        back={{ href: '/evals/runs', name: 'Runs' }}
      />
      <RunForm
        choices={{
          systems: systems.filter(isReady).map(({ id, name }) => ({ id, name })),
          models: models.models.filter((m) => m.ready),
          graders: { own: models.client_judge, sample: models.judge },
          allowed: settings.allow_outside_processing ? (settings.outside_providers ?? []) : [],
          datasets,
          checks,
          sample: { sector: ready[0]?.sector ?? '', areas },
        }}
        start={{
          compare: one(query, 'compare') === 'models',
          system: one(query, 'system'),
          dataset: wanted === 'sample' ? 'sample' : known,
        }}
      />
    </>
  );
}
