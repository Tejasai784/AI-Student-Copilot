import React, { useState } from 'react';
import { X, LogIn, UserPlus, GraduationCap, AlertCircle, Loader2 } from 'lucide-react';
import { api } from '../../lib/api';

interface AuthModalProps {
  open: boolean;
  onClose: () => void;
  onAuthenticated: () => void;
}

export const AuthModal: React.FC<AuthModalProps> = ({ open, onClose, onAuthenticated }) => {
  const [mode, setMode] = useState<'login' | 'register'>('login');
  const [username, setUsername] = useState('');
  const [fullName, setFullName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  if (!open) return null;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg(null);

    const trimmedIdentifier = username.trim();
    if (mode === 'register' && trimmedIdentifier.length < 3) {
      setErrorMsg('Username must be at least 3 characters.');
      return;
    }
    if (mode === 'login' && !trimmedIdentifier) {
      setErrorMsg('Please enter your username or email.');
      return;
    }
    if (mode === 'register' && password.length < 6) {
      setErrorMsg('Password must be at least 6 characters.');
      return;
    }
    if (!password) {
      setErrorMsg('Please enter your password.');
      return;
    }

    try {
      setSubmitting(true);
      if (mode === 'register') {
        await api.registerAccount({
          username: trimmedIdentifier,
          password,
          full_name: fullName.trim() || trimmedIdentifier,
          email: email.trim().toLowerCase() || undefined,
        });
      }
      await api.loginAccount(trimmedIdentifier, password);
      onAuthenticated();
      onClose();
    } catch (err: any) {
      setErrorMsg(err?.message || 'Authentication failed.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-ink/50 backdrop-blur-sm p-4">
      <div className="w-full max-w-md rounded-2xl bg-surface border border-border shadow-2xl p-6 space-y-5">
        <div className="flex items-center justify-between border-b border-border pb-4">
          <div className="flex items-center gap-2.5">
            <div className="h-9 w-9 rounded-xl bg-focus/10 text-focus flex items-center justify-center">
              <GraduationCap size={20} />
            </div>
            <div>
              <h2 className="font-heading font-bold text-base text-ink">Student Copilot Account</h2>
              <p className="text-[11px] text-ink-muted">
                Each student gets an isolated database-saved workspace
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="p-1.5 rounded-lg text-ink-muted hover:text-ink hover:bg-surface-muted"
          >
            <X size={16} />
          </button>
        </div>

        {/* Mode tabs */}
        <div className="grid grid-cols-2 gap-1 p-1 rounded-xl bg-canvas border border-border text-xs">
          <button
            type="button"
            onClick={() => {
              setMode('login');
              setErrorMsg(null);
            }}
            className={`py-2 rounded-lg font-semibold flex items-center justify-center gap-1.5 transition-colors ${
              mode === 'login' ? 'bg-focus text-white' : 'text-ink-muted hover:text-ink'
            }`}
          >
            <LogIn size={13} />
            <span>Sign In</span>
          </button>
          <button
            type="button"
            onClick={() => {
              setMode('register');
              setErrorMsg(null);
            }}
            className={`py-2 rounded-lg font-semibold flex items-center justify-center gap-1.5 transition-colors ${
              mode === 'register' ? 'bg-focus text-white' : 'text-ink-muted hover:text-ink'
            }`}
          >
            <UserPlus size={13} />
            <span>Create Account</span>
          </button>
        </div>

        {errorMsg && (
          <div className="p-3 rounded-xl bg-weak-rose/10 border border-weak-rose/30 text-weak-rose text-xs flex items-start gap-2">
            <AlertCircle size={15} className="flex-shrink-0 mt-0.5" />
            <span>{errorMsg}</span>
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-3.5 text-xs">
          <div>
            <label className="block font-semibold text-ink mb-1">
              {mode === 'register' ? 'Username *' : 'Username or Email *'}
            </label>
            <input
              type="text"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              placeholder={
                mode === 'register'
                  ? 'e.g. Tejasai_10'
                  : 'e.g. Tejasai_10 or student@university.edu'
              }
              autoCapitalize="none"
              autoCorrect="off"
              spellCheck={false}
              autoComplete="username"
              className="w-full px-3 py-2 rounded-lg border border-border bg-canvas text-ink focus:outline-none focus:border-focus"
              required
            />
          </div>

          {mode === 'register' && (
            <>
              <div>
                <label className="block font-semibold text-ink mb-1">Full Name *</label>
                <input
                  type="text"
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  placeholder="e.g. Teja Sai"
                  autoComplete="name"
                  className="w-full px-3 py-2 rounded-lg border border-border bg-canvas text-ink focus:outline-none focus:border-focus"
                />
              </div>
              <div>
                <label className="block font-semibold text-ink mb-1">Email (Optional)</label>
                <input
                  type="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="student@university.edu"
                  autoCapitalize="none"
                  autoCorrect="off"
                  autoComplete="email"
                  className="w-full px-3 py-2 rounded-lg border border-border bg-canvas text-ink focus:outline-none focus:border-focus"
                />
              </div>
            </>
          )}

          <div>
            <label className="block font-semibold text-ink mb-1">Password *</label>
            <input
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="Minimum 6 characters"
              autoComplete={mode === 'register' ? 'new-password' : 'current-password'}
              className="w-full px-3 py-2 rounded-lg border border-border bg-canvas text-ink focus:outline-none focus:border-focus"
              required
            />
          </div>

          <button
            type="submit"
            disabled={submitting}
            className="w-full py-2.5 px-4 rounded-xl bg-focus text-white font-semibold hover:bg-focus-hover disabled:opacity-50 flex items-center justify-center gap-2 transition-colors"
          >
            {submitting ? (
              <>
                <Loader2 size={14} className="animate-spin" />
                <span>{mode === 'register' ? 'Creating Workspace...' : 'Signing In...'}</span>
              </>
            ) : (
              <span>{mode === 'register' ? 'Register & Open Workspace' : 'Sign In'}</span>
            )}
          </button>
        </form>
      </div>
    </div>
  );
};
