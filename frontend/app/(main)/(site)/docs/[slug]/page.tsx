import type { Metadata } from 'next';
import { notFound } from 'next/navigation';
import { DOCS, doc, docLink } from '@/lib/site/docs';
import { Markdown } from '@/lib/site/markdown';

type Props = { params: Promise<{ slug: string }> };
const find = async ({ params }: Props) => {
  const { slug } = await params;
  return DOCS.find((d) => d.slug === slug);
};

export async function generateMetadata(props: Props): Promise<Metadata> {
  return { title: (await find(props))?.title };
}

export default async function DocPage(props: Props) {
  const page = await find(props);
  if (!page) notFound();
  return (
    <>
      <h1>{page.title}</h1>
      <Markdown source={await doc(page.file)} links={docLink} />
    </>
  );
}
