import type { Metadata } from 'next';
import { SystemForm } from '@/components/dashboard/system-form';
import { Title } from '@/components/dashboard/title';
import { BLANK } from '@/lib/system-values';

export const metadata: Metadata = { title: 'Connect a system' };

export default function NewSystem() {
  return (
    <>
      <Title
        title="Connect a system"
        about="Give its address and key. One greeting is then sent, to check that it answers."
        back={{ href: '/evals/systems', name: 'Systems' }}
      />
      <SystemForm start={{ values: BLANK, turn: 0 }} />
    </>
  );
}
