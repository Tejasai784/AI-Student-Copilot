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
    timezone: 'Asia/Kolkata',
    daily_max_study_hours: 6,
    auto_approve_routine_writes: false,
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
  const [grokApiKeyInput, setGrokApiKeyInput] = useState('');
  const [grokModelInput, setGrokModelInput] = useState('');
  const [openaiApiKeyInput, setOpenaiApiKeyInput] = useState('');
  const [openaiModelInput, setOpenaiModelInput] = useState('');
  const [preferredProviderInput, setPreferredProviderInput] = useState('gemini');
  const [providerMsg, setProviderMsg] = useState<string | null>(null);
  const [saveSuccessMsg, setSaveSuccessMsg] = useState<string | null>(null);

  useEffect(() => {
    loadAll();
    const handler = () => {
      api
        .getSettings()
        .then((stg) => setSettingsData(stg))
        .catch(() => {});
    };
    window.addEventListener('asip-provider-updated', handler);
    return () => window.removeEventListener('asip-provider-updated', handler);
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
      if (tel?.grok?.model) setGrokModelInput(tel.grok.model);
      if (tel?.openai?.model) setOpenaiModelInput(tel.openai.model);
      if (tel?.preferred_provider) setPreferredProviderInput(tel.preferred_provider);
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
    if (
      !geminiApiKeyInput.trim() &&
      !geminiModelInput.trim() &&
      !openaiApiKeyInput.trim() &&
      !openaiModelInput.trim() &&
      !preferredProviderInput
    ) {
      return;
    }
    try {
      setSavingKey(true);
      setProviderMsg(null);
      const tel = await api.configureProviders({
        gemini_api_key: geminiApiKeyInput.trim() || undefined,
        gemini_model: geminiModelInput.trim() || undefined,
        grok_api_key: grokApiKeyInput.trim() || undefined,
        grok_model: grokModelInput.trim() || undefined,
        openai_api_key: openaiApiKeyInput.trim() || undefined,
        openai_model: openaiModelInput.trim() || undefined,
        preferred_provider: preferredProviderInput || undefined,
      });
      setTelemetry(tel);
      setGeminiApiKeyInput('');
      setGrokApiKeyInput('');
      setOpenaiApiKeyInput('');
      if (tel.preferred_provider) setPreferredProviderInput(tel.preferred_provider);
      const prefNow = tel.preferred_provider || preferredProviderInput;
      const geminiOk = tel.gemini.connection === 'SUCCESS';
      const grokOk = tel.grok?.connection === 'SUCCESS';
      const openaiOk = tel.openai.connection === 'SUCCESS';
      const activeOk =
        prefNow === 'gemini'
          ? geminiOk
          : prefNow === 'grok'
          ? grokOk
          : prefNow === 'openai'
          ? openaiOk
          : geminiOk || grokOk || openaiOk;
      const detail =
        prefNow === 'grok'
          ? tel.grok?.detail || tel.grok?.connection || 'Not configured'
          : prefNow === 'openai'
          ? tel.openai.detail || tel.openai.connection
          : tel.gemini.detail;
      setProviderMsg(
        activeOk
          ? `Provider config verified (${tel.active_provider}).`
          : `Saved settings, but connection reported: ${detail}`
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
      window.dispatchEvent(new Event('asip-provider-updated'));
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
  const grokHealthy =
    !!telemetry?.grok && telemetry.grok.configured && telemetry.grok.connection === 'SUCCESS';
  const openaiHealthy =
    !!telemetry && telemetry.openai.configured && telemetry.openai.connection === 'SUCCESS';
  const anyOnlineHealthy = geminiHealthy || grokHealthy || openaiHealthy;
  const preferredNow = (telemetry?.preferred_provider || 'gemini').toLowerCase();
  const grokTone: 'good' | 'weak' | 'muted' =
    telemetry?.grok?.connection === 'SUCCESS'
      ? 'good'
      : telemetry?.grok?.connection === 'FAILED' || telemetry?.grok?.connection === 'NO CREDITS'
      ? 'weak'
      : 'muted';
  const openaiTone: 'good' | 'weak' | 'muted' =
    telemetry?.openai.connection === 'SUCCESS'
      ? 'good'
      : telemetry?.openai.connection === 'FAILED' || telemetry?.openai.connection === 'NO CREDITS'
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
                <StatusPill tone={anyOnlineHealthy ? 'good' : 'spark'} dot pulse={anyOnlineHealthy}>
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

            {authUser && (
              <div className="p-3.5 rounded-xl bg-surface-muted/60 border border-border/80 flex flex-wrap items-center justify-between gap-2 text-[11px]">
                <div className="space-y-0.5 min-w-0">
                  <div className="flex items-center gap-2 flex-wrap">
                    <span className="font-mono font-semibold text-focus">@{authUser.username}</span>
                    <span className="px-2 py-0.5 rounded-full font-mono uppercase text-[10px] bg-surface border border-border text-ink-muted">
                      {authUser.role}
                    </span>
                  </div>
                  <p className="text-ink-muted truncate">
                    {authUser.email || 'No email linked to this account'}
                  </p>
                </div>
                <span className="text-[10px] font-mono text-ink-muted">
                  Joined {new Date(authUser.created_at).toLocaleDateString()}
                </span>
              </div>
            )}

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
                    Preferred AI Model (Your Account)
                  </label>
                  <select
                    value={settingsData.preferred_provider || 'auto'}
                    onChange={(e) =>
                      setSettingsData({ ...settingsData, preferred_provider: e.target.value })
                    }
                    className={inputClass}
                  >
                    <option value="auto">Auto (Gemini → Grok Failover)</option>
                    <option value="gemini">Google Gemini ({telemetry?.gemini.model || 'gemini-3.5-flash-lite'})</option>
                    <option value="grok">xAI Grok ({telemetry?.grok?.model || 'grok-3-mini'})</option>
                  </select>
                </div>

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

                <div className="grid grid-cols-2 gap-3">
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
                  <div>
                    <label className="block font-medium text-ink mb-1.5">
                      Daily Max Study Hours
                    </label>
                    <input
                      type="number"
                      min="0.5"
                      max="16"
                      step="0.5"
                      value={settingsData.daily_max_study_hours ?? 6}
                      onChange={(e) =>
                        setSettingsData({
                          ...settingsData,
                          daily_max_study_hours: Number(e.target.value),
                        })
                      }
                      className={inputClass}
                    />
                  </div>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 items-end">
                  <div>
                    <label className="block font-medium text-ink mb-1.5">Timezone</label>
                    <select
                      value={settingsData.timezone || 'Asia/Kolkata'}
                      onChange={(e) =>
                        setSettingsData({ ...settingsData, timezone: e.target.value })
                      }
                      className={inputClass}
                    >
                      <option value="Asia/Kolkata">Asia/Kolkata (IST)</option>
                      <option value="UTC">UTC</option>
                      <option value="America/New_York">America/New_York (EST/EDT)</option>
                      <option value="Europe/London">Europe/London (GMT/BST)</option>
                    </select>
                  </div>
                  <label className="flex items-center gap-2.5 p-2.5 rounded-xl border border-border bg-surface/60 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={Boolean(settingsData.auto_approve_routine_writes)}
                      onChange={(e) =>
                        setSettingsData({
                          ...settingsData,
                          auto_approve_routine_writes: e.target.checked,
                        })
                      }
                      className="rounded border-border text-focus focus:ring-focus"
                    />
                    <span className="text-[11px] font-medium text-ink">
                      Auto-approve routine agent writes
                    </span>
                  </label>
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
                  <p className="text-xs text-ink-muted">Gemini primary with xAI Grok fallback</p>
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
                  providerMsg.includes('verified') || providerMsg.includes('Connected') || providerMsg.includes('Cleared')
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
                        <span className="font-heading font-semibold text-sm text-ink flex items-center gap-2">
                          <span>Google Gemini</span>
                          {preferredNow !== 'openai' && (
                            <span className="text-[9px] font-mono uppercase px-1.5 py-0.5 rounded bg-focus/10 text-focus border border-focus/20">
                              Primary
                            </span>
                          )}
                        </span>
                        <span className="text-[11px] text-ink-muted font-mono break-all">
                          {telemetry.gemini.model}
                        </span>
                      </div>
                      <StatusPill
                        tone={geminiHealthy ? 'good' : telemetry.gemini.configured ? 'weak' : 'muted'}
                        dot={telemetry.gemini.configured}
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

                  {/* xAI Grok Status (Fallback) */}
                  <div className="p-4 rounded-2xl glass-surface border space-y-2 min-w-0">
                    <div className="flex items-start justify-between gap-2">
                      <div className="min-w-0">
                        <span className="font-heading font-semibold text-sm text-ink flex items-center gap-2">
                          <span>xAI Grok</span>
                          {preferredNow === 'grok' ? (
                            <span className="text-[9px] font-mono uppercase px-1.5 py-0.5 rounded bg-focus/10 text-focus border border-focus/20">
                              Primary
                            </span>
                          ) : (
                            <span className="text-[9px] font-mono uppercase px-1.5 py-0.5 rounded bg-surface-muted text-ink-muted border border-border">
                              Fallback
                            </span>
                          )}
                        </span>
                        <span className="text-[11px] text-ink-muted font-mono break-all">
                          {telemetry.grok?.model || 'grok-3-mini'}
                        </span>
                      </div>
                      <StatusPill
                        tone={grokTone}
                        dot={grokTone !== 'muted'}
                        pulse={grokHealthy}
                        className="font-mono uppercase text-[10px] py-0.5 px-2.5 flex-shrink-0"
                      >
                        {telemetry.grok?.connection || 'NOT CONFIGURED'}
                      </StatusPill>
                    </div>
                    {telemetry.grok?.detail && telemetry.grok.connection !== 'SUCCESS' && (
                      <p className="text-[11px] text-ink-muted break-words leading-relaxed">
                        {telemetry.grok.detail}
                      </p>
                    )}
                  </div>

                  {/* OpenAI Legacy Status (shown compactly only if configured) */}
                  {telemetry.openai.configured && (
                    <div className="md:col-span-2 p-3.5 rounded-2xl glass-surface border space-y-1.5 min-w-0 opacity-85">
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-xs font-semibold text-ink">
                          OpenAI (Legacy Optional · <span className="font-mono font-normal text-ink-muted">{telemetry.openai.model}</span>)
                        </span>
                        <div className="flex items-center gap-2">
                          <StatusPill
                            tone={openaiTone}
                            dot={openaiTone !== 'muted'}
                            pulse={openaiHealthy}
                            className="font-mono uppercase text-[10px] py-0.5 px-2"
                          >
                            {telemetry.openai.connection}
                          </StatusPill>
                          {isAdmin && (
                            <button
                              type="button"
                              onClick={handleClearOpenaiKey}
                              disabled={savingKey}
                              className="text-[11px] font-semibold text-ink underline hover:text-weak flex-shrink-0 disabled:opacity-50"
                            >
                              Remove Key
                            </button>
                          )}
                        </div>
                      </div>
                      {telemetry.openai.connection !== 'SUCCESS' && telemetry.openai.detail && (
                        <p className="text-[11px] text-weak line-clamp-2 break-words">
                          {telemetry.openai.detail}
                        </p>
                      )}
                    </div>
                  )}
                </div>

                <div className="glass-surface border rounded-xl px-4 py-2.5 text-[11px] text-ink-muted flex flex-wrap items-center justify-center gap-2 font-mono">
                  <span>Active Provider:</span>
                  <strong className="text-focus">{telemetry.active_provider}</strong>
                  <span className="text-border">·</span>
                  <span>Routing:</span>
                  <strong className="text-ink uppercase">{preferredNow}</strong>
                </div>

                {/* Configure OpenAI & Gemini Key Form (Admin-only on backend) */}
                {isAdmin ? (
                  <form
                    onSubmit={handleSaveApiKey}
                    className="pt-4 border-t border-border/70 space-y-3"
                  >
                    <div className="flex items-center gap-2 text-ink font-semibold">
                      <Key size={14} className="text-focus" />
                      <span>Primary Provider, API Keys &amp; Models (.env)</span>
                    </div>
                    <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                      <div>
                        <label className="block text-[10px] font-mono uppercase tracking-wider text-ink-muted mb-1">
                          Primary Provider
                        </label>
                        <select
                          value={preferredProviderInput}
                          onChange={(e) => setPreferredProviderInput(e.target.value)}
                          className={inputClass}
                        >
                          <option value="gemini">Gemini Primary (Grok fallback)</option>
                          <option value="grok">Grok Primary (Gemini fallback)</option>
                          <option value="auto">Auto (Gemini → Grok)</option>
                        </select>
                      </div>
                      <div>
                        <label className="block text-[10px] font-mono uppercase tracking-wider text-ink-muted mb-1">
                          Grok Model (Fallback)
                        </label>
                        <input
                          type="text"
                          value={grokModelInput}
                          onChange={(e) => setGrokModelInput(e.target.value)}
                          placeholder="grok-3-mini"
                          className={`${inputClass} font-mono`}
                        />
                      </div>
                    </div>
                    <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                      <input
                        type="password"
                        value={geminiApiKeyInput}
                        onChange={(e) => setGeminiApiKeyInput(e.target.value)}
                        placeholder="Paste GEMINI_API_KEY (primary)"
                        className={inputClass}
                      />
                      <input
                        type="password"
                        value={grokApiKeyInput}
                        onChange={(e) => setGrokApiKeyInput(e.target.value)}
                        placeholder="Paste XAI_API_KEY / GROK_API_KEY (xai-...)"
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
