import { Failures } from '@/components/marketing/Failures';
import { Footer } from '@/components/marketing/Footer';
import { Frame } from '@/components/marketing/Frame';
import { Hero } from '@/components/marketing/Hero';
import { Nav } from '@/components/marketing/Nav';
import { Planner } from '@/components/marketing/Planner';
import { ProductCards } from '@/components/marketing/ProductCards';
import { Products } from '@/components/marketing/Products';
import { Questions } from '@/components/marketing/Questions';
import { Statement } from '@/components/marketing/Statement';
import { Steps } from '@/components/marketing/Steps';
import { Symbols } from '@/components/marketing/Symbols';

export default function MarketingPage() {
  return (
    <>
      <Symbols />
      <Frame />
      <Nav />
      <main id="top">
        <Hero />
        <Statement />
        <ProductCards />
        <Failures />
        <Products />
        <Steps />
        <Questions />
        <Planner />
      </main>
      <Footer />
    </>
  );
}
