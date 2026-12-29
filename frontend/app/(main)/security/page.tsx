import type { Metadata } from 'next';
import { Title } from '@/components/dashboard/title';
import { ComingSoon } from '@/components/ui/tag';

export const metadata: Metadata = { title: 'Security (coming soon)' };

export default function Security() {
  return (
    <>
      <Title title="Security" />
      <div className="panel stack">
        <div>
          <ComingSoon />
        </div>
        <p>
          Security will run attack tests against the systems you connected: attempts to make them
          leak data, misuse their tools or ignore their rules. It will run only with the owner’s
          written permission and with harmless payloads, and show each step of an attack that
          worked.
        </p>
        <p className="soft">There is nothing to set up yet, and nothing has been tested.</p>
      </div>
    </>
  );
}
