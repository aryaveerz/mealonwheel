import { LandingNavbar } from '@/components/landing/LandingNavbar';
import { HeroSection } from '@/components/landing/SplitHeroDispatch';
import { ScrollStoryCanvas } from '@/components/landing/ScrollStoryCanvas';
import {
  ClosingSection,
  EssentialsSection,
  HowItWorksSection,
  ImpactSection,
  IndiaSection,
  LandingFooter,
  SolveSection,
  WhySection,
} from '@/components/landing/LandingSections';

export function LandingPage() {
  return (
    <div className="min-h-screen bg-canvas text-text-primary overflow-x-clip">
      <LandingNavbar />
      <main className="relative z-10">
        <HeroSection />
        <div className="relative">
          <div
            className="landing-gradient-bg absolute inset-0 z-0 pointer-events-none"
            aria-hidden="true"
          />
          <div className="relative z-10">
            <ScrollStoryCanvas />
            <WhySection />
            <IndiaSection />
            <HowItWorksSection />
            <ImpactSection />
            <EssentialsSection />
            <SolveSection />
            <ClosingSection />
            <LandingFooter />
          </div>
        </div>
      </main>
    </div>
  );
}
