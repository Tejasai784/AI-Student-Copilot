import React, { useState, useEffect } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import * as Dialog from '@radix-ui/react-dialog';
import {
  LayoutDashboard,
  MessageSquare,
  UploadCloud,
  FileText,
  HelpCircle,
  Award,
  Calendar,
  CalendarDays,
  CheckSquare,
  Download,
  AlertTriangle,
  TrendingUp,
  FileCheck,
  Brain,
  Activity,
  Settings as SettingsIcon,
  Server,
  Sun,
  Moon,
  ChevronLeft,
  ChevronRight,
  Menu,
  Sparkles,
  LogIn,
  LogOut,
  X,
  Code2,
  Calculator,
  Swords,
} from 'lucide-react';
import { useTheme } from '../../context/ThemeContext';
import { api } from '../../lib/api';
import { AuthSessionData, AuthUser, StudentProfile } from '../../types';
import { AuthModal } from '../auth/AuthModal';
import { RadixTooltip, EASE_OUT_EXPO } from '../ui/Primitives';
import { useInstallPrompt } from '../../hooks/useInstallPrompt';
import { ModelSwitcher } from './ModelSwitcher';

export type NavTab =
  | 'dashboard'
  | 'chat'
  | 'materials'
  | 'syllabus'
  | 'quizzes'
  | 'mock_exams'
  | 'code_ide'
  | 'code_battle'
  | 'calculator'
  | 'planner'
  | 'calendar'
  | 'goals'
  | 'weaknesses'
  | 'analytics'
  | 'reports'
  | 'memory'
  | 'agents'
  | 'settings'
  | 'diagnostics';

const TAB_TITLES: Record<NavTab, string> = {
  dashboard: 'Today Dashboard',
  chat: 'AI Academic Tutor',
  materials: 'Course Materials',
  syllabus: 'Syllabus & Topics',
  quizzes: 'Practice Quizzes',
  mock_exams: 'Mock Exams',
  code_ide: 'Code IDE',
  code_battle: 'Code Battle',
  calculator: 'Scientific Calculator',
  planner: 'Study Planner',
  calendar: 'Academic Calendar',
  goals: 'Goals & Tasks',
  weaknesses: 'Weak Topics',
  analytics: 'Progress Analytics',
  reports: 'Readiness Reports',
  memory: 'Personalization',
  agents: 'Agent Traces',
  settings: 'Settings',
  diagnostics: 'Diagnostics',
};

interface AppShellProps {
  currentTab: NavTab;
  onSelectTab: (tab: NavTab) => void;
  initialSession?: AuthSessionData | null;
  children: React.ReactNode;
}

export const AppShell: React.FC<AppShellProps> = ({
  currentTab,
  onSelectTab,
  initialSession,
  children,
}) => {
  const { theme, toggleTheme } = useTheme();
  const [collapsed, setCollapsed] = useState(false);
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [profile, setProfile] = useState<StudentProfile | null>(initialSession?.profile ?? null);
  const [authUser, setAuthUser] = useState<AuthUser | null>(initialSession?.user ?? null);
  const [authModalOpen, setAuthModalOpen] = useState(false);
  const [iosHelpOpen, setIosHelpOpen] = useState(false);
  const install = useInstallPrompt();

  const loadAccountAndProfile = () => {
    api
      .getAuthSession()
      .then((sess) => {
        if (sess) {
          if (sess.profile) setProfile(sess.profile);
          setAuthUser(sess.user);
          return;
        }
        return Promise.all([
          api.getProfile().catch(() => null),
          api.getCurrentUser().catch(() => null),
        ]).then(([p, u]) => {
          if (p && p.name) setProfile(p);
          if (u) setAuthUser(u);
        });
      })
      .catch(() => {});
  };

  useEffect(() => {
    loadAccountAndProfile();
  }, [currentTab]);

  useEffect(() => {
    const authHandler = () => loadAccountAndProfile();
    window.addEventListener('asip-auth-changed', authHandler);
    return () => window.removeEventListener('asip-auth-changed', authHandler);
  }, []);

  const studentName = profile?.name || authUser?.full_name || authUser?.username || 'Student';
  const getInitials = (name: string): string => {
    const parts = name.trim().split(/\s+/).filter(Boolean);
    if (parts.length === 0) return 'ST';
    if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
    return (parts[0][0] + (parts[1]?.[0] || parts[0][1] || '')).toUpperCase();
  };
  const studentInitials = getInitials(studentName);
  const studentBranchOrCourse =
    profile?.branch?.trim() || profile?.course?.trim() || 'Academic Workspace';
  const studentYear = profile?.year
    ? profile.year.replace(/\byear\b/i, 'Year')
    : 'Academic Workspace';
  const studentSubtext = authUser
    ? `@${authUser.username} · ${studentBranchOrCourse}`
    : `${studentBranchOrCourse} · ${studentYear}`;

  const isAdmin = (authUser?.role || '').trim().toLowerCase() === 'admin';

  const navGroups = [
    {
      label: 'Learn',
      items: [
        { id: 'dashboard', label: 'Today Dashboard', icon: LayoutDashboard },
        { id: 'chat', label: 'AI Academic Tutor', icon: MessageSquare },
        { id: 'materials', label: 'Course Materials', icon: UploadCloud },
        { id: 'syllabus', label: 'Syllabus & Topics', icon: FileText },
      ],
    },
    {
      label: 'Practice',
      items: [
        { id: 'quizzes', label: 'Practice Quizzes', icon: HelpCircle },
        { id: 'mock_exams', label: 'Mock Exams', icon: Award },
        { id: 'code_ide', label: 'Code IDE', icon: Code2 },
        { id: 'code_battle', label: 'Code Battle', icon: Swords },
        { id: 'calculator', label: 'Scientific Calculator', icon: Calculator },
      ],
    },
    {
      label: 'Track',
      items: [
        { id: 'planner', label: 'Study Planner', icon: Calendar },
        { id: 'calendar', label: 'Academic Calendar', icon: CalendarDays },
        { id: 'goals', label: 'Goals & Tasks', icon: CheckSquare },
        { id: 'weaknesses', label: 'Weak Topics', icon: AlertTriangle },
        { id: 'analytics', label: 'Progress Analytics', icon: TrendingUp },
        { id: 'reports', label: 'Readiness Reports', icon: FileCheck },
      ],
    },
    {
      label: 'System',
      items: [
        { id: 'memory', label: 'Personalization', icon: Brain },
        { id: 'agents', label: 'Agent Traces', icon: Activity },
        { id: 'settings', label: 'Settings', icon: SettingsIcon },
        ...(isAdmin ? [{ id: 'diagnostics', label: 'Diagnostics', icon: Server }] : []),
      ],
    },
  ];

  return (
    <div className="flex h-[100dvh] w-full bg-canvas ambient-canvas text-ink overflow-hidden font-sans">
      {/* Desktop Linear/Glass Sidebar */}
      <motion.aside
        animate={{ width: collapsed ? 76 : 248 }}
        transition={{ duration: 0.24, ease: EASE_OUT_EXPO }}
        className="hidden md:flex flex-col border-r glass-surface z-20 flex-shrink-0 overflow-hidden"
      >
        {/* Brand Header */}
        <div className="flex items-center justify-between px-3.5 h-16 border-b border-border/80 flex-shrink-0">
          <button
            type="button"
            onClick={() => onSelectTab('dashboard')}
            className="flex items-center gap-2.5 overflow-hidden text-left group"
          >
            <div className="h-9 w-9 rounded-xl bg-gradient-to-br from-[#7C5CBF] to-[#B695E6] flex items-center justify-center text-white shadow-sm flex-shrink-0 ring-1 ring-white/20">
              <Sparkles size={17} />
            </div>
            <AnimatePresence initial={false}>
              {!collapsed && (
                <motion.div
                  initial={{ opacity: 0, x: -6 }}
                  animate={{ opacity: 1, x: 0 }}
                  exit={{ opacity: 0, x: -6 }}
                  transition={{ duration: 0.16 }}
                  className="leading-tight whitespace-nowrap"
                >
                  <span className="font-heading font-bold text-[15px] text-ink block tracking-tight">
                    ASIP V2.0
                  </span>
                  <span className="text-[10px] text-ink-muted block font-medium tracking-wide uppercase">
                    Student Copilot
                  </span>
                </motion.div>
              )}
            </AnimatePresence>
          </button>

          <RadixTooltip content={collapsed ? 'Expand sidebar' : 'Collapse sidebar'} side="right">
            <button
              type="button"
              onClick={() => setCollapsed(!collapsed)}
              aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
              className="p-1.5 rounded-lg text-ink-muted hover:text-ink hover:bg-surface-muted/80 transition-colors flex-shrink-0"
            >
              {collapsed ? <ChevronRight size={15} /> : <ChevronLeft size={15} />}
            </button>
          </RadixTooltip>
        </div>

        {/* Nav Items with Linear active pill layoutId */}
        <nav className="flex-1 overflow-y-auto px-2.5 py-4 space-y-5" aria-label="Main navigation">
          {navGroups.map((group) => (
            <div key={group.label} className="space-y-0.5">
              {!collapsed && (
                <div className="px-3 text-[10px] font-semibold tracking-[0.12em] text-ink-muted/70 uppercase font-mono mb-1.5">
                  {group.label}
                </div>
              )}
              {group.items.map((item) => {
                const Icon = item.icon;
                const isActive = currentTab === item.id;
                return (
                  <RadixTooltip
                    key={item.id}
                    content={item.label}
                    side="right"
                    disabled={!collapsed}
                  >
                    <button
                      type="button"
                      onClick={() => onSelectTab(item.id as NavTab)}
                      className={`relative w-full flex items-center gap-2.5 px-3 py-2 rounded-xl text-[13px] font-medium transition-colors focus:outline-none focus-visible:ring-1 focus-visible:ring-focus ${
                        isActive
                          ? 'text-ink'
                          : 'text-ink-muted hover:text-ink hover:bg-surface-muted/50'
                      } ${collapsed ? 'justify-center px-0' : ''}`}
                    >
                      {isActive && (
                        <motion.span
                          layoutId="sidebarActivePill"
                          transition={{ type: 'spring', stiffness: 420, damping: 34 }}
                          className="absolute inset-0 rounded-xl bg-focus/12 dark:bg-focus/15 border border-focus/25 shadow-[inset_0_1px_0_rgba(255,255,255,0.06)]"
                        />
                      )}
                      {isActive && !collapsed && (
                        <span className="absolute left-0 top-2 bottom-2 w-0.5 rounded-full bg-focus" />
                      )}
                      <Icon
                        size={16}
                        className={`relative z-10 flex-shrink-0 ${
                          isActive ? 'text-focus' : 'text-ink-muted'
                        }`}
                      />
                      {!collapsed && (
                        <span className="relative z-10 truncate">{item.label}</span>
                      )}
                    </button>
                  </RadixTooltip>
                );
              })}
            </div>
          ))}
        </nav>

        {/* User Footer */}
        <div className="p-3 border-t border-border/80 bg-surface-muted/25 space-y-2 flex-shrink-0">
          <div className={`flex items-center gap-2.5 ${collapsed ? 'justify-center' : ''}`}>
            <div className="h-8 w-8 rounded-full bg-gradient-to-br from-focus/20 to-indigo-500/20 border border-focus/30 text-focus font-heading font-bold text-xs flex items-center justify-center flex-shrink-0">
              {studentInitials}
            </div>
            {!collapsed && (
              <div className="overflow-hidden flex-1">
                <p className="text-xs font-semibold text-ink truncate">{studentName}</p>
                <p className="text-[10px] text-ink-muted truncate font-mono">{studentSubtext}</p>
              </div>
            )}
          </div>
          {!collapsed && (
            <div className="flex items-center gap-1.5">
              <button
                type="button"
                onClick={() => setAuthModalOpen(true)}
                className="flex-1 py-1.5 px-2.5 rounded-lg border border-border bg-surface/80 hover:bg-surface-muted text-[11px] font-medium text-ink flex items-center justify-center gap-1.5 transition-colors"
              >
                <LogIn size={12} className="text-focus" />
                <span>{authUser ? 'Switch Student' : 'Sign In / Register'}</span>
              </button>
              {authUser && (
                <RadixTooltip content="Sign out to login screen" side="top">
                  <button
                    type="button"
                    onClick={() => void api.logoutAccount()}
                    className="p-1.5 rounded-lg border border-border bg-surface/80 hover:bg-weak/10 text-ink-muted hover:text-weak transition-colors"
                    aria-label="Sign out"
                  >
                    <LogOut size={13} />
                  </button>
                </RadixTooltip>
              )}
            </div>
          )}
        </div>
      </motion.aside>

      {/* Main Content Area */}
      <div className="flex-1 flex flex-col min-w-0 h-full overflow-hidden">
        {/* Minimal Linear/Glass Top Header */}
        <header className="h-16 border-b glass-surface-strong px-3 sm:px-4 md:px-6 flex items-center justify-between gap-2 z-10 flex-shrink-0 overflow-hidden">
          <div className="flex items-center gap-2 sm:gap-3 min-w-0 flex-1">
            <button
              type="button"
              onClick={() => setMobileMenuOpen(true)}
              className="md:hidden p-2 rounded-lg text-ink-muted hover:text-ink hover:bg-surface-muted flex-shrink-0"
              aria-label="Open navigation menu"
            >
              <Menu size={19} />
            </button>
            <h1 className="font-heading font-semibold text-sm sm:text-base md:text-lg text-ink tracking-tight truncate">
              {TAB_TITLES[currentTab] || currentTab.replace('_', ' ')}
            </h1>

            {/* Segmented Quick Switcher (Bento/Linear feel) */}
            <div className="hidden lg:flex items-center ml-4 p-0.5 rounded-xl border border-border bg-surface-muted/50">
              {([
                { id: 'dashboard', label: 'Today Dashboard' },
                { id: 'chat', label: 'AI Academic Tutor' },
              ] as const).map((tab) => {
                const active = currentTab === tab.id;
                return (
                  <button
                    key={tab.id}
                    type="button"
                    onClick={() => onSelectTab(tab.id)}
                    className={`relative px-3 py-1 rounded-lg text-xs font-medium transition-colors ${
                      active ? 'text-ink' : 'text-ink-muted hover:text-ink'
                    }`}
                  >
                    {active && (
                      <motion.span
                        layoutId="headerSegment"
                        transition={{ type: 'spring', stiffness: 450, damping: 35 }}
                        className="absolute inset-0 rounded-lg bg-surface border border-border shadow-sm"
                      />
                    )}
                    <span className="relative z-10">{tab.label}</span>
                  </button>
                );
              })}
            </div>
          </div>

          <div className="flex items-center gap-1.5 sm:gap-2 md:gap-2.5 flex-shrink-0">
            {/* Per-User AI Model Switcher (shown inline on md+, inside mobile drawer on <md) */}
            <div className="hidden md:block">
              <ModelSwitcher onOpenSettings={() => onSelectTab('settings')} />
            </div>

            {/* Student Account button */}
            <button
              type="button"
              onClick={() => setAuthModalOpen(true)}
              className="flex items-center gap-1.5 px-2 sm:px-3 py-1.5 rounded-lg border border-border bg-surface/70 hover:bg-surface-muted text-xs font-medium text-ink transition-colors"
            >
              <LogIn size={13} className="text-focus flex-shrink-0" />
              <span className="max-w-[78px] sm:max-w-[140px] md:max-w-none truncate">
                {authUser ? `@${authUser.username}` : 'Student Login'}
              </span>
              {authUser?.role === 'admin' && (
                <span className="hidden sm:inline text-[9px] font-mono uppercase px-1.5 py-0.5 rounded bg-focus/12 text-focus border border-focus/20">
                  Admin
                </span>
              )}
            </button>

            {authUser && (
              <RadixTooltip content="Sign out" side="bottom">
                <button
                  type="button"
                  onClick={() => void api.logoutAccount()}
                  aria-label="Sign out"
                  className="p-1.5 rounded-lg border border-border bg-surface/70 hover:bg-weak/10 text-ink-muted hover:text-weak transition-colors"
                >
                  <LogOut size={14} />
                </button>
              </RadixTooltip>
            )}

            {/* Quick Ask AI Tutor button on mobile/non-chat views */}
            {currentTab !== 'chat' && (
              <button
                type="button"
                onClick={() => onSelectTab('chat')}
                className="lg:hidden flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg bg-focus/12 text-focus border border-focus/25 hover:bg-focus/20 text-xs font-semibold transition-colors"
              >
                <Sparkles size={13} />
                <span className="hidden sm:inline">Ask AI Tutor</span>
              </button>
            )}

            {/* PWA Install App button (shows when browser supports install or on iOS Safari) */}
            {install.showInstallButton && (
              <RadixTooltip content="Install Student Copilot on your home screen" side="bottom">
                <button
                  type="button"
                  onClick={() => {
                    if (install.canPrompt) {
                      void install.promptInstall();
                    } else if (install.isIos) {
                      setIosHelpOpen(true);
                    }
                  }}
                  className="hidden sm:flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg bg-focus/12 text-focus border border-focus/25 hover:bg-focus hover:text-white text-xs font-semibold transition-colors"
                >
                  <Download size={13} />
                  <span>Install App</span>
                </button>
              </RadixTooltip>
            )}

            {/* Theme Toggle */}
            <RadixTooltip content={theme === 'dark' ? 'Switch to light mode' : 'Switch to dark mode'} side="bottom">
              <button
                type="button"
                onClick={toggleTheme}
                aria-label="Toggle light or dark theme"
                className="p-2 rounded-lg text-ink-muted hover:text-ink hover:bg-surface-muted/80 transition-colors border border-transparent hover:border-border"
              >
                {theme === 'dark' ? <Sun size={16} className="text-spark" /> : <Moon size={16} />}
              </button>
            </RadixTooltip>
          </div>
        </header>

        {/* Scrollable / Full-height Content Body */}
        <main className={`flex-1 bg-transparent ${currentTab === 'chat' || currentTab === 'code_ide' || currentTab === 'code_battle' ? 'overflow-hidden' : 'overflow-y-auto'}`}>
          {children}
        </main>
      </div>

      {/* Accessible Radix UI Mobile Drawer */}
      <Dialog.Root open={mobileMenuOpen} onOpenChange={setMobileMenuOpen}>
        <Dialog.Portal>
          <Dialog.Overlay className="fixed inset-0 z-50 bg-black/50 backdrop-blur-sm md:hidden" />
          <Dialog.Content className="fixed inset-y-0 left-0 z-50 w-72 max-w-[82vw] glass-surface-strong border-r border-border flex flex-col p-4 shadow-2xl md:hidden focus:outline-none">
            <div className="flex items-center justify-between pb-4 border-b border-border/80">
              <div className="flex items-center gap-2.5">
                <div className="h-8 w-8 rounded-xl bg-gradient-to-br from-focus to-indigo-500 flex items-center justify-center text-white">
                  <Sparkles size={15} />
                </div>
                <Dialog.Title className="font-heading font-bold text-base text-ink">
                  ASIP V2.0
                </Dialog.Title>
              </div>
              <Dialog.Close asChild>
                <button
                  type="button"
                  aria-label="Close navigation menu"
                  className="p-1.5 rounded-lg text-ink-muted hover:text-ink hover:bg-surface-muted"
                >
                  <X size={16} />
                </button>
              </Dialog.Close>
            </div>
            <div className="flex-1 overflow-y-auto py-4 space-y-4">
              {navGroups.map((group) => (
                <div key={group.label}>
                  <p className="text-[10px] font-mono font-semibold text-ink-muted/70 uppercase tracking-[0.12em] px-2 mb-1.5">
                    {group.label}
                  </p>
                  <div className="space-y-0.5">
                    {group.items.map((item) => {
                      const active = currentTab === item.id;
                      return (
                        <button
                          key={item.id}
                          type="button"
                          onClick={() => {
                            onSelectTab(item.id as NavTab);
                            setMobileMenuOpen(false);
                          }}
                          className={`w-full flex items-center gap-2.5 px-3 py-2 rounded-xl text-sm font-medium transition-colors ${
                            active
                              ? 'bg-focus/15 text-focus border border-focus/25'
                              : 'text-ink-muted hover:bg-surface-muted hover:text-ink'
                          }`}
                        >
                          <item.icon size={16} />
                          <span>{item.label}</span>
                        </button>
                      );
                    })}
                  </div>
                </div>
              ))}
            </div>
            <div className="pt-3 border-t border-border/80 space-y-2.5 text-[11px] font-mono text-ink-muted">
              <div className="flex items-center justify-between gap-2 p-2.5 rounded-xl bg-surface-muted/60 border border-border/70">
                <div className="flex items-center gap-2 min-w-0">
                  <div className="h-7 w-7 rounded-full bg-focus/15 border border-focus/30 text-focus font-heading font-bold text-[11px] flex items-center justify-center flex-shrink-0">
                    {studentInitials}
                  </div>
                  <div className="min-w-0 font-sans">
                    <p className="text-xs font-semibold text-ink truncate">{studentName}</p>
                    <p className="text-[10px] text-ink-muted truncate font-mono">{studentSubtext}</p>
                  </div>
                </div>
                <div className="flex items-center gap-1 flex-shrink-0">
                  <button
                    type="button"
                    onClick={() => {
                      setMobileMenuOpen(false);
                      setAuthModalOpen(true);
                    }}
                    aria-label="Switch Student"
                    className="px-2 py-1 rounded-lg border border-border bg-surface text-ink text-[10px] font-sans font-semibold hover:bg-surface-muted"
                  >
                    Switch
                  </button>
                  {authUser && (
                    <button
                      type="button"
                      onClick={() => {
                        setMobileMenuOpen(false);
                        void api.logoutAccount();
                      }}
                      aria-label="Sign out"
                      className="p-1.5 rounded-lg border border-border bg-surface text-weak hover:bg-weak/10"
                    >
                      <LogOut size={12} />
                    </button>
                  )}
                </div>
              </div>
              {install.showInstallButton && (
                <button
                  type="button"
                  onClick={() => {
                    setMobileMenuOpen(false);
                    if (install.canPrompt) {
                      void install.promptInstall();
                    } else if (install.isIos) {
                      setIosHelpOpen(true);
                    }
                  }}
                  className="w-full py-2 px-3 rounded-xl bg-focus text-white font-sans text-xs font-semibold flex items-center justify-center gap-1.5"
                >
                  <Download size={13} />
                  <span>Install App to Home Screen</span>
                </button>
              )}
              <ModelSwitcher
                onOpenSettings={() => {
                  setMobileMenuOpen(false);
                  onSelectTab('settings');
                }}
              />
            </div>
          </Dialog.Content>
        </Dialog.Portal>
      </Dialog.Root>

      <AuthModal
        open={authModalOpen}
        onClose={() => setAuthModalOpen(false)}
        onAuthenticated={() => {
          loadAccountAndProfile();
          window.dispatchEvent(new Event('asip-provider-updated'));
        }}
      />

      {/* iOS Safari Add-to-Home-Screen guidance */}
      <Dialog.Root open={iosHelpOpen} onOpenChange={setIosHelpOpen}>
        <Dialog.Portal>
          <Dialog.Overlay className="fixed inset-0 z-50 bg-black/55 backdrop-blur-sm" />
          <Dialog.Content className="fixed left-1/2 top-1/2 z-50 w-[90vw] max-w-sm -translate-x-1/2 -translate-y-1/2 rounded-3xl border border-border bg-surface p-6 shadow-2xl space-y-3 focus:outline-none">
            <div className="flex items-center justify-between">
              <Dialog.Title className="font-heading font-bold text-base text-ink">
                Install on iPhone / iPad
              </Dialog.Title>
              <Dialog.Close asChild>
                <button type="button" aria-label="Close" className="p-1 rounded-lg text-ink-muted hover:text-ink">
                  <X size={16} />
                </button>
              </Dialog.Close>
            </div>
            <Dialog.Description className="text-xs text-ink-muted leading-relaxed">
              In Safari, tap the <strong className="text-ink">Share</strong> icon at the bottom of
              the screen, then tap <strong className="text-ink">Add to Home Screen</strong> to launch
              Student Copilot like a native app.
            </Dialog.Description>
          </Dialog.Content>
        </Dialog.Portal>
      </Dialog.Root>
    </div>
  );
};
