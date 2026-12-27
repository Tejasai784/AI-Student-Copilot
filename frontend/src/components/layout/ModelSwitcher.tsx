import React, { useEffect, useState, useCallback } from 'react';
import * as Popover from '@radix-ui/react-popover';
import { Check, ChevronDown, Cpu, Loader2, Settings2, Sparkles, Zap } from 'lucide-react';
import { api } from '../../lib/api';
import { ProviderTelemetry } from '../../types';

type ProviderChoice = 'auto' | 'gemini' | 'grok' | 'openai';

const STORAGE_KEY = 'asip_preferred_provider';

interface ModelSwitcherProps {
  onOpenSettings: () => void;
}

function readCachedChoice(): ProviderChoice {
  try {
    const v = (window.localStorage.getItem(STORAGE_KEY) || '').trim().toLowerCase();
    if (v === 'gemini' || v === 'grok' || v === 'openai' || v === 'auto') return v;
  } catch {
    // ignore storage limits
  }
  return 'auto';
}

export const ModelSwitcher: React.FC<ModelSwitcherProps> = ({ onOpenSettings }) => {
  const [open, setOpen] = useState(false);
  const [choice, setChoice] = useState<ProviderChoice>(readCachedChoice);
  const [telemetry, setTelemetry] = useState<ProviderTelemetry | null>(null);
  const [fastModels, setFastModels] = useState<{
    gemini: boolean;
    grok?: boolean;
    openai: boolean;
    gemini_model: string;
    grok_model?: string;
    openai_model: string;
    preferred: string;
  } | null>(null);
  const [saving, setSaving] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const loadState = useCallback(() => {
    api
      .getSettings()
      .then((stg) => {
        const pref = (stg?.preferred_provider || 'auto').trim().toLowerCase();
        if (pref === 'gemini' || pref === 'grok' || pref === 'openai' || pref === 'auto') {
          setChoice(pref);
          try {
            window.localStorage.setItem(STORAGE_KEY, pref);
          } catch {
            // ignore
          }
        }
      })
      .catch(() => {});

    api
      .getActiveProviderFast()
      .then((fast) => {
        setFastModels({
          gemini: fast.gemini,
          grok: (fast as any).grok,
          openai: fast.openai,
          gemini_model: fast.gemini_model,
          grok_model: (fast as any).grok_model,
          openai_model: fast.openai_model,
          preferred: fast.preferred,
        });
      })
      .catch(() => {});

    api
      .getProvidersTelemetry()
      .then((tel) => setTelemetry(tel))
      .catch(() => {});
  }, []);

  useEffect(() => {
    loadState();
    const onProviderUpdate = () => loadState();
    const onAuthChange = () => loadState();
    window.addEventListener('asip-provider-updated', onProviderUpdate);
    window.addEventListener('asip-auth-changed', onAuthChange);
    return () => {
      window.removeEventListener('asip-provider-updated', onProviderUpdate);
      window.removeEventListener('asip-auth-changed', onAuthChange);
    };
  }, [loadState]);

  const handleSelect = async (next: ProviderChoice) => {
    if (next === choice) {
      setOpen(false);
      return;
    }
    const prev = choice;
    setErrorMsg(null);
    setChoice(next);
    setSaving(true);
    try {
      await api.updateSettings({ preferred_provider: next });
      try {
        window.localStorage.setItem(STORAGE_KEY, next);
      } catch {
        // ignore
      }
      window.dispatchEvent(new Event('asip-provider-updated'));
      setOpen(false);
    } catch (err: any) {
      setChoice(prev);
      setErrorMsg(err?.message || 'Could not save model preference.');
    } finally {
      setSaving(false);
    }
  };

  const geminiModel = telemetry?.gemini?.model || fastModels?.gemini_model || 'gemini-3.5-flash-lite';
  const grokModel = telemetry?.grok?.model || fastModels?.grok_model || 'grok-3-mini';
  const openaiModel = telemetry?.openai?.model || fastModels?.openai_model || 'gpt-4o-mini';
  const serverPrimary = (
    telemetry?.preferred_provider ||
    fastModels?.preferred ||
    'gemini'
  ).toLowerCase();

  const geminiConn =
    telemetry?.gemini?.connection || (fastModels?.gemini ? 'READY' : 'NOT CONFIGURED');
  const grokConn =
    telemetry?.grok?.connection || (fastModels?.grok ? 'READY' : 'NOT CONFIGURED');

  const geminiOk =
    telemetry ? telemetry.gemini.connection === 'SUCCESS' : Boolean(fastModels?.gemini);
  const grokOk =
    telemetry?.grok ? telemetry.grok.connection === 'SUCCESS' : Boolean(fastModels?.grok);
  const openaiOk =
    telemetry ? telemetry.openai.connection === 'SUCCESS' : Boolean(fastModels?.openai);

  const effectiveKey: 'gemini' | 'grok' | 'openai' | 'offline' = (() => {
    if (choice === 'gemini') {
      if (geminiOk) return 'gemini';
      if (grokOk) return 'grok';
      if (openaiOk) return 'openai';
      return 'offline';
    }
    if (choice === 'grok') {
      if (grokOk) return 'grok';
      if (geminiOk) return 'gemini';
      if (openaiOk) return 'openai';
      return 'offline';
    }
    if (choice === 'openai') {
      if (openaiOk) return 'openai';
      if (geminiOk) return 'gemini';
      if (grokOk) return 'grok';
      return 'offline';
    }
    if (serverPrimary === 'grok') {
      if (grokOk) return 'grok';
      if (geminiOk) return 'gemini';
      return 'offline';
    }
    if (geminiOk) return 'gemini';
    if (grokOk) return 'grok';
    if (openaiOk) return 'openai';
    return 'offline';
  })();

  const isFallbackActive =
    (choice === 'gemini' && effectiveKey !== 'gemini' && effectiveKey !== 'offline') ||
    (choice === 'grok' && effectiveKey !== 'grok' && effectiveKey !== 'offline') ||
    (choice === 'openai' && effectiveKey !== 'openai' && effectiveKey !== 'offline');

  const dotClass =
    effectiveKey === 'offline'
      ? 'bg-weak'
      : isFallbackActive
      ? 'bg-spark'
      : 'bg-good animate-pulse';

  const shortLabel =
    effectiveKey === 'gemini'
      ? 'Gemini'
      : effectiveKey === 'grok'
      ? 'Grok'
      : effectiveKey === 'openai'
      ? 'OpenAI'
      : 'Offline';

  const desktopLabel =
    effectiveKey === 'gemini'
      ? `Gemini (${geminiModel})`
      : effectiveKey === 'grok'
      ? `Grok (${grokModel})`
      : effectiveKey === 'openai'
      ? `OpenAI (${openaiModel})`
      : telemetry || fastModels
      ? 'Offline Mode'
      : 'Detecting...';

  const statusBadge = (conn: string, ok: boolean) => {
    if (ok) {
      return (
        <span className="text-[9px] font-mono uppercase px-1.5 py-0.5 rounded-full bg-good/12 text-good border border-good/25">
          Ready
        </span>
      );
    }
    if (conn === 'FAILED' || conn === 'NO CREDITS') {
      return (
        <span className="text-[9px] font-mono uppercase px-1.5 py-0.5 rounded-full bg-weak/12 text-weak border border-weak/25">
          {conn === 'NO CREDITS' ? 'No Credits' : 'Failed'}
        </span>
      );
    }
    return (
      <span className="text-[9px] font-mono uppercase px-1.5 py-0.5 rounded-full bg-surface-muted text-ink-muted border border-border">
        Off
      </span>
    );
  };

  const serverDefaultLabel =
    serverPrimary === 'grok' ? 'Grok → Gemini' : serverPrimary === 'openai' ? 'OpenAI → Gemini' : 'Gemini → Grok';

  return (
    <Popover.Root open={open} onOpenChange={setOpen}>
      <Popover.Trigger asChild>
        <button
          type="button"
          aria-label="Switch AI model"
          className="flex items-center gap-1.5 sm:gap-2 px-2.5 sm:px-3 py-1.5 rounded-full bg-surface/75 border border-border hover:border-focus/45 text-[11px] font-medium text-ink-muted hover:text-ink transition-colors focus:outline-none focus:ring-2 focus:ring-focus/25"
        >
          {saving ? (
            <Loader2 size={11} className="animate-spin text-focus flex-shrink-0" />
          ) : (
            <span className={`h-1.5 w-1.5 rounded-full flex-shrink-0 ${dotClass}`} />
          )}
          <span className="sm:hidden font-mono">{shortLabel}</span>
          <span className="hidden sm:inline truncate max-w-[190px] font-mono">
            {desktopLabel}
          </span>
          <ChevronDown
            size={12}
            className={`text-ink-muted transition-transform duration-150 flex-shrink-0 ${
              open ? 'rotate-180' : ''
            }`}
          />
        </button>
      </Popover.Trigger>

      <Popover.Portal>
        <Popover.Content
          side="bottom"
          align="end"
          sideOffset={8}
          className="z-50 w-[290px] rounded-2xl border border-border glass-surface-strong shadow-xl p-1.5 text-ink focus:outline-none"
        >
          <div className="px-2.5 py-1.5 flex items-center justify-between border-b border-border/60 mb-1">
            <span className="text-[10px] font-mono uppercase tracking-[0.12em] text-ink-muted">
              AI Model Preference
            </span>
            <span className="text-[10px] text-ink-muted font-mono">
              Per-user
            </span>
          </div>

          <div className="space-y-1">
            {/* Google Gemini Option (Primary) */}
            <button
              type="button"
              onClick={() => void handleSelect('gemini')}
              disabled={saving}
              className={`w-full text-left px-2.5 py-2 rounded-xl transition-colors flex items-start gap-2.5 ${
                choice === 'gemini'
                  ? 'bg-focus/12 border border-focus/30'
                  : 'border border-transparent hover:bg-surface-muted/70'
              }`}
            >
              <div className="h-7 w-7 rounded-lg bg-indigo-400/12 border border-indigo-400/25 text-indigo-600 dark:text-indigo-300 flex items-center justify-center flex-shrink-0 mt-0.5">
                <Sparkles size={13} />
              </div>
              <div className="flex-1 min-w-0">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-xs font-semibold text-ink">Google Gemini</span>
                  <div className="flex items-center gap-1.5">
                    {statusBadge(geminiConn, geminiOk)}
                    {choice === 'gemini' && <Check size={13} className="text-focus" />}
                  </div>
                </div>
                <p className="text-[10px] font-mono text-ink-muted truncate">{geminiModel}</p>
                <p className="text-[10px] text-ink-muted mt-0.5">
                  {geminiOk
                    ? 'Primary — fast explanations, vision & PDFs'
                    : 'Unavailable — auto-falls back to Grok'}
                </p>
              </div>
            </button>

            {/* xAI Grok Option (Fallback) */}
            <button
              type="button"
              onClick={() => void handleSelect('grok')}
              disabled={saving}
              className={`w-full text-left px-2.5 py-2 rounded-xl transition-colors flex items-start gap-2.5 ${
                choice === 'grok'
                  ? 'bg-focus/12 border border-focus/30'
                  : 'border border-transparent hover:bg-surface-muted/70'
              }`}
            >
              <div className="h-7 w-7 rounded-lg bg-violet-500/12 border border-violet-500/25 text-violet-700 dark:text-violet-300 flex items-center justify-center flex-shrink-0 mt-0.5">
                <Zap size={13} />
              </div>
              <div className="flex-1 min-w-0">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-xs font-semibold text-ink">xAI Grok</span>
                  <div className="flex items-center gap-1.5">
                    {statusBadge(grokConn, grokOk)}
                    {choice === 'grok' && <Check size={13} className="text-focus" />}
                  </div>
                </div>
                <p className="text-[10px] font-mono text-ink-muted truncate">{grokModel}</p>
                <p className="text-[10px] text-ink-muted mt-0.5">
                  {grokOk
                    ? 'Fallback — reasoning, quizzes & coding'
                    : 'Add XAI_API_KEY / GROK_API_KEY in Settings'}
                </p>
              </div>
            </button>

            {/* Auto Option */}
            <button
              type="button"
              onClick={() => void handleSelect('auto')}
              disabled={saving}
              className={`w-full text-left px-2.5 py-2 rounded-xl transition-colors flex items-start gap-2.5 ${
                choice === 'auto'
                  ? 'bg-focus/12 border border-focus/30'
                  : 'border border-transparent hover:bg-surface-muted/70'
              }`}
            >
              <div className="h-7 w-7 rounded-lg bg-surface-muted border border-border text-ink-muted flex items-center justify-center flex-shrink-0 mt-0.5">
                <Cpu size={13} />
              </div>
              <div className="flex-1 min-w-0">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-xs font-semibold text-ink">Auto (Default)</span>
                  {choice === 'auto' && <Check size={13} className="text-focus" />}
                </div>
                <p className="text-[10px] text-ink-muted mt-0.5">
                  Follows server primary ({serverDefaultLabel}) with automatic failover
                </p>
              </div>
            </button>
          </div>

          {errorMsg && (
            <p className="mt-1.5 px-2.5 py-1.5 rounded-lg bg-weak/10 border border-weak/25 text-[10px] text-weak">
              {errorMsg}
            </p>
          )}

          <div className="mt-1.5 pt-1.5 border-t border-border/60">
            <button
              type="button"
              onClick={() => {
                setOpen(false);
                onOpenSettings();
              }}
              className="w-full px-2.5 py-1.5 rounded-lg hover:bg-surface-muted/70 text-[11px] font-medium text-ink-muted hover:text-ink flex items-center gap-2 transition-colors"
            >
              <Settings2 size={12} />
              <span>Manage API Keys &amp; Settings</span>
            </button>
          </div>
        </Popover.Content>
      </Popover.Portal>
    </Popover.Root>
  );
};
