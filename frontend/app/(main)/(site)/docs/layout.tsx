import { DocsNav } from '@/components/site/docs-nav';
import { DOCS } from '@/lib/site/docs';

export default function DocsLayout({ children }: { children: React.ReactNode }) {
  return (
    <div className="docs in">
      <DocsNav pages={DOCS.map(({ slug, title }) => ({ slug, title }))} />
      <article>{children}</article>
    </div>
  );
}
