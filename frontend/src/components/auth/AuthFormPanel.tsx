import React, { useState } from 'react';
import {
  LogIn,
  UserPlus,
  AlertCircle,
  Loader2,
  Eye,
  EyeOff,
  BookOpen,
  ShieldCheck,
} from 'lucide-react';
import { api } from '../../lib/api';

interface AuthFormPanelProps {
  onAuthenticated: () => void;
  defaultMode?: 'login' | 'register';
  onModeChange?: (mode: 'login' | 'register') => void;
  submitLoginLabel?: string;
  submitRegisterLabel?: string;
}

export const AuthFormPanel: React.FC<AuthFormPanelProps> = ({
  onAuthenticated,
  defaultMode = 'login',
  onModeChange,
  submitLoginLabel = 'Sign In to Workspace',
  submitRegisterLabel = 'Create Account & Continue',
}) => {
  const [mode, setMode] = useState<'login' | 'register'>(defaultMode);
  const [username, setUsername] = useState('');
  const [fullName, setFullName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);

  // Optional academic profile fields captured cleanly during Sign Up
  const [course, setCourse] = useState('');
  const [branch, setBranch] = useState('');
  const [year, setYear] = useState('');
  const [semester, setSemester] = useState('');

  const [submitting, setSubmitting] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const handleModeChange = (nextMode: 'login' | 'register') => {
    setMode(nextMode);
    setErrorMsg(null);
    onModeChange?.(nextMode);
  };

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
          course: course.trim() || undefined,
          branch: branch.trim() || undefined,
          year: year.trim() || undefined,
          semester: semester.trim() || undefined,
        });
      }
      await api.loginAccount(trimmedIdentifier, password);
      onAuthenticated();
    } catch (err: unknown) {
      const message =
        err instanceof Error ? err.message : 'Authentication failed. Please try again.';
      setErrorMsg(message);
    } finally {
      setSubmitting(false);
    }
  };

  const inputClass =
    'w-full px-3.5 py-2.5 rounded-xl border border-border bg-surface/90 text-ink text-sm placeholder:text-ink-muted/60 focus:outline-none focus:border-focus focus:ring-2 focus:ring-focus/20 transition-all';

  return (
    <div className="space-y-4">
      {/* Segmented Login / Sign Up Tabs */}
      <div
        role="tablist"
        aria-label="Authentication mode"
        className="grid grid-cols-2 gap-1 p-1 rounded-xl bg-surface-muted/80 border border-border text-xs"
      >
        <button
          type="button"
          role="tab"
          aria-selected={mode === 'login'}
          onClick={() => handleModeChange('login')}
          className={`py-2.5 rounded-lg font-semibold flex items-center justify-center gap-1.5 transition-all ${
            mode === 'login'
              ? 'bg-focus text-white shadow-sm'
              : 'text-ink-muted hover:text-ink'
          }`}
        >
          <LogIn size={14} />
          <span>Sign In</span>
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={mode === 'register'}
          onClick={() => handleModeChange('register')}
          className={`py-2.5 rounded-lg font-semibold flex items-center justify-center gap-1.5 transition-all ${
            mode === 'register'
              ? 'bg-focus text-white shadow-sm'
              : 'text-ink-muted hover:text-ink'
          }`}
        >
          <UserPlus size={14} />
          <span>Create Account</span>
        </button>
      </div>

      {errorMsg && (
        <div
          role="alert"
          className="p-3 rounded-xl bg-weak/10 border border-weak/30 text-weak text-xs flex items-start gap-2"
        >
          <AlertCircle size={15} className="flex-shrink-0 mt-0.5" />
          <span>{errorMsg}</span>
        </div>
      )}

      <form onSubmit={handleSubmit} className="space-y-3.5 text-xs">
        <div>
          <label htmlFor="auth-username" className="block font-semibold text-ink mb-1.5">
            {mode === 'register' ? 'Username *' : 'Username or Email *'}
          </label>
          <input
            id="auth-username"
            type="text"
            value={username}
            onChange={(e) => setUsername(e.target.value)}
            placeholder={
              mode === 'register'
                ? 'e.g. alex_dev'
                : 'e.g. alex_dev or student@university.edu'
            }
            autoCapitalize="none"
            autoCorrect="off"
            spellCheck={false}
            autoComplete="username"
            className={inputClass}
            required
          />
        </div>

        {mode === 'register' && (
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label htmlFor="auth-fullname" className="block font-semibold text-ink mb-1.5">
                Full Name *
              </label>
              <input
                id="auth-fullname"
                type="text"
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                placeholder="e.g. Alex Kumar"
                autoComplete="name"
                className={inputClass}
                required
              />
            </div>
            <div>
              <label htmlFor="auth-email" className="block font-semibold text-ink mb-1.5">
                Email (Optional)
              </label>
              <input
                id="auth-email"
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="student@university.edu"
                autoCapitalize="none"
                autoCorrect="off"
                autoComplete="email"
                className={inputClass}
              />
            </div>
          </div>
        )}

        <div>
          <label htmlFor="auth-password" className="block font-semibold text-ink mb-1.5">
            Password *
          </label>
          <div className="relative">
            <input
              id="auth-password"
              type={showPassword ? 'text' : 'password'}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="Minimum 6 characters"
              minLength={mode === 'register' ? 6 : undefined}
              autoComplete={mode === 'register' ? 'new-password' : 'current-password'}
              className={`${inputClass} pr-10`}
              required
            />
            <button
              type="button"
              onClick={() => setShowPassword((prev) => !prev)}
              aria-label={showPassword ? 'Hide password' : 'Show password'}
              className="absolute right-2.5 top-1/2 -translate-y-1/2 p-1.5 rounded-lg text-ink-muted hover:text-ink hover:bg-surface-muted transition-colors"
            >
              {showPassword ? <EyeOff size={15} /> : <Eye size={15} />}
            </button>
          </div>
        </div>

        {mode === 'register' && (
          <div className="pt-2 border-t border-border/70 space-y-2.5">
            <div className="flex items-center gap-1.5 text-[11px] font-semibold text-ink-muted">
              <BookOpen size={13} className="text-focus" />
              <span>Academic Details (shown on your Dashboard)</span>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
              <div>
                <label htmlFor="auth-course" className="block text-[11px] font-medium text-ink-muted mb-1">
                  Course / Program
                </label>
                <input
                  id="auth-course"
                  type="text"
                  value={course}
                  onChange={(e) => setCourse(e.target.value)}
                  placeholder="B.Tech / Undergraduate"
                  className={inputClass}
                />
              </div>
              <div>
                <label htmlFor="auth-branch" className="block text-[11px] font-medium text-ink-muted mb-1">
                  Branch / Major
                </label>
                <input
                  id="auth-branch"
                  type="text"
                  value={branch}
                  onChange={(e) => setBranch(e.target.value)}
                  placeholder="Computer Science"
                  className={inputClass}
                />
              </div>
              <div>
                <label htmlFor="auth-year" className="block text-[11px] font-medium text-ink-muted mb-1">
                  Academic Year
                </label>
                <input
                  id="auth-year"
                  type="text"
                  value={year}
                  onChange={(e) => setYear(e.target.value)}
                  placeholder="e.g. 2nd Year"
                  className={inputClass}
                />
              </div>
              <div>
                <label htmlFor="auth-semester" className="block text-[11px] font-medium text-ink-muted mb-1">
                  Semester
                </label>
                <input
                  id="auth-semester"
                  type="text"
                  value={semester}
                  onChange={(e) => setSemester(e.target.value)}
                  placeholder="e.g. 4th Semester"
                  className={inputClass}
                />
              </div>
            </div>
          </div>
        )}

        <button
          type="submit"
          disabled={submitting}
          className="w-full py-3 px-4 rounded-xl bg-focus text-white text-sm font-semibold hover:bg-focus-hover disabled:opacity-50 flex items-center justify-center gap-2 shadow-sm transition-all focus:outline-none focus:ring-2 focus:ring-focus/40"
        >
          {submitting ? (
            <>
              <Loader2 size={15} className="animate-spin" />
              <span>{mode === 'register' ? 'Creating Workspace...' : 'Signing In...'}</span>
            </>
          ) : (
            <span>{mode === 'register' ? submitRegisterLabel : submitLoginLabel}</span>
          )}
        </button>

        <div className="flex items-center justify-center gap-1.5 pt-1 text-[11px] text-ink-muted">
          <ShieldCheck size={13} className="text-good flex-shrink-0" />
          <span>Passwords are stored as salted one-way PBKDF2-SHA256 hashes.</span>
        </div>
      </form>
    </div>
  );
};
