import SceneLoader from "@/components/canvas/SceneLoader";
import ScrollManager from "@/components/ScrollManager";
import IntroFX from "@/components/dom/IntroFX";
import CustomCursor from "@/components/dom/CustomCursor";
import Navbar from "@/components/dom/Navbar";
import Hero from "@/components/dom/Hero";
import {
  SectionInput,
  SectionProcessing,
  SectionScript,
  SectionVoice,
  SectionCaptions,
  SectionAssembly,
  SectionResult,
  SectionAgents,
} from "@/components/dom/Sections";
import Stats from "@/components/dom/Stats";
import Closing from "@/components/dom/Closing";

export default function Home() {
  return (
    <main className="relative">
      <SceneLoader />
      <ScrollManager />
      <IntroFX />
      <CustomCursor />
      <Navbar />
      <Hero />
      <SectionInput />
      <SectionProcessing />
      <SectionScript />
      <SectionVoice />
      <SectionCaptions />
      <SectionAssembly />
      <SectionResult />
      <SectionAgents />
      <Stats />
      <Closing />
    </main>
  );
}
