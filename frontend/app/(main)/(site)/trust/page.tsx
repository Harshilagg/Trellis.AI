import type { Metadata } from 'next';
import { Head } from '@/components/site/page';
import { doc, docLink } from '@/lib/site/docs';
import { Markdown } from '@/lib/site/markdown';

export const metadata: Metadata = { title: 'Trust' };

export default async function Trust() {
  return (
    <>
      <Head
        title="What happens to your data"
        lead="These are the rules the software follows, taken from the file that ships with the code."
      />
      <div className="in sec">
        <Markdown source={await doc('client-data-handling.md')} links={docLink} />
      </div>
    </>
  );
}
