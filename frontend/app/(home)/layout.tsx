import type { Metadata, Viewport } from 'next';
import { headers } from 'next/headers';
import '@/styles/fonts.css';
import '@/styles/fonts-indian.css';
import '@/styles/home.css';
import '@/styles/topbar.css';

export const metadata: Metadata = {
  title: 'AI evaluation: we test your AI for accuracy, safety and more',
  description:
    'We test your AI for accuracy, safety and more, in any domain, on your own data or on industry data. You see every answer that failed, and why.',
};
export const viewport: Viewport = { width: 'device-width', initialScale: 1, colorScheme: 'dark' };

/** The home page has a document of its own, so its styles and the other pages' never mix. */
export default async function HomeLayout({ children }: { children: React.ReactNode }) {
  await headers(); // see (main)/layout.tsx
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
