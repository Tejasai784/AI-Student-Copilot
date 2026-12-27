import React, { forwardRef, useEffect, useImperativeHandle, useRef } from 'react';
import { Terminal } from '@xterm/xterm';
import { FitAddon } from '@xterm/addon-fit';
import '@xterm/xterm/css/xterm.css';

export interface XtermHandle {
  clear: () => void;
  write: (text: string) => void;
  writeln: (text: string) => void;
  focus: () => void;
  resetBuffer: () => void;
}

interface XtermOutputProps {
  darkMode: boolean;
  interactive: boolean;
  onSubmitLine?: (line: string) => void;
  onCancel?: () => void;
  onReady?: () => void;
}

/**
 * Interactive Xterm.js terminal panel supporting live bidirectional stdin/stdout,
 * Programiz-style prompt input, ANSI colors, Backspace editing, paste, and Ctrl+C cancel.
 */
export const XtermOutput = forwardRef<XtermHandle, XtermOutputProps>(
  ({ darkMode, interactive, onSubmitLine, onCancel, onReady }, ref) => {
    const containerRef = useRef<HTMLDivElement>(null);
    const termRef = useRef<Terminal | null>(null);
    const fitRef = useRef<FitAddon | null>(null);
    const interactiveRef = useRef<boolean>(interactive);
    const lineBufRef = useRef<string>('');
    const onSubmitRef = useRef(onSubmitLine);
    const onCancelRef = useRef(onCancel);
    const onReadyRef = useRef(onReady);

    interactiveRef.current = interactive;
    onSubmitRef.current = onSubmitLine;
    onCancelRef.current = onCancel;
    onReadyRef.current = onReady;

    useImperativeHandle(ref, () => ({
      clear: () => {
        lineBufRef.current = '';
        const term = termRef.current;
        if (!term) return;
        term.reset();
        try {
          fitRef.current?.fit();
        } catch {
          // ignore unmeasured
        }
      },
      write: (text: string) => {
        const term = termRef.current;
        if (!term || !text) return;
        term.write(text.replace(/\r?\n/g, '\r\n'));
      },
      writeln: (text: string) => {
        const term = termRef.current;
        if (!term) return;
        term.writeln(text);
      },
      focus: () => {
        termRef.current?.focus();
      },
      resetBuffer: () => {
        lineBufRef.current = '';
      },
    }));

    useEffect(() => {
      const el = containerRef.current;
      if (!el) return;

      const term = new Terminal({
        fontFamily: '"JetBrains Mono", Menlo, Monaco, "Courier New", monospace',
        fontSize: 13,
        lineHeight: 1.45,
        convertEol: true,
        disableStdin: false,
        cursorBlink: interactiveRef.current,
        cursorStyle: 'block',
        scrollback: 2000,
        theme: darkMode
          ? {
              background: '#120f24',
              foreground: '#ede9fe',
              cursor: '#a78bfa',
              selectionBackground: 'rgba(155, 126, 222, 0.35)',
              red: '#f87171',
              green: '#34d399',
              yellow: '#fbbf24',
              cyan: '#a78bfa',
            }
          : {
              background: '#1a162b',
              foreground: '#f3f0fa',
              cursor: '#c4b5fd',
              selectionBackground: 'rgba(124, 92, 191, 0.35)',
              red: '#fca5a5',
              green: '#6ee7b7',
              yellow: '#fcd34d',
              cyan: '#c4b5fd',
            },
      });

      const fitAddon = new FitAddon();
      term.loadAddon(fitAddon);
      term.open(el);

      const safeFit = () => {
        try {
          fitAddon.fit();
        } catch {
          // container hidden or unmeasured
        }
      };
      safeFit();

      const dataDisp = term.onData((data) => {
        if (!interactiveRef.current) return;

        for (let i = 0; i < data.length; i++) {
          const ch = data[i];
          if (ch === '\r') {
            term.write('\r\n');
            const submitted = lineBufRef.current;
            lineBufRef.current = '';
            onSubmitRef.current?.(submitted);
          } else if (ch === '\n') {
            // Skip LF following CR in CRLF paste
            if (i > 0 && data[i - 1] === '\r') continue;
            term.write('\r\n');
            const submitted = lineBufRef.current;
            lineBufRef.current = '';
            onSubmitRef.current?.(submitted);
          } else if (ch === '\x7f' || ch === '\b') {
            if (lineBufRef.current.length > 0) {
              lineBufRef.current = lineBufRef.current.slice(0, -1);
              term.write('\b \b');
            }
          } else if (ch === '\x03') {
            term.write('^C\r\n');
            lineBufRef.current = '';
            onCancelRef.current?.();
          } else if (ch === '\x1b') {
            // Ignore ANSI escape sequences (arrow keys, etc.)
            break;
          } else if (ch >= ' ' || ch === '\t') {
            lineBufRef.current += ch;
            term.write(`\x1b[97m${ch}\x1b[0m`);
          }
        }
      });

      const observer = new ResizeObserver(safeFit);
      observer.observe(el);

      termRef.current = term;
      fitRef.current = fitAddon;

      term.writeln('\x1b[36mASIP Code IDE Terminal ready.\x1b[0m');
      term.writeln('Click \x1b[1mRun\x1b[0m (or press Ctrl+Enter) — interactive input works right here.');
      onReadyRef.current?.();

      return () => {
        dataDisp.dispose();
        observer.disconnect();
        term.dispose();
        termRef.current = null;
        fitRef.current = null;
      };
    }, []);

    useEffect(() => {
      const term = termRef.current;
      if (!term) return;
      term.options.cursorBlink = interactive;
      if (interactive) {
        term.focus();
      }
    }, [interactive]);

    useEffect(() => {
      const term = termRef.current;
      if (!term) return;
      term.options.theme = darkMode
        ? {
            background: '#120f24',
            foreground: '#ede9fe',
            cursor: '#a78bfa',
            selectionBackground: 'rgba(155, 126, 222, 0.35)',
            red: '#f87171',
            green: '#34d399',
            yellow: '#fbbf24',
            cyan: '#a78bfa',
          }
        : {
            background: '#1a162b',
            foreground: '#f3f0fa',
            cursor: '#c4b5fd',
            selectionBackground: 'rgba(124, 92, 191, 0.35)',
            red: '#fca5a5',
            green: '#6ee7b7',
            yellow: '#fcd34d',
            cyan: '#c4b5fd',
          };
    }, [darkMode]);

    return (
      <div
        ref={containerRef}
        onClick={() => termRef.current?.focus()}
        data-testid="xterm-terminal-container"
        className={`h-full w-full min-h-[180px] rounded-xl overflow-hidden px-2 py-2 bg-[#1a162b] dark:bg-[#120f24] border cursor-text transition-colors ${
          interactive ? 'border-focus ring-2 ring-focus/25' : 'border-border/80'
        }`}
      />
    );
  }
);

XtermOutput.displayName = 'XtermOutput';
