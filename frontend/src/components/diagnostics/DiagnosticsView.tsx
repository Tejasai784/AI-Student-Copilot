import React, { useState, useEffect } from 'react';
import {
  Server,
  Database,
  Layers,
  HardDrive,
  RefreshCw,
  Activity,
  Cpu,
  ShieldAlert,
  ShieldCheck,
  Users,
} from 'lucide-react';
import { api } from '../../lib/api';
import { AuthUser, SystemDiagnosticsData } from '../../types';
import {
  AnimatedNumber,
  BentoCard,
  PageHeader,
  StatusPill,
} from '../ui/Primitives';

const getDecimalPlaces = (val: number): number => {
  if (!Number.isFinite(val) || Number.isInteger(val)) return 0;
  const fraction = String(val).split('.')[1];
  return fraction ? Math.min(2, fraction.length) : 0;
};

export const DiagnosticsView: React.FC = () => {
  const [stats, setStats] = useState<SystemDiagnosticsData | null>(null);
  const [registeredUsers, setRegisteredUsers] = useState<AuthUser[]>([]);
  const [health, setHealth] = useState<any | null>(null);
  const [authError, setAuthError] = useState<string | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const loadDiagnostics = async () => {
    try {
      setLoading(true);
      setAuthError(null);
      setLoadError(null);
      const hData = await api.getHealthDiagnostics();
      setHealth(hData);
      try {
        const sData = await api.getSystemDiagnostics();
        setStats(sData);
        const userList = await api.listRegisteredUsers().catch(() => []);
        setRegisteredUsers(userList);
      } catch (err: any) {
        setStats(null);
        setRegisteredUsers([]);
        const msg = String(err?.message || '');
        if (/401|403|Authentication|Administrator|Unauthorized|Forbidden/i.test(msg)) {
          setAuthError('Administrator authentication is required to view detailed infrastructure diagnostics.');
        } else {
          setLoadError(msg || 'Could not load detailed system diagnostics.');
        }
      }
    } catch (err: any) {
      setLoadError(err?.message || 'Unable to reach health endpoint.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadDiagnostics();
  }, []);

  const isHealthy = health?.status === 'healthy';
  const dbConnected = !!health?.database_connected;

  return (
    <div className="flex-1 overflow-y-auto bg-canvas ambient-canvas p-5 md:p-8">
      <div className="max-w-5xl mx-auto space-y-6 md:space-y-8">
        {/* Header */}
        <PageHeader
          eyebrow="Infrastructure Telemetry"
          title="Developer Diagnostics & System Vitals"
          description="Real-time backend infrastructure telemetry, database connection health, and vector store indices."
          action={
            <button
              type="button"
              onClick={loadDiagnostics}
              disabled={loading}
              className="px-3.5 py-2 rounded-xl border border-border glass-surface hover:border-focus/40 text-ink transition-colors flex items-center gap-2 text-xs font-semibold focus:outline-none focus:ring-2 focus:ring-focus/25 disabled:opacity-50"
            >
              <RefreshCw size={14} className={loading ? 'animate-spin' : ''} />
              <span>Refresh Vitals</span>
            </button>
          }
        />

        {loading ? (
          <BentoCard interactive={false} className="p-16 text-center space-y-3">
            <RefreshCw size={20} className="mx-auto text-focus animate-spin" />
            <p className="text-xs text-ink-muted">Polling system vitals...</p>
          </BentoCard>
        ) : (
          <div className="space-y-6">
            {/* Hero Health Status Banner */}
            <BentoCard
              variant="hero"
              interactive={false}
              className="p-6 flex flex-col sm:flex-row sm:items-center justify-between gap-4"
            >
              <div
                className="pointer-events-none absolute -top-16 -right-12 h-48 w-48 rounded-full blur-3xl opacity-80"
                style={{ background: 'var(--ambient-cyan)' }}
              />
              <div
                className="pointer-events-none absolute -bottom-20 left-8 h-40 w-40 rounded-full blur-3xl opacity-60"
                style={{ background: 'var(--ambient-violet)' }}
              />

              <div className="relative flex items-center gap-3.5 min-w-0">
                <div
                  className={`h-11 w-11 rounded-xl border flex items-center justify-center flex-shrink-0 ${
                    isHealthy
                      ? 'bg-good/10 border-good/20 text-good'
                      : 'bg-weak/10 border-weak/20 text-weak'
                  }`}
                >
                  <Activity size={20} />
                </div>
                <div className="min-w-0">
                  <span className="font-heading font-bold text-base text-ink block">
                    System Status:{' '}
                    <span className="capitalize">{health?.status || 'Unknown'}</span>
                  </span>
                  <span className="text-xs text-ink-muted block truncate">
                    {health?.app_name || 'Autonomous Student Intelligence Platform'} • v
                    {health?.version || '2.0.0'}
                  </span>
                </div>
              </div>

              <div className="relative flex flex-wrap items-center gap-2 flex-shrink-0">
                <StatusPill tone={isHealthy ? 'good' : 'weak'} dot pulse={isHealthy}>
                  <span className="capitalize">{health?.status || 'Unknown'}</span>
                </StatusPill>
                <StatusPill
                  tone={dbConnected ? 'good' : 'weak'}
                  dot
                  className="font-mono uppercase"
                >
                  DB: {dbConnected ? 'CONNECTED' : 'DISCONNECTED'}
                </StatusPill>
              </div>
            </BentoCard>

            {/* Restricted Admin Notice */}
            {authError && (
              <BentoCard variant="subtle" interactive={false} className="p-6 flex items-start gap-3 border-spark/30 bg-spark/5">
                <ShieldAlert size={18} className="text-spark flex-shrink-0 mt-0.5" />
                <div className="space-y-1 text-xs">
                  <p className="font-heading font-semibold text-sm text-ink">Admin Access Required</p>
                  <p className="text-ink-muted">{authError}</p>
                </div>
              </BentoCard>
            )}

            {loadError && !authError && (
              <BentoCard variant="subtle" interactive={false} className="p-6 flex items-center justify-between gap-3 border-weak/30 bg-weak/5">
                <p className="text-xs text-weak">{loadError}</p>
                <button
                  type="button"
                  onClick={loadDiagnostics}
                  className="px-3 py-1.5 rounded-xl bg-weak/15 text-weak text-xs font-semibold hover:bg-weak/25 transition-colors"
                >
                  Retry
                </button>
              </BentoCard>
            )}

            {/* Metric Cards */}
            {stats && (
              <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
                <BentoCard delay={0.04} className="p-5 space-y-3 min-w-0">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-[10px] font-mono uppercase tracking-[0.12em] text-ink-muted font-medium">
                      Subjects
                    </span>
                    <div className="h-7 w-7 rounded-lg bg-surface-muted/80 border border-border/80 flex items-center justify-center text-ink-muted">
                      <Database size={14} />
                    </div>
                  </div>
                  <span className="font-heading font-bold text-3xl text-ink block leading-none tracking-tight">
                    <AnimatedNumber value={stats.subjects_count} decimals={0} />
                  </span>
                </BentoCard>

                <BentoCard delay={0.08} className="p-5 space-y-3 min-w-0">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-[10px] font-mono uppercase tracking-[0.12em] text-ink-muted font-medium">
                      Documents
                    </span>
                    <div className="h-7 w-7 rounded-lg bg-surface-muted/80 border border-border/80 flex items-center justify-center text-ink-muted">
                      <Layers size={14} />
                    </div>
                  </div>
                  <span className="font-heading font-bold text-3xl text-ink block leading-none tracking-tight">
                    <AnimatedNumber value={stats.documents_count} decimals={0} />
                  </span>
                </BentoCard>

                <BentoCard delay={0.12} className="p-5 space-y-3 min-w-0">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-[10px] font-mono uppercase tracking-[0.12em] text-ink-muted font-medium">
                      Vector Chunks
                    </span>
                    <div className="h-7 w-7 rounded-lg bg-focus/10 border border-focus/20 flex items-center justify-center text-focus">
                      <Cpu size={14} />
                    </div>
                  </div>
                  <span className="font-heading font-bold text-3xl text-focus block leading-none tracking-tight">
                    <AnimatedNumber value={stats.vector_store_count} decimals={0} />
                  </span>
                </BentoCard>

                <BentoCard delay={0.16} className="p-5 space-y-3 min-w-0">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-[10px] font-mono uppercase tracking-[0.12em] text-ink-muted font-medium">
                      Storage Size
                    </span>
                    <div className="h-7 w-7 rounded-lg bg-surface-muted/80 border border-border/80 flex items-center justify-center text-ink-muted">
                      <HardDrive size={14} />
                    </div>
                  </div>
                  <span className="font-heading font-bold text-3xl text-ink block leading-none tracking-tight">
                    <AnimatedNumber
                      value={Number(stats.upload_storage_mb) || 0}
                      decimals={getDecimalPlaces(Number(stats.upload_storage_mb) || 0)}
                      suffix=" MB"
                    />
                  </span>
                </BentoCard>
              </div>
            )}

            {/* Environment & Database Details */}
            {stats && (
              <BentoCard delay={0.2} interactive={false} className="p-6 space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div className="flex items-center gap-2.5">
                    <div className="h-8 w-8 rounded-lg bg-focus/10 border border-focus/20 text-focus flex items-center justify-center flex-shrink-0">
                      <Server size={16} />
                    </div>
                    <h3 className="font-heading font-bold text-sm text-ink">
                      Infrastructure Parameters
                    </h3>
                  </div>
                  <StatusPill tone="muted" className="font-mono uppercase text-[10px]">
                    Runtime Spec
                  </StatusPill>
                </div>

                <div className="glass-surface border rounded-2xl divide-y divide-border/60 overflow-hidden font-mono text-xs">
                  <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-1 sm:gap-4 px-4 py-3.5">
                    <span className="text-ink-muted">Database Engine:</span>
                    <span className="text-ink font-semibold break-words sm:text-right">
                      {stats.database_engine || 'SQLite 3 (WAL mode)'}
                    </span>
                  </div>
                  <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-1 sm:gap-4 px-4 py-3.5">
                    <span className="text-ink-muted">Database Path (Masked):</span>
                    <span className="text-focus break-all sm:text-right">
                      {stats.database_url_masked}
                    </span>
                  </div>
                  <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-1 sm:gap-4 px-4 py-3.5">
                    <span className="text-ink-muted">Vector Store Engine:</span>
                    <span className="text-ink font-semibold break-words sm:text-right">
                      {stats.vector_store_engine || 'Hybrid Dense Cosine + BM25 Index'}
                    </span>
                  </div>
                  <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-1 sm:gap-4 px-4 py-3.5">
                    <span className="text-ink-muted">Total DB Chunks Count:</span>
                    <span className="text-ink sm:text-right">{stats.document_chunks_count}</span>
                  </div>
                </div>
              </BentoCard>
            )}

            {/* Admin-Only Registered Accounts Directory */}
            {!authError && stats && (
              <BentoCard delay={0.24} interactive={false} className="p-6 space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div className="flex items-center gap-2.5">
                    <div className="h-8 w-8 rounded-lg bg-focus/10 border border-focus/20 text-focus flex items-center justify-center flex-shrink-0">
                      <Users size={16} />
                    </div>
                    <div>
                      <h3 className="font-heading font-bold text-sm text-ink">
                        Registered User Accounts Directory
                      </h3>
                      <p className="text-[11px] text-ink-muted">
                        Inspect active student and administrator accounts stored in the database
                      </p>
                    </div>
                  </div>
                  <StatusPill tone="muted" className="font-mono uppercase text-[10px]">
                    {registeredUsers.length} {registeredUsers.length === 1 ? 'Account' : 'Accounts'}
                  </StatusPill>
                </div>

                <div className="p-3.5 rounded-xl bg-focus/8 border border-focus/20 text-xs text-ink-muted flex items-start gap-2.5">
                  <ShieldCheck size={16} className="text-good flex-shrink-0 mt-0.5" />
                  <span>
                    <strong className="text-ink">Password Security Note:</strong> User passwords are
                    never stored or readable in plaintext. Every password is protected using
                    salted one-way PBKDF2-HMAC-SHA256 hashing before saving to the database.
                  </span>
                </div>

                <div className="glass-surface border rounded-2xl overflow-x-auto">
                  <table className="w-full text-left border-collapse text-xs">
                    <thead>
                      <tr className="border-b border-border/70 text-[10px] font-mono uppercase tracking-wider text-ink-muted bg-surface-muted/40">
                        <th className="py-3 px-4">ID</th>
                        <th className="py-3 px-4">Username</th>
                        <th className="py-3 px-4">Full Name</th>
                        <th className="py-3 px-4">Email</th>
                        <th className="py-3 px-4">Role</th>
                        <th className="py-3 px-4">Status</th>
                        <th className="py-3 px-4">Created</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-border/50">
                      {registeredUsers.length === 0 ? (
                        <tr>
                          <td colSpan={7} className="py-6 px-4 text-center text-ink-muted">
                            No user accounts found.
                          </td>
                        </tr>
                      ) : (
                        registeredUsers.map((account) => (
                          <tr key={account.id} className="hover:bg-surface-muted/30 transition-colors">
                            <td className="py-3 px-4 font-mono text-ink-muted">#{account.id}</td>
                            <td className="py-3 px-4 font-mono font-semibold text-focus">
                              @{account.username}
                            </td>
                            <td className="py-3 px-4 text-ink font-medium">
                              {account.full_name || '—'}
                            </td>
                            <td className="py-3 px-4 text-ink-muted">
                              {account.email || '—'}
                            </td>
                            <td className="py-3 px-4">
                              <span className="inline-flex px-2 py-0.5 rounded-full text-[10px] font-mono uppercase bg-surface-muted border border-border text-ink">
                                {account.role}
                              </span>
                            </td>
                            <td className="py-3 px-4">
                              <StatusPill
                                tone={account.is_active ? 'good' : 'weak'}
                                dot
                                className="text-[10px] py-0.5 px-2"
                              >
                                {account.is_active ? 'Active' : 'Inactive'}
                              </StatusPill>
                            </td>
                            <td className="py-3 px-4 font-mono text-ink-muted whitespace-nowrap">
                              {new Date(account.created_at).toLocaleDateString()}
                            </td>
                          </tr>
                        ))
                      )}
                    </tbody>
                  </table>
                </div>
              </BentoCard>
            )}
          </div>
        )}
      </div>
    </div>
  );
};
