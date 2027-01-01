import React, { Suspense, lazy, useCallback, useEffect, useState } from 'react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { AnimatePresence, MotionConfig, motion } from 'framer-motion';
import * as Tooltip from '@radix-ui/react-tooltip';
import { ThemeProvider } from './context/ThemeContext';
import { api } from './lib/api';
import { AuthSessionData } from './types';
import { AuthGatePage } from './components/auth/AuthGatePage';
import { AppShell, NavTab } from './components/layout/AppShell';
import { EASE_OUT_EXPO } from './components/ui/Primitives';

const DashboardView = lazy(() => import('./components/dashboard/DashboardView').then((m) => ({ default: m.DashboardView })));

const ChatView = lazy(() => import('./components/chat/ChatView').then((m) => ({ default: m.ChatView })));
const MaterialsView = lazy(() => import('./components/materials/MaterialsView').then((m) => ({ default: m.MaterialsView })));
const SyllabusView = lazy(() => import('./components/syllabus/SyllabusView').then((m) => ({ default: m.SyllabusView })));
const QuizzesView = lazy(() => import('./components/quizzes/QuizzesView').then((m) => ({ default: m.QuizzesView })));
const MockExamsView = lazy(() => import('./components/mock_exams/MockExamsView').then((m) => ({ default: m.MockExamsView })));
const CodeIdeView = lazy(() => import('./components/code/CodeIdeView').then((m) => ({ default: m.CodeIdeView })));
const CodeBattleView = lazy(() => import('./components/code_battle/CodeBattleView').then((m) => ({ default: m.CodeBattleView })));
const ScientificCalculatorView = lazy(() =>
  import('./components/calculator/ScientificCalculatorView').then((m) => ({ default: m.ScientificCalculatorView }))
);
const PlannerView = lazy(() => import('./components/planner/PlannerView').then((m) => ({ default: m.PlannerView })));
const CalendarView = lazy(() => import('./components/calendar/CalendarView').then((m) => ({ default: m.CalendarView })));
const GoalsView = lazy(() => import('./components/goals/GoalsView').then((m) => ({ default: m.GoalsView })));
const WeaknessesView = lazy(() => import('./components/weaknesses/WeaknessesView').then((m) => ({ default: m.WeaknessesView })));
const AnalyticsView = lazy(() => import('./components/analytics/AnalyticsView').then((m) => ({ default: m.AnalyticsView })));
const ReportsView = lazy(() => import('./components/reports/ReportsView').then((m) => ({ default: m.ReportsView })));
const MemoryView = lazy(() => import('./components/memory/MemoryView').then((m) => ({ default: m.MemoryView })));
const AgentsView = lazy(() => import('./components/agents/AgentsView').then((m) => ({ default: m.AgentsView })));
const SettingsView = lazy(() => import('./components/settings/SettingsView').then((m) => ({ default: m.SettingsView })));
const DiagnosticsView = lazy(() => import('./components/diagnostics/DiagnosticsView').then((m) => ({ default: m.DiagnosticsView })));

const queryClient = new QueryClient();

const TAB_TO_PATH: Record<NavTab, string> = {
  dashboard: '/dashboard',
  chat: '/chat',
  materials: '/materials',
  syllabus: '/syllabus',
  quizzes: '/quizzes',
  mock_exams: '/mock-exams',
  code_ide: '/code-ide',
  code_battle: '/code-battle',
  calculator: '/calculator',
  planner: '/planner',
  calendar: '/calendar',
  goals: '/goals',
  weaknesses: '/weaknesses',
  analytics: '/analytics',
  reports: '/reports',
  memory: '/memory',
  agents: '/agents',
  settings: '/settings',
  diagnostics: '/diagnostics',
};

const PATH_TO_TAB: Record<string, NavTab> = {
  '/': 'dashboard',
  '/dashboard': 'dashboard',
  '/chat': 'chat',
  '/tutor': 'chat',
  '/materials': 'materials',
  '/syllabus': 'syllabus',
  '/quizzes': 'quizzes',
  '/mock-exams': 'mock_exams',
  '/mock_exams': 'mock_exams',
  '/code-ide': 'code_ide',
  '/code_ide': 'code_ide',
  '/code-battle': 'code_battle',
  '/code_battle': 'code_battle',
  '/calculator': 'calculator',
  '/planner': 'planner',
  '/calendar': 'calendar',
  '/goals': 'goals',
  '/weaknesses': 'weaknesses',
  '/analytics': 'analytics',
  '/reports': 'reports',
  '/memory': 'memory',
  '/agents': 'agents',
  '/settings': 'settings',
  '/diagnostics': 'diagnostics',
};

function resolveTabFromLocation(): NavTab {
  if (typeof window === 'undefined') return 'dashboard';
  const normalized = window.location.pathname.replace(/\/+$/, '').toLowerCase() || '/';
  return PATH_TO_TAB[normalized] ?? 'dashboard';
}

const ViewFallback: React.FC = () => (
  <div className="h-full w-full min-h-[260px] flex flex-col items-center justify-center gap-2.5 p-8 text-ink-muted">
    <div className="h-7 w-7 rounded-full border-2 border-focus border-t-transparent animate-spin" />
    <span className="text-xs font-mono">Loading view...</span>
  </div>
);

export const AppContent: React.FC<{ session: AuthSessionData }> = ({ session }) => {
  const [currentTab, setCurrentTabState] = useState<NavTab>(() => resolveTabFromLocation());
  const [pendingQuizTopic, setPendingQuizTopic] = useState<string | undefined>(undefined);
  const [pendingTutorTopic, setPendingTutorTopic] = useState<string | undefined>(undefined);

  const navigateToTab = useCallback((tab: NavTab) => {
    setCurrentTabState(tab);
    if (typeof window !== 'undefined') {
      const targetPath = TAB_TO_PATH[tab] || '/dashboard';
      if (window.location.pathname !== targetPath) {
        window.history.pushState({ tab }, '', targetPath);
      }
    }
  }, []);

  useEffect(() => {
    const onPopState = () => {
      setCurrentTabState(resolveTabFromLocation());
    };
    window.addEventListener('popstate', onPopState);
    return () => window.removeEventListener('popstate', onPopState);
  }, []);

  const isFullHeightTab = currentTab === 'chat' || currentTab === 'code_ide' || currentTab === 'code_battle';

  return (
    <AppShell currentTab={currentTab} onSelectTab={navigateToTab} initialSession={session}>
      <AnimatePresence mode="wait" initial={false}>
        <motion.div
          key={currentTab}
          initial={{ opacity: 0, y: 6 }}
          animate={{ opacity: 1, y: 0 }}
          exit={{ opacity: 0, y: -4 }}
          transition={{ duration: 0.2, ease: EASE_OUT_EXPO }}
          className={isFullHeightTab ? 'h-full w-full' : 'min-h-full w-full'}
        >
          <Suspense fallback={<ViewFallback />}>
            {currentTab === 'dashboard' && (
              <DashboardView
                session={session}
                onNavigateToChat={() => navigateToTab('chat')}
                onNavigateToPlanner={() => navigateToTab('planner')}
                onNavigateToQuizzes={() => navigateToTab('quizzes')}
                onNavigateToMaterials={() => navigateToTab('materials')}
                onNavigateToAnalytics={() => navigateToTab('analytics')}
                onNavigateToReports={() => navigateToTab('reports')}
                onNavigateToSyllabus={() => navigateToTab('syllabus')}
                onNavigateToCalendar={() => navigateToTab('calendar')}
              />
            )}

            {currentTab === 'chat' && (
              <ChatView
                initialTopic={pendingTutorTopic}
                onInitialTopicConsumed={() => setPendingTutorTopic(undefined)}
                onStartFocusedPractice={(topic) => {
                  setPendingQuizTopic(topic);
                  navigateToTab('quizzes');
                }}
                onNavigate={(tab) => navigateToTab(tab as NavTab)}
              />
            )}

            {currentTab === 'materials' && <MaterialsView />}

            {currentTab === 'syllabus' && <SyllabusView />}

            {currentTab === 'quizzes' && (
              <QuizzesView
                initialTopic={pendingQuizTopic}
                onInitialTopicConsumed={() => setPendingQuizTopic(undefined)}
              />
            )}

            {currentTab === 'mock_exams' && <MockExamsView />}

            {currentTab === 'code_ide' && <CodeIdeView />}

            {currentTab === 'code_battle' && (
              <CodeBattleView
                username={session.user.username}
                onAskTutor={(prompt) => {
                  setPendingTutorTopic(prompt);
                  navigateToTab('chat');
                }}
              />
            )}

            {currentTab === 'calculator' && (
              <ScientificCalculatorView
                storageScope={String(session.user.id)}
                onAskTutor={(prompt) => {
                  setPendingTutorTopic(prompt);
                  navigateToTab('chat');
                }}
              />
            )}

            {currentTab === 'planner' && <PlannerView />}

            {currentTab === 'calendar' && <CalendarView />}

            {currentTab === 'goals' && <GoalsView />}

            {currentTab === 'weaknesses' && (
              <WeaknessesView
                onPracticeTopic={(topicName) => {
                  setPendingQuizTopic(topicName);
                  navigateToTab('quizzes');
                }}
                onAskTutor={(topicName) => {
                  setPendingTutorTopic(topicName);
                  navigateToTab('chat');
                }}
              />
            )}

            {currentTab === 'analytics' && <AnalyticsView />}

            {currentTab === 'reports' && <ReportsView />}

            {currentTab === 'memory' && <MemoryView />}

            {currentTab === 'agents' && <AgentsView />}

            {currentTab === 'settings' && <SettingsView />}

            {currentTab === 'diagnostics' && <DiagnosticsView />}
          </Suspense>
        </motion.div>
      </AnimatePresence>
    </AppShell>
  );
};

export const App: React.FC = () => {
  const [authRevision, setAuthRevision] = useState(0);
  const [sessionChecking, setSessionChecking] = useState(true);
  const [session, setSession] = useState<AuthSessionData | null>(null);

  const checkSession = async () => {
    try {
      const nextSession = await api.getAuthSession();
      setSession(nextSession);
    } catch {
      setSession(null);
    } finally {
      setSessionChecking(false);
    }
  };

  useEffect(() => {
    void checkSession();
    const onAuthChanged = () => {
      queryClient.clear();
      setAuthRevision((r) => r + 1);
      void checkSession();
    };
    window.addEventListener('asip-auth-changed', onAuthChanged);
    return () => window.removeEventListener('asip-auth-changed', onAuthChanged);
  }, []);

  return (
    <QueryClientProvider client={queryClient}>
      <ThemeProvider>
        <MotionConfig reducedMotion="user">
          <Tooltip.Provider delayDuration={180}>
            {sessionChecking ? (
              <div className="min-h-[100dvh] w-full bg-canvas ambient-canvas text-ink flex flex-col items-center justify-center gap-3 p-6">
                <div className="h-9 w-9 rounded-full border-2 border-focus border-t-transparent animate-spin" />
                <p className="text-xs font-mono text-ink-muted">Checking student session...</p>
              </div>
            ) : !session ? (
              <AuthGatePage onAuthenticated={() => void checkSession()} />
            ) : (
              <AppContent key={`${authRevision}-${session.user.id}`} session={session} />
            )}
          </Tooltip.Provider>
        </MotionConfig>
      </ThemeProvider>
    </QueryClientProvider>
  );
};

export default App;
