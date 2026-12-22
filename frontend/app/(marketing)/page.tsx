import { HOW } from '@/content/site-content';
import { AgentReplay } from '@/components/marketing/AgentReplay';
import { Footer } from '@/components/marketing/Footer';
import { Hero } from '@/components/marketing/Hero';
import { LanguageCard } from '@/components/marketing/LanguageCard';
import { Nav } from '@/components/marketing/Nav';
import { Planner } from '@/components/marketing/Planner';
import { Products } from '@/components/marketing/Products';
import { Questions } from '@/components/marketing/Questions';
import { ScrollBrief } from '@/components/marketing/ScrollBrief';
import { ScrollTests } from '@/components/marketing/ScrollTests';
import { Symbols } from '@/components/marketing/Symbols';
import { WrongSentence } from '@/components/marketing/WrongSentence';

export default function MarketingPage() {
  return (
    <>
      <Symbols />
      <Nav />
      <main id="top">
        <Hero />
        <div style={{ height: 'clamp(40px,6vw,90px)' }}></div>
        <ScrollBrief />
        <ScrollTests />
        <section className="in" id="how" style={{ paddingTop: 'clamp(56px,8vw,120px)' }}>
          <h2 className="hd">{HOW.heading}</h2>
          <div className="bn">
            <WrongSentence />
            <LanguageCard />
            <AgentReplay />
          </div>
        </section>
        <Products />
        <Questions />
        <Planner />
      </main>
      <Footer />
    </>
  );
}
