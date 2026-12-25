import React, { useEffect } from 'react';
import { X, GraduationCap } from 'lucide-react';
import { AuthFormPanel } from './AuthFormPanel';

interface AuthModalProps {
  open: boolean;
  onClose: () => void;
  onAuthenticated: () => void;
}

export const AuthModal: React.FC<AuthModalProps> = ({ open, onClose, onAuthenticated }) => {
  useEffect(() => {
    if (!open) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        onClose();
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [open, onClose]);

  if (!open) return null;

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label="Switch Student Account"
      className="fixed inset-0 z-50 flex items-center justify-center bg-ink/50 backdrop-blur-sm p-4 overflow-y-auto"
    >
      <div className="w-full max-w-md rounded-2xl bg-surface border border-border shadow-2xl p-6 space-y-5 my-auto">
        <div className="flex items-center justify-between border-b border-border pb-4">
          <div className="flex items-center gap-2.5">
            <div className="h-9 w-9 rounded-xl bg-focus/10 text-focus flex items-center justify-center">
              <GraduationCap size={20} />
            </div>
            <div>
              <h2 className="font-heading font-bold text-base text-ink">
                Switch Student Account
              </h2>
              <p className="text-[11px] text-ink-muted">
                Each student gets an isolated database-saved workspace
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close modal"
            className="p-1.5 rounded-lg text-ink-muted hover:text-ink hover:bg-surface-muted transition-colors"
          >
            <X size={16} />
          </button>
        </div>

        <AuthFormPanel
          onAuthenticated={() => {
            onAuthenticated();
            onClose();
          }}
        />
      </div>
    </div>
  );
};
