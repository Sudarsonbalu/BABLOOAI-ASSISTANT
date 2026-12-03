import { useEffect, useState } from 'react';
import { CentralAICoreStage } from './components/hologram/CentralAICoreStage';
import { BottomStatusBar } from './components/hud/BottomStatusBar';
import { ConfirmationModal } from './components/hud/ConfirmationModal';
import { OpeningIntro } from './components/hud/OpeningIntro';
import { TopHeaderBar } from './components/hud/TopHeaderBar';
import { SidebarNav } from './components/navigation/SidebarNav';
import { AgentWorkspacePage } from './pages/AgentWorkspacePage';
import { AIBrainAndVoicePage } from './pages/AIBrainAndVoicePage';
import { DevicesPage } from './pages/DevicesPage';
import { FileExplorerPage } from './pages/FileExplorerPage';
import { KnowledgePage } from './pages/KnowledgePage';
import { MemoryPage } from './pages/MemoryPage';
import { PlatformModulesPage } from './pages/PlatformModulesPage';
import { ReasoningPage } from './pages/ReasoningPage';
import { SecurityPage } from './pages/SecurityPage';
import { SettingsPage } from './pages/SettingsPage';
import { useBablooWebStore } from './stores/useBablooWebStore';

export function App() {
  const [navOpen, setNavOpen] = useState(false);
  const {
    introComplete,
    skipIntro,
    bootstrap,
    refreshHealth,
    refreshAllData,
    paired,
    activeSection,
    executionToast,
    dismissToast,
  } = useBablooWebStore();

  useEffect(() => {
    void bootstrap();
  }, [bootstrap]);

  useEffect(() => {
    const id = setInterval(() => {
      void refreshHealth();
      if (paired) {
        void refreshAllData();
      }
    }, 5000);
    return () => clearInterval(id);
  }, [paired, refreshHealth, refreshAllData]);

  return (
    <div className="relative h-screen w-screen flex flex-col text-[#e8eef2] overflow-hidden bg-[#04080f]">
      <div className="hud-bg" />
      {!introComplete && <OpeningIntro onComplete={skipIntro} />}
      <ConfirmationModal />

      {executionToast && (
        <div
          className={`fixed top-16 right-4 z-50 px-4 py-2.5 border text-xs flex items-center gap-3 shadow-lg backdrop-blur-md ${
            executionToast.kind === 'success'
              ? 'border-emerald-400/60 bg-[#0B0D10]/90 text-emerald-200'
              : 'border-red-400/60 bg-[#0B0D10]/90 text-red-200'
          }`}
        >
          <span>{executionToast.text}</span>
          <button onClick={dismissToast} className="text-[10px] underline opacity-80 hover:opacity-100">
            DISMISS
          </button>
        </div>
      )}

      {/* 1. Top Holographic Header */}
      <TopHeaderBar onToggleNav={() => setNavOpen((v) => !v)} />

      {/* 2. Single Unified BABLOO AI Interface + Reachable Multi-Page Routes */}
      <div className="flex-1 flex min-h-0 overflow-hidden">
        {(navOpen || activeSection !== 'command_center') && <SidebarNav />}
        <main className="flex-1 min-w-0 min-h-0 overflow-hidden relative">
          {activeSection === 'command_center' && <CentralAICoreStage />}
          {activeSection === 'ai_brain' && <AIBrainAndVoicePage mode="ai" />}
          {activeSection === 'voice_center' && <AIBrainAndVoicePage mode="voice" />}
          {activeSection === 'devices' && <DevicesPage />}
          {activeSection === 'applications' && <PlatformModulesPage section="applications" />}
          {activeSection === 'files' && <FileExplorerPage />}
          {activeSection === 'automation' && <AgentWorkspacePage />}
          {activeSection === 'memory' && <MemoryPage />}
          {activeSection === 'knowledge' && <KnowledgePage />}
          {activeSection === 'reasoning' && <ReasoningPage />}
          {activeSection === 'security' && <SecurityPage />}
          {activeSection === 'settings' && <SettingsPage />}
        </main>
      </div>

      {/* 3. Minimal Gemini / Ollama Availability Indicator */}
      <BottomStatusBar />
    </div>
  );
}

export default App;
