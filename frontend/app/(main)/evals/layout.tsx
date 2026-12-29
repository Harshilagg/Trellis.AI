import type { Metadata } from 'next';
import { notFound } from 'next/navigation';
import { Links } from '@/components/dashboard/links';
import { Shell } from '@/components/dashboard/shell';
import { api, read } from '@/lib/api/client';

export const metadata: Metadata = { title: { default: 'Evals', template: '%s · Evals' } };

const MENU = [
  { href: '/evals', name: 'Home' },
  { href: '/evals/systems', name: 'Systems' },
  { href: '/evals/datasets', name: 'Datasets' },
  {
    name: 'Evaluation',
    items: [
      { href: '/evals/runs', name: 'Runs' },
      { href: '/evals/review', name: 'Review' },
      { href: '/evals/compare', name: 'Compare' },
    ],
  },
  { href: '/evals/playground', name: 'Playground' },
  { href: '/evals/models', name: 'Models' },
  { href: '/evals/reports', name: 'Reports' },
  { href: '/evals/settings', name: 'Settings' },
];

export default async function EvalsLayout({ children }: { children: React.ReactNode }) {
  const who = await read((await api()).GET('/api/v1/me'));
  if (!who.products.evals) notFound();
  return (
    <Shell home="/evals" name={who.workspace} menu={<Links items={MENU} root="/evals" />}>
      {children}
    </Shell>
  );
}
