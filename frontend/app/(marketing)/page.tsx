import { Symbols } from '@/components/marketing/Symbols';
import { Nav } from '@/components/marketing/Nav';
import { Hero } from '@/components/marketing/Hero';

export default function MarketingPage() {
  return (
    <>
      <Symbols />
      <Nav />
      <main id="top">
        <Hero />
        <div style={{ height: 'clamp(40px,6vw,90px)' }}></div>
      </main>
    </>
  );
}
