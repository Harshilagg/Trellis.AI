import { Failures } from '@/components/home/failures';
import { Footer } from '@/components/home/footer';
import { Hero } from '@/components/home/hero';
import { Nav } from '@/components/site/nav';
import { Planner } from '@/components/home/planner';
import { ProductCards } from '@/components/home/product-cards';
import { Products } from '@/components/home/products';
import { Questions } from '@/components/home/questions';
import { Statement } from '@/components/home/statement';
import { Steps } from '@/components/home/steps';
import { Symbols } from '@/components/home/symbols';
import { areaName, sampleFacts } from '@/lib/site/facts';

/** The design in website-design-v4, section by section. */
export default async function Home() {
  const { areas } = await sampleFacts();
  return (
    <>
      <a className="skip" href="#top">
        Skip to the content
      </a>
      <Symbols />
      <Nav />
      <main id="top" tabIndex={-1}>
        <Hero />
        <Statement />
        <ProductCards areas={areas.map(([area, n]) => [areaName(area), n])} />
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
