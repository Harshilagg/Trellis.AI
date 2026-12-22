import type { Metadata, Viewport } from 'next';
import {
  Anek_Bangla,
  Anek_Devanagari,
  Anek_Kannada,
  Anek_Malayalam,
  Anek_Tamil,
  Anek_Telugu,
  Instrument_Sans,
} from 'next/font/google';
import { SITE } from '@/lib/site-config';
import '@/styles/marketing.css';

const instrument = Instrument_Sans({
  subsets: ['latin'],
  variable: '--font-instrument',
  display: 'swap',
});
/* Indic faces only appear in the language card, so they load on demand rather than preload. */
/* Indic faces only appear in the language card, so they load on demand instead of preloading. */
const deva = Anek_Devanagari({
  weight: '500',
  display: 'swap',
  preload: false,
  variable: '--font-deva',
});
const tamil = Anek_Tamil({
  weight: '500',
  display: 'swap',
  preload: false,
  variable: '--font-tamil',
});
const bangla = Anek_Bangla({
  weight: '500',
  display: 'swap',
  preload: false,
  variable: '--font-bangla',
});
const telugu = Anek_Telugu({
  weight: '500',
  display: 'swap',
  preload: false,
  variable: '--font-telugu',
});
const kannada = Anek_Kannada({
  weight: '500',
  display: 'swap',
  preload: false,
  variable: '--font-kannada',
});
const malayalam = Anek_Malayalam({
  weight: '500',
  display: 'swap',
  preload: false,
  variable: '--font-malayalam',
});

export const metadata: Metadata = {
  title: `${SITE.name}. Know how your AI performs.`,
  description: SITE.description,
};
export const viewport: Viewport = { width: 'device-width', initialScale: 1, colorScheme: 'light' };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  const fonts = [instrument, deva, tamil, bangla, telugu, kannada, malayalam]
    .map((f) => f.variable)
    .join(' ');
  return (
    <html lang="en" className={fonts}>
      <body>{children}</body>
    </html>
  );
}
