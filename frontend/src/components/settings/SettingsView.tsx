import React, { useState, useEffect } from 'react';
import {
  User,
  Sun,
  Moon,
  Cpu,
  CheckCircle,
  Save,
  Sparkles,
  RefreshCw,
  Key,
  AlertCircle,
  Lock,
} from 'lucide-react';
import { useTheme } from '../../context/ThemeContext';
import { api } from '../../lib/api';
import { AuthUser, ProviderTelemetry, StudentProfile, StudentSettingsData } from '../../types';
import { BentoCard, PageHeader, StatusPill } from '../ui/Primitives';

export const SettingsView: React.FC = () => {
  const { theme, toggleTheme } = useTheme();

  // Profile state
  const [profile, setProfile] = useState<StudentProfile>({
    name: '',
    course: '',
    branch: '',
    year: '',
    semester: '',
  });

  // Settings state
  const [settingsData, setSettingsData] = useState<StudentSettingsData>({
    preferred_provider: 'auto',
    default_answer_style: 'Simple explanation',
    default_difficulty: 'medium',
    preferred_session_minutes: 45,
    weekly_study_hours: 10,
  });

  // Provider telemetry
  const [telemetry, setTelemetry] = useState<ProviderTelemetry | null>(null);
  const [authUser, setAuthUser] = useState<AuthUser | null>(null);
  const [loading, setLoading] = useState(true);
  const [savingProfile, setSavingProfile] = useState(false);
  const [savingSettings, setSavingSettings] = useState(false);
  const [testingConn, setTestingConn] = useState(false);
  const [savingKey, setSavingKey] = useState(false);
  const [geminiApiKeyInput, setGeminiApiKeyInput] = useState('');
  const [geminiModelInput, setGeminiModelInput] = useState('');
  const [openaiApiKeyInput, setOpenaiApiKeyInput] = useState('');
  const [providerMsg, setProviderMsg] = useState<string | null>(null);
  const [saveSuccessMsg, setSaveSuccessMsg] = useState<string | null>(null);

  useEffect(() => {
    loadAll();
  }, []);

  const loadAll = async () => {
    try {
      setLoading(true);
      const [prof, stg, tel, me] = await Promise.all([
        api.getProfile(),
        api.getSettings(),
        api.getProvidersTelemetry(),
        api.getCurrentUser().catch(() => null),
      ]);
      setProfile(prof);
      setSettingsData(stg);
      setTelemetry(tel);
      setAuthUser(me);
      if (tel?.gemini?.model) setGeminiModelInput(tel.gemini.model);
    } catch (err) {
      console.error('Failed to load settings:', err);
    } finally {
      setLoading(false);
    }
  };

  const handleTestConnection = async () => {
    try {
      setTestingConn(true);
      setProviderMsg(null);
      const res = await api.testProviderConnection();
      if (res.telemetry) {
        setTelemetry(res.telemetry);
      } else {
        const fresh = await api.getProvidersTelemetry(true);
        setTelemetry(fresh);
      }
      setProviderMsg(
        res.connected
          ? `Connected cleanly: ${res.provider_name}`
          : `Connection check failed: ${res.detail}`
      );
      window.dispatchEvent(new Event('asip-provider-updated'));
    } catch (err: any) {
      setProviderMsg(`Connection check failed: ${err.message}`);
    } finally {
      setTestingConn(false);
    }
  };

  const handleSaveApiKey = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!geminiApiKeyInput.trim() && !geminiModelInput.trim() && !openaiApiKeyInput.trim()) return;
    try {
      setSavingKey(true);
      setProviderMsg(null);
      const tel = await api.configureProviders({
        gemini_api_key: geminiApiKeyInput.trim() || undefined,
        gemini_model: geminiModelInput.trim() || undefined,
        openai_api_key: openaiApiKeyInput.trim() || undefined,
      });
      setTelemetry(tel);
      setGeminiApiKeyInput('');
      setOpenaiApiKeyInput('');
      setProviderMsg(
        tel.gemini.connection === 'SUCCESS'
          ? `Provider config verified (${tel.active_provider}).`
          : `Saved settings, but connection reported: ${tel.gemini.detail}`
      );
      window.dispatchEvent(new Event('asip-provider-updated'));
    } catch (err: any) {
      setProviderMsg(`Could not update API config: ${err.message}`);
    } finally {
      setSavingKey(false);
    }
  };

  const handleClearOpenaiKey = async () => {
    try {
      setSavingKey(true);
      setProviderMsg(null);
      const tel = await api.configureProviders({ openai_api_key: '' });
      setTelemetry(tel);
      setOpenaiApiKeyInput('');
      setProviderMsg('Cleared expired OpenAI fallback key cleanly.');
      window.dispatchEvent(new Event('asip-provider-updated'));
    } catch (err: any) {
      setProviderMsg(`Could not clear OpenAI key: ${err.message}`);
    } finally {
      setSavingKey(false);
    }
  };

  const handleUpdateProfile = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      setSavingProfile(true);
      setSaveSuccessMsg(null);
      await api.updateProfile(profile);
      setSaveSuccessMsg('Profile updated successfully.');
      setTimeout(() => setSaveSuccessMsg(null), 3000);
    } catch (err: any) {
      alert(`Profile update failed: ${err.message}`);
    } finally {
      setSavingProfile(false);
    }
  };

  const handleUpdateSettings = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      setSavingSettings(true);
      setSaveSuccessMsg(null);
      await api.updateSettings(settingsData);
      setSaveSuccessMsg('Learning preferences saved successfully.');
      setTimeout(() => setSaveSuccessMsg(null), 3000);
    } catch (err: any) {
      alert(`Settings update failed: ${err.message}`);
    } finally {
      setSavingSettings(false);
    }
  };

  const inputClass =
    'w-full px-3.5 py-2.5 rounded-xl border border-border bg-surface/75 dark:bg-canvas/70 text-ink text-xs placeholder:text-ink-muted/80 focus:outline-none focus:border-focus focus:ring-2 focus:ring-focus/25 transition-colors';

  const isAdmin = (authUser?.role || '').trim().toLowerCase() === 'admin';
  const geminiHealthy =
    !!telemetry && telemetry.gemini.configured && telemetry.gemini.connection === 'SUCCESS';
  const openaiTone: 'good' | 'weak' | 'muted' =
    telemetry?.openai.connection === 'SUCCESS'
      ? 'good'
      : telemetry?.openai.connection === 'FAILED'
      ? 'weak'
      : 'muted';

  return (
    <div className="flex-1 overflow-y-auto bg-canvas ambient-canvas p-5 md:p-8">
      <div className="max-w-5xl mx-auto space-y-6 md:space-y-8">
        {/* Header */}
        <PageHeader
          eyebrow="Workspace Preferences"
          title="Settings & Student Profile"
          description="Configure your student identity, learning preferences, appearance, and AI provider routing."
          action={
            <>
              {loading && (
                <StatusPill tone="muted" className="font-mono">
                  <RefreshCw size={11} className="animate-spin" />
                  Syncing
                </StatusPill>
              )}
              {telemetry && (
                <StatusPill tone={geminiHealthy ? 'good' : 'spark'} dot pulse={geminiHealthy}>
                  {telemetry.active_provider}
                </StatusPill>
              )}
              <StatusPill tone="muted" className="capitalize">
                {theme} mode
              </StatusPill>
            </>
          }
        />

        {saveSuccessMsg && (
          <div className="glass-surface border border-good/30 bg-good/10 p-4 rounded-2xl text-good text-xs font-semibold flex items-center gap-2.5">
            <CheckCircle size={16} className="flex-shrink-0" />
            <span>{saveSuccessMsg}</span>
          </div>
        )}

        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          {/* Student Profile Card */}
          <BentoCard interactive={false} className="p-6 flex flex-col gap-5 min-w-0">
            <div className="flex items-center gap-3 border-b border-border/70 pb-4">
              <div className="h-10 w-10 rounded-xl bg-focus/10 border border-focus/20 text-focus flex items-center justify-center flex-shrink-0">
                <User size={19} />
              </div>
              <div className="min-w-0">
                <h2 className="font-heading font-bold text-base text-ink">Academic Identity</h2>
                <p className="text-xs text-ink-muted">
                  Personalizes tutor tone and curriculum scope
                </p>
              </div>
            </div>

            <form onSubmit={handleUpdateProfile} className="flex-1 flex flex-col justify-between gap-4 text-xs">
              <div className="space-y-4">
                <div>
                  <label className="block font-medium text-ink mb-1.5">Full Name</label>
                  <input
                    type="text"
                    value={profile.name}
                    onChange={(e) => setProfile({ ...profile, name: e.target.value })}
                    className={inputClass}
                  />
                </div>

                <div>
                  <label className="block font-medium text-ink mb-1.5">Degree / Course</label>
                  <input
                    type="text"
                    value={profile.course}
                    onChange={(e) => setProfile({ ...profile, course: e.target.value })}
                    className={inputClass}
                  />
                </div>

                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label className="block font-medium text-ink mb-1.5">Branch</label>
                    <input
                      type="text"
                      value={profile.branch}
                      onChange={(e) => setProfile({ ...profile, branch: e.target.value })}
                      className={inputClass}
                    />
                  </div>

                  <div>
                    <label className="block font-medium text-ink mb-1.5">Year</label>
                    <input
                      type="text"
                      value={profile.year}
                      onChange={(e) => setProfile({ ...profile, year: e.target.value })}
                      className={inputClass}
                    />
                  </div>
                </div>

                <div>
                  <label className="block font-medium text-ink mb-1.5">Current Semester</label>
                  <input
                    type="text"
                    value={profile.semester}
                    onChange={(e) => setProfile({ ...profile, semester: e.target.value })}
                    className={inputClass}
                  />
                </div>
              </div>

              <button
                type="submit"
                disabled={savingProfile}
                className="w-full py-2.5 px-4 rounded-xl bg-focus text-white font-semibold text-xs hover:bg-focus-hover shadow-sm transition-colors flex items-center justify-center gap-2 disabled:opacity-50 focus:outline-none focus:ring-2 focus:ring-focus/40"
              >
                <Save size={14} />
                <span>{savingProfile ? 'Saving Profile...' : 'Save Profile'}</span>
              </button>
            </form>
          </BentoCard>

          {/* Learning Preferences Card */}
          <BentoCard delay={0.05} interactive={false} className="p-6 flex flex-col gap-5 min-w-0">
            <div className="flex items-center gap-3 border-b border-border/70 pb-4">
              <div className="h-10 w-10 rounded-xl bg-spark/10 border border-spark/20 text-spark flex items-center justify-center flex-shrink-0">
                <Sparkles size={19} />
              </div>
              <div className="min-w-0">
                <h2 className="font-heading font-bold text-base text-ink">
                  Tutor Pedagogical Preferences
                </h2>
                <p className="text-xs text-ink-muted">
                  Tailor explanation styles and question difficulty
                </p>
              </div>
            </div>

            <form onSubmit={handleUpdateSettings} className="flex-1 flex flex-col justify-between gap-4 text-xs">
              <div className="space-y-4">
                <div>
                  <label className="block font-medium text-ink mb-1.5">
                    Default Explanation Style
                  </label>
                  <select
                    value={settingsData.default_answer_style}
                    onChange={(e) =>
                      setSettingsData({ ...settingsData, default_answer_style: e.target.value })
                    }
                    className={inputClass}
                  >
                    <option value="Simple explanation">Simple Explanation (Plain English)</option>
                    <option value="Deep dive">Deep Dive (Mathematical Proofs &amp; Rigor)</option>
                    <option value="Analogies only">Intuition &amp; Real-World Analogies</option>
                    <option value="Code-first">Code-First Implementations</option>
                  </select>
                </div>

                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label className="block font-medium text-ink mb-1.5">Default Difficulty</label>
                    <select
                      value={settingsData.default_difficulty}
                      onChange={(e) =>
                        setSettingsData({ ...settingsData, default_difficulty: e.target.value })
                      }
                      className={inputClass}
                    >
                      <option value="easy">Easy (Fundamentals)</option>
                      <option value="medium">Medium (Standard College)</option>
                      <option value="hard">Hard (GATE / Competition)</option>
                    </select>
                  </div>

                  <div>
                    <label className="block font-medium text-ink mb-1.5">
                      Session Target (Min)
                    </label>
                    <input
                      type="number"
                      min="15"
                      max="180"
                      step="15"
                      value={settingsData.preferred_session_minutes}
                      onChange={(e) =>
                        setSettingsData({
                          ...settingsData,
                          preferred_session_minutes: Number(e.target.value),
                        })
                      }
                      className={inputClass}
                    />
                  </div>
                </div>

                <div>
                  <label className="block font-medium text-ink mb-1.5">
                    Weekly Target Study Hours
                  </label>
                  <input
                    type="number"
                    min="1"
                    max="60"
                    value={settingsData.weekly_study_hours}
                    onChange={(e) =>
                      setSettingsData({
                        ...settingsData,
                        weekly_study_hours: Number(e.target.value),
                      })
                    }
                    className={inputClass}
                  />
                </div>
              </div>

              <button
                type="submit"
                disabled={savingSettings}
                className="w-full py-2.5 px-4 rounded-xl bg-focus text-white font-semibold text-xs hover:bg-focus-hover shadow-sm transition-colors flex items-center justify-center gap-2 disabled:opacity-50 focus:outline-none focus:ring-2 focus:ring-focus/40"
              >
                <Save size={14} />
                <span>{savingSettings ? 'Saving Preferences...' : 'Save Preferences'}</span>
              </button>
            </form>
          </BentoCard>

          {/* Appearance & Studio Theme */}
          <BentoCard
            delay={0.08}
            interactive={false}
            className="lg:col-span-2 p-5 md:p-6 flex flex-col sm:flex-row sm:items-center justify-between gap-4"
          >
            <div className="flex items-center gap-3.5 min-w-0">
              <div className="h-10 w-10 rounded-xl bg-surface-muted/80 border border-border text-ink flex items-center justify-center flex-shrink-0">
                {theme === 'dark' ? (
                  <Moon size={19} className="text-focus" />
                ) : (
                  <Sun size={19} className="text-spark" />
                )}
              </div>
              <div className="min-w-0">
                <h2 className="font-heading font-bold text-base text-ink">
                  Appearance &amp; Theme
                </h2>
                <p className="text-xs text-ink-muted">
                  Calm Study Studio color palette • High-contrast WCAG AA accessible
                </p>
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-3 flex-shrink-0">
              <StatusPill tone="focus" dot>
                Current Theme: <span className="capitalize font-semibold">{theme}</span>
              </StatusPill>

              <button
                type="button"
                onClick={toggleTheme}
                className="px-4 py-2 rounded-xl border border-border glass-surface hover:border-focus/40 text-xs font-semibold text-ink flex items-center gap-2 transition-colors focus:outline-none focus:ring-2 focus:ring-focus/25"
              >
                {theme === 'dark' ? (
                  <>
                    <Sun size={14} className="text-spark" />
                    <span>Switch to Light</span>
                  </>
                ) : (
                  <>
                    <Moon size={14} className="text-focus" />
                    <span>Switch to Dark</span>
                  </>
                )}
              </button>
            </div>
          </BentoCard>

          {/* AI Provider Telemetry Status & Key Setup */}
          <BentoCard
            delay={0.12}
            variant="hero"
            interactive={false}
            className="lg:col-span-2 p-6 space-y-5 min-w-0"
          >
            <div
              className="pointer-events-none absolute -top-20 -right-12 h-56 w-56 rounded-full blur-3xl opacity-80"
              style={{ background: 'var(--ambient-cyan)' }}
            />
            <div
              className="pointer-events-none absolute -bottom-24 left-8 h-48 w-48 rounded-full blur-3xl opacity-60"
              style={{ background: 'var(--ambient-violet)' }}
            />

            <div className="relative flex flex-col sm:flex-row sm:items-center justify-between border-b border-border/70 pb-4 gap-3">
              <div className="flex items-center gap-3 min-w-0">
                <div className="h-10 w-10 rounded-xl bg-focus/10 border border-focus/20 text-focus flex items-center justify-center flex-shrink-0">
                  <Cpu size={19} />
                </div>
                <div className="min-w-0">
                  <h2 className="font-heading font-bold text-base text-ink">AI Provider Status</h2>
                  <p className="text-xs text-ink-muted">Live Gemini &amp; OpenAI diagnostics</p>
                </div>
              </div>
              {isAdmin && (
                <button
                  type="button"
                  onClick={handleTestConnection}
                  disabled={testingConn}
                  className="self-start sm:self-auto px-3.5 py-2 rounded-xl border border-border glass-surface hover:border-focus/40 text-xs font-semibold text-ink flex items-center gap-1.5 transition-colors disabled:opacity-50 focus:outline-none focus:ring-2 focus:ring-focus/25 flex-shrink-0"
                >
                  <RefreshCw size={13} className={testingConn ? 'animate-spin' : ''} />
                  <span>{testingConn ? 'Testing...' : 'Test Connection'}</span>
                </button>
              )}
            </div>

            {providerMsg && (
              <div
                className={`relative p-3.5 rounded-xl text-xs border flex items-start gap-2 ${
                  telemetry?.gemini.connection === 'SUCCESS'
                    ? 'bg-good/10 border-good/25 text-good'
                    : 'bg-weak/10 border-weak/25 text-weak'
                }`}
              >
                <AlertCircle size={14} className="flex-shrink-0 mt-0.5" />
                <span className="break-words">{providerMsg}</span>
              </div>
            )}

            {telemetry ? (
              <div className="relative space-y-5 text-xs">
                <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                  {/* Google Gemini Status */}
                  <div className="p-4 rounded-2xl glass-surface border space-y-2 min-w-0">
                    <div className="flex items-start justify-between gap-2">
                      <div className="min-w-0">
                        <span className="font-heading font-semibold text-sm text-ink block">
                          Google Gemini
                        </span>
                        <span className="text-[11px] text-ink-muted font-mono break-all">
                          {telemetry.gemini.model}
                        </span>
                      </div>
                      <StatusPill
                        tone={geminiHealthy ? 'good' : 'weak'}
                        dot
                        pulse={geminiHealthy}
                        className="font-mono uppercase text-[10px] py-0.5 px-2.5 flex-shrink-0"
                      >
                        {telemetry.gemini.connection}
                      </StatusPill>
                    </div>
                    {telemetry.gemini.connection !== 'SUCCESS' && telemetry.gemini.detail && (
                      <p className="text-[11px] text-weak break-all leading-relaxed">
                        {telemetry.gemini.detail}
                      </p>
                    )}
                  </div>

                  {/* OpenAI Fallback Status */}
                  <div className="p-4 rounded-2xl glass-surface border space-y-2 min-w-0">
                    <div className="flex items-start justify-between gap-2">
                      <div className="min-w-0">
                        <span className="font-heading font-semibold text-sm text-ink block">
                          OpenAI Fallback
                        </span>
                        <span className="text-[11px] text-ink-muted font-mono break-all">
                          {telemetry.openai.model}
                        </span>
                      </div>
                      <StatusPill
                        tone={openaiTone}
                        dot={openaiTone !== 'muted'}
                        className="font-mono uppercase text-[10px] py-0.5 px-2.5 flex-shrink-0"
                      >
                        {telemetry.openai.connection ||
                          (telemetry.openai.configured ? 'CONFIGURED' : 'NOT CONFIGURED')}
                      </StatusPill>
                    </div>
                    {telemetry.openai.connection === 'FAILED' && telemetry.openai.detail && (
                      <div className="flex items-start justify-between gap-3 pt-1">
                        <p className="text-[11px] text-weak line-clamp-2 flex-1 break-words">
                          {telemetry.openai.detail}
                        </p>
                        {isAdmin && (
                          <button
                            type="button"
                            onClick={handleClearOpenaiKey}
                            disabled={savingKey}
                            className="text-[11px] font-semibold text-ink underline hover:text-weak flex-shrink-0 disabled:opacity-50 focus:outline-none focus:ring-2 focus:ring-weak/30 rounded"
                          >
                            Clear Expired Key
                          </button>
                        )}
                      </div>
                    )}
                  </div>
                </div>

                <div className="glass-surface border rounded-xl px-4 py-2.5 text-[11px] text-ink-muted flex flex-wrap items-center justify-center gap-2 font-mono">
                  <span>Active Provider:</span>
                  <strong className="text-focus">{telemetry.active_provider}</strong>
                </div>

                {/* Configure Gemini & OpenAI Key Form (Admin-only on backend) */}
                {isAdmin ? (
                  <form
                    onSubmit={handleSaveApiKey}
                    className="pt-4 border-t border-border/70 space-y-3"
                  >
                    <div className="flex items-center gap-2 text-ink font-semibold">
                      <Key size={14} className="text-focus" />
                      <span>Update AI Keys &amp; Model (.env)</span>
                    </div>
                    <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                      <input
                        type="password"
                        value={geminiApiKeyInput}
                        onChange={(e) => setGeminiApiKeyInput(e.target.value)}
                        placeholder="Paste new GEMINI_API_KEY (optional)"
                        className={inputClass}
                      />
                      <input
                        type="password"
                        value={openaiApiKeyInput}
                        onChange={(e) => setOpenaiApiKeyInput(e.target.value)}
                        placeholder="Paste new OPENAI_API_KEY sk-... fallback (optional)"
                        className={inputClass}
                      />
                    </div>
                    <div className="flex flex-col sm:flex-row items-stretch sm:items-center gap-3">
                      <input
                        type="text"
                        value={geminiModelInput}
                        onChange={(e) => setGeminiModelInput(e.target.value)}
                        placeholder="gemini-3.5-flash-lite"
                        className={`${inputClass} font-mono flex-1`}
                      />
                      <button
                        type="submit"
                        disabled={savingKey}
                        className="px-5 py-2.5 rounded-xl bg-focus text-white font-semibold text-xs hover:bg-focus-hover disabled:opacity-50 transition-colors focus:outline-none focus:ring-2 focus:ring-focus/40 flex-shrink-0"
                      >
                        {savingKey ? 'Saving...' : 'Save & Test'}
                      </button>
                    </div>
                  </form>
                ) : (
                  <div className="pt-4 border-t border-border/70 flex items-center gap-2.5 text-[11px] text-ink-muted">
                    <Lock size={13} className="text-spark flex-shrink-0" />
                    <span>
                      Server API keys and model configuration are restricted to administrators. Sign in with an admin account to modify provider credentials or run live probes.
                    </span>
                  </div>
                )}
              </div>
            ) : (
              <div className="relative text-xs text-ink-muted py-6 text-center flex items-center justify-center gap-2">
                <RefreshCw size={14} className="animate-spin text-focus" />
                <span>Detecting AI provider connections...</span>
              </div>
            )}
          </BentoCard>
        </div>
      </div>
    </div>
  );
};
