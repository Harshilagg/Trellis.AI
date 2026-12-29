import type { Metadata } from 'next';
import Link from 'next/link';
import { Head, Section } from '@/components/site/page';
import { ComingSoon } from '@/components/ui/tag';

export const metadata: Metadata = { title: 'Security (coming soon)' };

export default function Security() {
  return (
    <>
      <Head
        tag={<ComingSoon />}
        title="Attack tests for AI systems"
        lead="Security will try to make your system leak data, misuse its tools or ignore its rules, and show each step of an attack that worked. It will run only against systems whose owner has given written permission, with harmless payloads."
      />
      <Section
        title="Not available yet"
        sub="There is nothing to try today and no date to promise. Systems you connect for Evals will work in Security without connecting them again, and a finding will be able to become a test case for your next release."
      >
        <Link className="btn quiet" href="/products/evals">
          See what works today
        </Link>
      </Section>
    </>
  );
}
