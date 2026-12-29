import type { Metadata } from 'next';
import { PartnerForm } from '@/components/site/partner-form';

export const metadata: Metadata = { title: 'Build it with us' };

const STEPS = [
  ['We talk for 30 minutes', 'About your system and what worries you.'],
  ['You connect a test version', 'Never your live system to begin with.'],
  ['You get a report', 'And tell us honestly whether it helped.'],
] as const;

export default function GetStarted() {
  return (
    <div className="in partner">
      <div>
        <h1>Build it with us.</h1>
        <p className="lead">
          We’re choosing 5 to 10 teams. You get your AI tested. We learn what you need the product
          to do.
        </p>
        <ol>
          {STEPS.map(([name, text]) => (
            <li key={name}>
              <b>{name}</b>
              <span>{text}</span>
            </li>
          ))}
        </ol>
      </div>
      <PartnerForm />
    </div>
  );
}
