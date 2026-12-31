import React, { useEffect, useState } from 'react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { AnimatePresence, MotionConfig, motion } from 'framer-motion';
import * as Tooltip from '@radix-ui/react-tooltip';
import { ThemeProvider } from './context/ThemeContext';
import { api } from './lib/api';
import { AuthSessionData } from './types';
import { AuthGatePage } from './components/auth/AuthGatePage';
import { AppShell, NavTab } from './components/layout/AppShell';
import { DashboardView } from './components/dashboard/DashboardView';
import { ChatView } from './components/chat/ChatView';
import { MaterialsView } from './components/materials/MaterialsView';
import { SyllabusView } from './components/syllabus/SyllabusView';
import { QuizzesView } from './components/quizzes/QuizzesView';
import { MockExamsView } from './components/mock_exams/MockExamsView';
import { CodeIdeView } from './components/code/CodeIdeView';
import { CodeBattleView } from './components/code_battle/CodeBattleView';
import { ScientificCalculatorView } from './components/calculator/ScientificCalculatorView';
import { PlannerView } from './components/planner/PlannerView';
import { CalendarView } from './components/calendar/CalendarView';
import { GoalsView } from './components/goals/GoalsView';
import { WeaknessesView } from './components/weaknesses/WeaknessesView';
import { AnalyticsView } from './components/analytics/AnalyticsView';
import { ReportsView } from './components/reports/ReportsView';
import { MemoryView } from './components/memory/MemoryView';
import { AgentsView } from './components/agents/AgentsView';
import { SettingsView } from './components/settings/SettingsView';
import { DiagnosticsView } from './components/diagnostics/DiagnosticsView';
import { EASE_OUT_EXPO } from './components/ui/Primitives';

const queryClient = new QueryClient();

export const AppContent: React.FC<{ session: AuthSessionData }> = ({ session }) => {
  const [currentTab, setCurrentTab] = useState<NavTab>('dashboard');
  const [pendingQuizTopic, setPendingQuizTopic] = useState<string | undefined>(undefined);
  const [pendingTutorTopic, setPendingTutorTopic] = useState<string | undefined>(undefined);

  const isFullHeightTab = currentTab === 'chat' || currentTab === 'code_ide' || currentTab === 'code_battle';

  return (
    <AppShell currentTab={currentTab} onSelectTab={setCurrentTab} initialSession={session}>
      <AnimatePresence mode="wait" initial={false}>
        <motion.div
          key={currentTab}
          initial={{ opacity: 0, y: 6 }}
          animate={{ opacity: 1, y: 0 }}
          exit={{ opacity: 0, y: -4 }}
          transition={{ duration: 0.2, ease: EASE_OUT_EXPO }}
          className={isFullHeightTab ? 'h-full w-full' : 'min-h-full w-full'}
        >
          {currentTab === 'dashboard' && (
            <DashboardView
              session={session}
              onNavigateToChat={() => setCurrentTab('chat')}
              onNavigateToPlanner={() => setCurrentTab('planner')}
              onNavigateToQuizzes={() => setCurrentTab('quizzes')}
              onNavigateToMaterials={() => setCurrentTab('materials')}
              onNavigateToAnalytics={() => setCurrentTab('analytics')}
              onNavigateToReports={() => setCurrentTab('reports')}
              onNavigateToSyllabus={() => setCurrentTab('syllabus')}
              onNavigateToCalendar={() => setCurrentTab('calendar')}
            />
          )}

          {currentTab === 'chat' && (
            <ChatView
              initialTopic={pendingTutorTopic}
              onInitialTopicConsumed={() => setPendingTutorTopic(undefined)}
              onStartFocusedPractice={(topic) => {
                setPendingQuizTopic(topic);
                setCurrentTab('quizzes');
              }}
              onNavigate={(tab) => setCurrentTab(tab as any)}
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
                setCurrentTab('chat');
              }}
            />
          )}

          {currentTab === 'calculator' && (
            <ScientificCalculatorView
              storageScope={String(session.user.id)}
              onAskTutor={(prompt) => {
                setPendingTutorTopic(prompt);
                setCurrentTab('chat');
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
                setCurrentTab('quizzes');
              }}
              onAskTutor={(topicName) => {
                setPendingTutorTopic(topicName);
                setCurrentTab('chat');
              }}
            />
          )}

          {currentTab === 'analytics' && <AnalyticsView />}

          {currentTab === 'reports' && <ReportsView />}

          {currentTab === 'memory' && <MemoryView />}

          {currentTab === 'agents' && <AgentsView />}

          {currentTab === 'settings' && <SettingsView />}

          {currentTab === 'diagnostics' && <DiagnosticsView />}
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
