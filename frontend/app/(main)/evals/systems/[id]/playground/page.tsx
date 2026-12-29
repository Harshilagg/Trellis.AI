import type { Metadata } from 'next';
import { AskSystem } from '@/components/dashboard/ask-system';
import { system, type SystemProps } from '@/lib/system';

export const metadata: Metadata = { title: 'Playground' };

export default async function PlaygroundPage({ params }: SystemProps) {
  return <AskSystem target={await system((await params).id)} />;
}
