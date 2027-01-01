import React, { useState } from 'react';
import {
  Sparkles,
  CalendarClock,
  BrainCircuit,
  Target,
  ShieldCheck,
  Sun,
  Moon,
  Download,
} from 'lucide-react';
import { useTheme } from '../../context/ThemeContext';
import { useInstallPrompt } from '../../hooks/useInstallPrompt';
import { BentoCard } from '../ui/Primitives';
import { AuthFormPanel } from './AuthFormPanel';

interface AuthGatePageProps {
  onAuthenticated: () => void;
  initialMode?: 'login' | 'register';
}

const HIGHLIGHTS = [
  {
    icon: BrainCircuit,
    title: 'Grounded AI Academic Tutor',
    desc: 'Multi-turn tutoring grounded in your uploaded PDFs, slides, and syllabus topics with live web research when needed.',
  },
  {
    icon: CalendarClock,
    title: 'Conflict-Free Study Planner',
    desc: 'Converts weekly study targets into scheduled sessions, daily tasks, and deadline reminders.',
  },
  {
    icon: Target,
    title: 'Code IDE, Battles & Quizzes',
    desc: 'Practice in an 11-language compiler, timed Code Battles, adaptive quizzes, and an engineering calculator.',
  },
  {
    icon: ShieldCheck,
    title: 'Isolated Student Workspaces',
    desc: 'Every account keeps its own subjects, academic profile, calendar, notes, saved code, and AI memory.',
  },
];

export const AuthGatePage: React.FC<AuthGatePageProps> = ({
  onAuthenticated,
  initialMode = 'login',
}) => {
  const { theme, toggleTheme } = useTheme();
  const install = useInstallPrompt();
  const [authMode, setAuthMode] = useState<'login' | 'register'>(initialMode);

  return (
    <div className="min-h-[100dvh] w-full bg-canvas ambient-canvas text-ink flex flex-col font-sans">
      {/* Compact Top Header */}
      <header className="w-full max-w-6xl mx-auto px-4 sm:px-6 pt-5 pb-2 flex items-center justify-between gap-2">
        <div className="flex items-center gap-2.5">
          <div className="h-9 w-9 rounded-xl bg-gradient-to-br from-[#7C5CBF] to-[#B695E6] flex items-center justify-center text-white shadow-sm ring-1 ring-white/20">
            <Sparkles size={17} />
          </div>
          <div className="leading-tight">
            <span className="font-heading font-bold text-base text-ink block tracking-tight">
              AI Student Copilot
            </span>
            <span className="text-[10px] text-ink-muted block font-medium tracking-wider uppercase">
              Autonomous Study Agent 3.0
            </span>
          </div>
        </div>

        <div className="flex items-center gap-2">
          {install.canPrompt && (
            <button
              type="button"
              onClick={() => void install.promptInstall()}
              className="hidden sm:inline-flex px-3 py-2 rounded-xl border border-focus/30 bg-focus/10 hover:bg-focus/15 text-xs font-medium text-focus items-center gap-1.5 transition-colors"
            >
              <Download size={14} />
              <span>Install App</span>
            </button>
          )}
          <button
            type="button"
            onClick={toggleTheme}
            aria-label={theme === 'dark' ? 'Switch to light mode' : 'Switch to dark mode'}
            className="px-3 py-2 rounded-xl border border-border glass-surface hover:border-focus/40 text-xs font-medium text-ink flex items-center gap-1.5 transition-colors"
          >
            {theme === 'dark' ? <Sun size={14} className="text-spark" /> : <Moon size={14} className="text-focus" />}
            <span className="hidden sm:inline">{theme === 'dark' ? 'Light Mode' : 'Dark Mode'}</span>
          </button>
        </div>
      </header>

      {/* Main Split Onboarding + Auth Card */}
      <main className="flex-1 w-full max-w-6xl mx-auto px-4 sm:px-6 py-6 md:py-10 flex items-center">
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-8 lg:gap-10 w-full items-center">
          {/* Left Value Showcase */}
          <div className="lg:col-span-6 space-y-6 order-2 lg:order-1">
            <div className="space-y-3">
              <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-[11px] font-mono uppercase tracking-wider bg-focus/10 text-focus border border-focus/20">
                Personalized Study Workspace
              </span>
              <h1 className="font-heading font-bold text-3xl sm:text-4xl text-ink tracking-tight leading-[1.15]">
                Your all-in-one AI workspace for studying, coding & exams.
              </h1>
              <p className="text-sm text-ink-muted leading-relaxed max-w-xl">
                Keep your subjects, timetable, uploaded notes, coding practice, quiz scores, and AI
                agent plans synced securely inside one focused student workspace.
              </p>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3.5">
              {HIGHLIGHTS.map((item) => {
                const Icon = item.icon;
                return (
                  <BentoCard
                    key={item.title}
                    variant="subtle"
                    interactive={false}
                    className="p-4 space-y-2"
                  >
                    <div className="h-8 w-8 rounded-lg bg-focus/10 border border-focus/20 text-focus flex items-center justify-center">
                      <Icon size={16} />
                    </div>
                    <h2 className="font-heading font-semibold text-sm text-ink">{item.title}</h2>
                    <p className="text-xs text-ink-muted leading-relaxed">{item.desc}</p>
                  </BentoCard>
                );
              })}
            </div>
          </div>

          {/* Right Sign In / Sign Up Card */}
          <div className="lg:col-span-6 order-1 lg:order-2 w-full max-w-lg mx-auto lg:max-w-none">
            <BentoCard variant="hero" interactive={false} className="p-5 sm:p-7 space-y-5">
              <div
                className="pointer-events-none absolute -top-16 -right-12 h-44 w-44 rounded-full blur-3xl opacity-70"
                style={{ background: 'var(--ambient-cyan)' }}
              />
              <div className="relative space-y-1">
                <h2 className="font-heading font-bold text-xl text-ink tracking-tight">
                  {authMode === 'register' ? 'Create Your Account' : 'Welcome Back, Scholar'}
                </h2>
                <p className="text-xs text-ink-muted">
                  {authMode === 'register'
                    ? 'Set up your personal study workspace in seconds — academic details are optional.'
                    : 'Sign in below to access your synced subjects, chats, code, and study plans.'}
                </p>
              </div>

              <div className="relative">
                <AuthFormPanel
                  onAuthenticated={onAuthenticated}
                  defaultMode={initialMode}
                  onModeChange={setAuthMode}
                />
              </div>
            </BentoCard>
          </div>
        </div>
      </main>

      <footer className="w-full max-w-6xl mx-auto px-4 sm:px-6 pb-5 pt-2 flex flex-wrap items-center justify-between gap-2 text-[11px] text-ink-muted border-t border-border/40">
        <span>AI Student Copilot · Study Agent 3.0</span>
        <span className="flex items-center gap-1.5">
          <ShieldCheck size={12} className="text-good" />
          <span>PBKDF2-SHA256 Auth · Isolated User Data · Installable PWA</span>
        </span>
      </footer>
    </div>
  );
};
