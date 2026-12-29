import type { Metadata, Viewport } from 'next';
import { headers } from 'next/headers';
import '@/styles/fonts.css';
import '@/styles/tokens.css';
import '@/styles/ui.css';
import '@/styles/site.css';
import '@/styles/topbar.css';
import '@/styles/dashboard.css';

export const metadata: Metadata = {
  title: { default: 'AI evaluation', template: '%s · AI evaluation' },
  description:
    'Connect a chatbot, RAG app or agent. It is asked your questions, every answer is checked, and you see which ones failed and why.',
};
export const viewport: Viewport = { width: 'device-width', initialScale: 1, colorScheme: 'dark' };

export default async function RootLayout({ children }: { children: React.ReactNode }) {
  await headers(); // every page is made for its request, so its scripts carry that request's code
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
