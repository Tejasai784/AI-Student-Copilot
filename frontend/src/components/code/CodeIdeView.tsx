import React, { useEffect, useMemo, useRef, useState } from 'react';
import Editor, { OnMount } from '@monaco-editor/react';
import {
  AlertCircle,
  Check,
  CheckCircle2,
  Code2,
  Copy,
  Download,
  Eye,
  FilePlus2,
  FlaskConical,
  FolderOpen,
  Gamepad2,
  Keyboard,
  Loader2,
  Maximize2,
  Minimize2,
  Play,
  Plus,
  RefreshCw,
  RotateCcw,
  Save,
  Square,
  Terminal as TerminalIcon,
  Trash2,
  X,
  XCircle,
} from 'lucide-react';
import { useTheme } from '../../context/ThemeContext';
import { api } from '../../lib/api';
import {
  CodeExecuteResponse,
  CodeLanguageSpec,
  CodeProgramItem,
  CodeStdinPromptItem,
  CodeTestCaseItem,
  CodeTestRunResponse,
} from '../../types';
import { XtermHandle, XtermOutput } from './XtermOutput';

type RightTab = 'terminal' | 'input' | 'tests' | 'preview';
type InputMode = 'interactive' | 'batch';

type PromptSessionState =
  | {
      kind: 'ws';
      ws: WebSocket;
      startedAt: number;
      engineUsed: string;
      stdoutAcc: string;
      stderrAcc: string;
      fellBack: boolean;
    }
  | {
      kind: 'py_step';
      inputs: string[];
      transcript: string;
      engineUsed: string;
      startedAt: number;
    }
  | {
      kind: 'remote_prompt';
      prompts: CodeStdinPromptItem[];
      currentIdx: number;
      inputs: string[];
      dynamicMultiline: boolean;
      printedPrefixes: string[];
    };

const FALLBACK_LANGUAGES: CodeLanguageSpec[] = [
  {
    id: 'python',
    label: 'Python',
    version_label: 'Python 3.13',
    monaco_language: 'python',
    extension: 'py',
    mode: 'execute',
    starter_code: "print('Hello from Python!')\n",
    default_stdin: '',
    sample_test_cases: [],
  },
];

const PREVIEW_RUNTIME_BRIDGE = `<script>(function(){
  function makeMemoryStorage(){
    var d=Object.create(null);
    return {
      getItem:function(k){k=String(k);return Object.prototype.hasOwnProperty.call(d,k)?d[k]:null;},
      setItem:function(k,v){d[String(k)]=String(v);},
      removeItem:function(k){delete d[String(k)];},
      clear:function(){d=Object.create(null);},
      key:function(i){var keys=Object.keys(d);return i>=0&&i<keys.length?keys[i]:null;},
      get length(){return Object.keys(d).length;}
    };
  }
  ['localStorage','sessionStorage'].forEach(function(name){
    try{var s=window[name];var t='__asip_test__';s.setItem(t,'1');s.removeItem(t);}
    catch(_e){
      try{Object.defineProperty(window,name,{value:makeMemoryStorage(),configurable:true});}catch(_e2){}
    }
  });
  function emitErr(msg){
    try{window.parent&&window.parent.postMessage({__asipPreviewError:true,message:String(msg||'Runtime error')},'*');}catch(_e){}
  }
  window.addEventListener('error',function(ev){
    emitErr((ev.message||'Script error')+(ev.lineno?' (line '+ev.lineno+')':''));
  });
  window.addEventListener('unhandledrejection',function(ev){
    var r=ev.reason;
    emitErr('Unhandled promise rejection: '+(r&&r.message?r.message:String(r)));
  });
  var origErr=console.error;
  console.error=function(){
    try{emitErr(Array.prototype.slice.call(arguments).map(function(a){return a&&a.message?a.message:String(a);}).join(' '));}catch(_e){}
    if(origErr)return origErr.apply(console,arguments);
  };
  document.addEventListener('pointerdown',function(){try{window.focus();}catch(_e){}},true);
})();</script>`;

function buildPreviewDocument(rawHtml: string, cssModeCode?: string): string {
  const source =
    cssModeCode !== undefined
      ? `<!DOCTYPE html><html><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1.0"><style>${cssModeCode}</style></head><body>${rawHtml || ''}</body></html>`
      : rawHtml || '';

  if (!source.trim()) {
    return `<!DOCTYPE html><html><head><meta charset="UTF-8">${PREVIEW_RUNTIME_BRIDGE}</head><body style="font-family:system-ui,sans-serif;padding:24px;color:#64748b">Write HTML in the editor and click <strong>Preview</strong>.</body></html>`;
  }

  if (/<head[\s>]/i.test(source)) {
    return source.replace(/<head([^>]*)>/i, `<head$1>${PREVIEW_RUNTIME_BRIDGE}`);
  }
  if (/<html[\s>]/i.test(source)) {
    return source.replace(/<html([^>]*)>/i, `<html$1><head><meta charset="UTF-8">${PREVIEW_RUNTIME_BRIDGE}</head>`);
  }
  return `<!DOCTYPE html><html lang="en"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1.0">${PREVIEW_RUNTIME_BRIDGE}</head><body>${source}</body></html>`;
}

function stripMatchingPrefixes(stdout: string, prefixes: string[]): string {
  let out = (stdout || '').replace(/\r\n/g, '\n');
  for (const p of prefixes) {
    if (!p) continue;
    const normP = p.replace(/\r\n/g, '\n');
    if (out.startsWith(normP)) {
      out = out.slice(normP.length);
    } else if (out.startsWith(normP.trimEnd())) {
      out = out.slice(normP.trimEnd().length).replace(/^ ?/, '');
    }
  }
  return out;
}

export const CodeIdeView: React.FC = () => {
  const { theme } = useTheme();
  const isDark = theme === 'dark';

  const [languages, setLanguages] = useState<CodeLanguageSpec[]>(FALLBACK_LANGUAGES);
  const [selectedLangId, setSelectedLangId] = useState<string>('python');
  const [title, setTitle] = useState<string>('Untitled Program');
  const [code, setCode] = useState<string>('');
  const [stdin, setStdin] = useState<string>('');
  const [inputMode, setInputMode] = useState<InputMode>('interactive');
  const [companionHtml, setCompanionHtml] = useState<string>('');
  const [cssEditorTab, setCssEditorTab] = useState<'css' | 'html'>('css');
  const [fontSize, setFontSize] = useState<number>(14);

  const [testCases, setTestCases] = useState<CodeTestCaseItem[]>([]);
  const [savedPrograms, setSavedPrograms] = useState<CodeProgramItem[]>([]);
  const [activeProgramId, setActiveProgramId] = useState<number | null>(null);
  const [savedDrawerOpen, setSavedDrawerOpen] = useState<boolean>(false);
  const [programFilterLang, setProgramFilterLang] = useState<string>('');

  const [rightTab, setRightTab] = useState<RightTab>('terminal');
  const [running, setRunning] = useState<boolean>(false);
  const [awaitingInput, setAwaitingInput] = useState<boolean>(false);
  const [runningTests, setRunningTests] = useState<boolean>(false);
  const [saving, setSaving] = useState<boolean>(false);
  const [loadingInit, setLoadingInit] = useState<boolean>(true);

  const [lastResult, setLastResult] = useState<CodeExecuteResponse | null>(null);
  const [testReport, setTestReport] = useState<CodeTestRunResponse | null>(null);
  const [previewDoc, setPreviewDoc] = useState<string>('');
  const [previewNonce, setPreviewNonce] = useState<number>(0);
  const [previewErrors, setPreviewErrors] = useState<string[]>([]);
  const [previewExpanded, setPreviewExpanded] = useState<boolean>(false);
  const [copiedCode, setCopiedCode] = useState<boolean>(false);
  const [copiedOut, setCopiedOut] = useState<boolean>(false);
  const [toast, setToast] = useState<{ kind: 'ok' | 'err'; text: string } | null>(null);

  const termRef = useRef<XtermHandle | null>(null);
  const previewIframeRef = useRef<HTMLIFrameElement | null>(null);
  const sessionRef = useRef<PromptSessionState | null>(null);
  const lastTranscriptRef = useRef<string>('');
  const runRef = useRef<() => void>(() => {});
  const saveRef = useRef<() => void>(() => {});

  const currentLang = useMemo(
    () => languages.find((l) => l.id === selectedLangId) || languages[0],
    [languages, selectedLangId]
  );
  const isPreviewMode = currentLang.mode === 'preview';
  const isSql = selectedLangId === 'sql';

  const notify = (kind: 'ok' | 'err', text: string) => {
    setToast({ kind, text });
    window.setTimeout(() => {
      setToast((prev) => (prev?.text === text ? null : prev));
    }, 3200);
  };

  const stopActiveSession = (emitMsg = false) => {
    const sess = sessionRef.current;
    sessionRef.current = null;
    if (sess && sess.kind === 'ws') {
      try {
        if (sess.ws.readyState === WebSocket.OPEN) {
          sess.ws.send(JSON.stringify({ type: 'stop' }));
        }
        sess.ws.close();
      } catch {
        // ignore close error
      }
    }
    if (emitMsg) {
      termRef.current?.writeln('\r\n\x1b[33m[Execution stopped]\x1b[0m');
    }
    setAwaitingInput(false);
    setRunning(false);
  };

  const writeBatchResultToTerminal = (res: CodeExecuteResponse, printedPrefixes: string[] = []) => {
    const term = termRef.current;
    if (!term) return;

    const statusColor = res.ok
      ? '\x1b[32m'
      : res.status === 'Time Limit Exceeded'
      ? '\x1b[33m'
      : '\x1b[31m';

    if (printedPrefixes.length === 0) {
      term.clear();
      term.writeln(
        `${statusColor}\x1b[1m[${res.status}]\x1b[0m \x1b[90m· ${res.engine_used} · ${res.time_ms} ms${
          res.memory_kb ? ` · ${Math.round(res.memory_kb)} KB` : ''
        }\x1b[0m`
      );
      term.writeln('\x1b[90m' + '─'.repeat(56) + '\x1b[0m');
    } else {
      term.writeln('\x1b[90m' + '─'.repeat(40) + '\x1b[0m');
    }

    if (res.compile_output && res.compile_output.trim()) {
      term.writeln('\x1b[31m\x1b[1mCompiler Output:\x1b[0m');
      res.compile_output.replace(/\r\n/g, '\n').split('\n').forEach((ln) => {
        term.writeln(`\x1b[31m${ln}\x1b[0m`);
      });
    }

    const displayOut =
      printedPrefixes.length > 0 ? stripMatchingPrefixes(res.stdout || '', printedPrefixes) : res.stdout || '';

    if (displayOut) {
      displayOut.replace(/\r\n/g, '\n').replace(/\n$/, '').split('\n').forEach((ln) => {
        term.writeln(ln);
      });
    } else if (!res.stderr && !res.compile_output && res.ok && printedPrefixes.length === 0) {
      term.writeln('\x1b[90m(Program finished with no stdout output)\x1b[0m');
    }

    if (res.stderr && res.stderr.trim()) {
      term.writeln('');
      term.writeln('\x1b[31m\x1b[1mStderr / Error:\x1b[0m');
      res.stderr.replace(/\r\n/g, '\n').split('\n').forEach((ln) => {
        term.writeln(`\x1b[31m${ln}\x1b[0m`);
      });
    }

    term.writeln('');
    term.writeln(
      `${statusColor}[${res.status}]\x1b[0m \x1b[90m· ${res.engine_used} · ${res.time_ms} ms · exit code ${res.exit_code}\x1b[0m`
    );

    lastTranscriptRef.current = [res.compile_output, res.stdout, res.stderr].filter(Boolean).join('\n');
  };

  const applyLanguageDefaults = (spec: CodeLanguageSpec) => {
    stopActiveSession(false);
    setSelectedLangId(spec.id);
    setCode(spec.starter_code);
    // Keep Batch Input pre-filled only for convenience; Interactive mode always asks live in Terminal.
    setStdin(spec.id === 'sql' ? '' : '');
    setCompanionHtml(spec.companion_html || '');
    setTestCases(spec.sample_test_cases.map((tc) => ({ ...tc })));
    setCssEditorTab('css');
    setTestReport(null);
    setLastResult(null);
    setActiveProgramId(null);
    setTitle(`${spec.label} Playground`);
    lastTranscriptRef.current = '';

    if (spec.mode === 'preview') {
      setRightTab('preview');
      setPreviewErrors([]);
      setPreviewDoc(
        spec.id === 'css'
          ? buildPreviewDocument(spec.companion_html || '', spec.starter_code)
          : buildPreviewDocument(spec.starter_code)
      );
      setPreviewNonce((n) => n + 1);
    } else {
      setRightTab('terminal');
      window.setTimeout(() => {
        termRef.current?.clear();
        termRef.current?.writeln(`\x1b[36m${spec.label} (${spec.version_label}) ready.\x1b[0m`);
        if (spec.id === 'sql') {
          termRef.current?.writeln('Click \x1b[1mRun\x1b[0m to execute your query in SQLite In-Memory.');
        } else {
          termRef.current?.writeln(
            'Click \x1b[1mRun\x1b[0m — when your code requests input, type directly here and press Enter.'
          );
        }
      }, 20);
    }
  };

  const refreshSavedPrograms = async () => {
    try {
      const list = await api.getCodePrograms();
      setSavedPrograms(list);
    } catch {
      // silent fallback
    }
  };

  useEffect(() => {
    let active = true;
    Promise.all([
      api.getCodeLanguages().catch(() => FALLBACK_LANGUAGES),
      api.getCodePrograms().catch(() => []),
    ]).then(([langs, programs]) => {
      if (!active) return;
      const list = langs.length > 0 ? langs : FALLBACK_LANGUAGES;
      setLanguages(list);
      setSavedPrograms(programs);
      const defaultSpec = list.find((l) => l.id === 'python') || list[0];
      applyLanguageDefaults(defaultSpec);
      setLoadingInit(false);
    });
    return () => {
      active = false;
      stopActiveSession(false);
    };
  }, []);

  useEffect(() => {
    const onMsg = (event: MessageEvent) => {
      if (!previewIframeRef.current || event.source !== previewIframeRef.current.contentWindow) return;
      if (event.data && event.data.__asipPreviewError === true) {
        const msg = String(event.data.message || 'Runtime error');
        setPreviewErrors((prev) => (prev[prev.length - 1] === msg ? prev : [...prev.slice(-4), msg]));
      }
    };
    window.addEventListener('message', onMsg);
    return () => window.removeEventListener('message', onMsg);
  }, []);

  useEffect(() => {
    if (!isPreviewMode) return;
    const timer = window.setTimeout(() => {
      setPreviewErrors([]);
      if (selectedLangId === 'css') {
        setPreviewDoc(buildPreviewDocument(companionHtml, code));
      } else {
        setPreviewDoc(buildPreviewDocument(code));
      }
    }, 260);
    return () => window.clearTimeout(timer);
  }, [code, companionHtml, selectedLangId, isPreviewMode]);

  const handleLanguageChange = (nextLangId: string) => {
    const spec = languages.find((l) => l.id === nextLangId);
    if (!spec) return;
    applyLanguageDefaults(spec);
  };

  const executeRemoteBatch = async (stdinValue: string, printedPrefixes: string[] = []) => {
    try {
      const res = await api.executeCode({
        language: selectedLangId,
        code,
        stdin: stdinValue,
      });
      setLastResult(res);
      writeBatchResultToTerminal(res, printedPrefixes);
    } catch (err: any) {
      const msg = err?.message || 'Execution failed.';
      termRef.current?.writeln(`\x1b[31m\x1b[1m[Error]\x1b[0m ${msg}`);
    } finally {
      sessionRef.current = null;
      setAwaitingInput(false);
      setRunning(false);
    }
  };

  const runRemotePythonStep = async (inputs: string[], isFirst: boolean) => {
    try {
      const step = await api.runCodeInteractiveStep({
        language: 'python',
        code,
        inputs,
      });
      if (isFirst) {
        termRef.current?.clear();
        termRef.current?.writeln(`\x1b[90mInteractive · ${step.engine_used}\x1b[0m`);
        termRef.current?.writeln('\x1b[90m' + '─'.repeat(56) + '\x1b[0m');
      }
      if (step.stdout) {
        termRef.current?.write(step.stdout);
      }
      if (step.waiting_for_input) {
        if (step.prompt) {
          termRef.current?.write(step.prompt);
        } else {
          termRef.current?.write('\x1b[90m> \x1b[0m');
        }
        sessionRef.current = {
          kind: 'py_step',
          inputs,
          transcript: lastTranscriptRef.current + step.stdout + step.prompt,
          engineUsed: step.engine_used,
          startedAt: Date.now(),
        };
        setAwaitingInput(true);
        window.setTimeout(() => termRef.current?.focus(), 20);
        return;
      }

      if (step.compile_output && step.compile_output.trim()) {
        termRef.current?.writeln(`\x1b[31m${step.compile_output}\x1b[0m`);
      }
      if (step.stderr && step.stderr.trim()) {
        termRef.current?.writeln(`\x1b[31m${step.stderr}\x1b[0m`);
      }
      const statusColor = step.ok ? '\x1b[32m' : '\x1b[31m';
      termRef.current?.writeln('');
      termRef.current?.writeln(
        `${statusColor}[${step.status}]\x1b[0m \x1b[90m· ${step.engine_used} · ${step.time_ms} ms · exit code ${step.exit_code}\x1b[0m`
      );
      setLastResult({
        ok: step.ok,
        language: 'python',
        engine_used: step.engine_used,
        status: step.status,
        stdout: step.stdout,
        stderr: step.stderr,
        compile_output: step.compile_output,
        exit_code: step.exit_code,
        time_ms: step.time_ms,
        is_preview: false,
      });
      sessionRef.current = null;
      setAwaitingInput(false);
      setRunning(false);
    } catch (err: any) {
      termRef.current?.writeln(`\x1b[31m[Error] ${err?.message || 'Interactive run failed.'}\x1b[0m`);
      sessionRef.current = null;
      setAwaitingInput(false);
      setRunning(false);
    }
  };

  const startRemoteInteractiveFlow = async () => {
    termRef.current?.clear();
    termRef.current?.writeln(`\x1b[36mPreparing ${currentLang.label} (${currentLang.version_label})...\x1b[0m`);
    try {
      const analysis = await api.analyzeCodeStdin({ language: selectedLangId, code });
      if (!analysis.needs_stdin) {
        await executeRemoteBatch('');
        return;
      }

      if (selectedLangId === 'python' && analysis.supports_remote_step) {
        await runRemotePythonStep([], true);
        return;
      }

      // Universal interactive prompt-and-type for C, C++, Java, Rust, Go, PHP, remote JS
      termRef.current?.clear();
      termRef.current?.writeln(
        `\x1b[36mInteractive ${currentLang.label} (${currentLang.version_label})\x1b[0m \x1b[90m· type input below & press Enter\x1b[0m`
      );
      termRef.current?.writeln('\x1b[90m' + '─'.repeat(56) + '\x1b[0m');

      const hasUsefulLiterals =
        analysis.prompts.length > 0 && analysis.prompts.some((p) => p.raw_literal && p.label);

      if (hasUsefulLiterals && !analysis.has_loop_input) {
        const firstPrompt = analysis.prompts[0].label || '> ';
        termRef.current?.write(firstPrompt);
        sessionRef.current = {
          kind: 'remote_prompt',
          prompts: analysis.prompts,
          currentIdx: 0,
          inputs: [],
          dynamicMultiline: false,
          printedPrefixes: firstPrompt ? [firstPrompt] : [],
        };
      } else {
        termRef.current?.writeln(
          '\x1b[90mThis program reads input. Type each line & press Enter (blank line to run):\x1b[0m'
        );
        termRef.current?.write('\x1b[36m>\x1b[0m ');
        sessionRef.current = {
          kind: 'remote_prompt',
          prompts: [],
          currentIdx: 0,
          inputs: [],
          dynamicMultiline: true,
          printedPrefixes: [],
        };
      }

      setAwaitingInput(true);
      window.setTimeout(() => termRef.current?.focus(), 20);
    } catch {
      await executeRemoteBatch('');
    }
  };

  const startLocalWebSocketRun = () => {
    const wsUrl = api.getCodeInteractiveWsUrl();
    termRef.current?.clear();
    termRef.current?.writeln(`\x1b[36mStarting interactive ${currentLang.label}...\x1b[0m`);

    let ws: WebSocket;
    try {
      ws = new WebSocket(wsUrl);
    } catch {
      void startRemoteInteractiveFlow();
      return;
    }

    const sess: PromptSessionState = {
      kind: 'ws',
      ws,
      startedAt: Date.now(),
      engineUsed: `Local Interactive (${currentLang.label})`,
      stdoutAcc: '',
      stderrAcc: '',
      fellBack: false,
    };
    sessionRef.current = sess;

    ws.onopen = () => {
      ws.send(JSON.stringify({ type: 'start', language: selectedLangId, code }));
    };

    ws.onmessage = (event) => {
      if (sessionRef.current !== sess) return;
      try {
        const msg = JSON.parse(event.data);
        if (msg.type === 'fallback') {
          sess.fellBack = true;
          sessionRef.current = null;
          ws.close();
          void startRemoteInteractiveFlow();
        } else if (msg.type === 'started') {
          sess.engineUsed = msg.engine_used || sess.engineUsed;
          termRef.current?.clear();
          termRef.current?.writeln(`\x1b[90m${sess.engineUsed} · interactive terminal active\x1b[0m`);
          termRef.current?.writeln('\x1b[90m' + '─'.repeat(56) + '\x1b[0m');
          setAwaitingInput(true);
          window.setTimeout(() => termRef.current?.focus(), 20);
        } else if (msg.type === 'stdout') {
          sess.stdoutAcc += msg.data || '';
          termRef.current?.write(msg.data || '');
        } else if (msg.type === 'stderr') {
          sess.stderrAcc += msg.data || '';
          termRef.current?.write(`\x1b[31m${msg.data || ''}\x1b[0m`);
        } else if (msg.type === 'exit') {
          const exitCode = Number(msg.exit_code ?? 0);
          const status = msg.status || (exitCode === 0 ? 'Accepted' : 'Runtime Error');
          const timeMs = Number(msg.time_ms ?? Date.now() - sess.startedAt);
          const color = exitCode === 0 ? '\x1b[32m' : '\x1b[31m';
          termRef.current?.writeln('');
          termRef.current?.writeln(
            `${color}[${status}]\x1b[0m \x1b[90m· ${msg.engine_used || sess.engineUsed} · ${timeMs} ms · exit code ${exitCode}\x1b[0m`
          );
          setLastResult({
            ok: exitCode === 0,
            language: selectedLangId,
            engine_used: msg.engine_used || sess.engineUsed,
            status,
            stdout: sess.stdoutAcc,
            stderr: sess.stderrAcc,
            compile_output: '',
            exit_code: exitCode,
            time_ms: timeMs,
            is_preview: false,
          });
          lastTranscriptRef.current = [sess.stdoutAcc, sess.stderrAcc].filter(Boolean).join('\n');
          sessionRef.current = null;
          setAwaitingInput(false);
          setRunning(false);
        } else if (msg.type === 'error') {
          termRef.current?.writeln(`\x1b[31m[Error] ${msg.data}\x1b[0m`);
          sessionRef.current = null;
          setAwaitingInput(false);
          setRunning(false);
        }
      } catch {
        // ignore malformed frame
      }
    };

    ws.onerror = () => {
      if (sessionRef.current !== sess || sess.fellBack) return;
      sess.fellBack = true;
      sessionRef.current = null;
      void startRemoteInteractiveFlow();
    };

    ws.onclose = () => {
      if (sessionRef.current === sess && !sess.fellBack) {
        sessionRef.current = null;
        setAwaitingInput(false);
        setRunning(false);
      }
    };
  };

  const handleTerminalSubmitLine = (line: string) => {
    const sess = sessionRef.current;
    if (!sess) return;

    if (sess.kind === 'ws') {
      if (sess.ws.readyState === WebSocket.OPEN) {
        sess.ws.send(JSON.stringify({ type: 'stdin', data: `${line}\n` }));
      }
      return;
    }

    if (sess.kind === 'py_step') {
      setAwaitingInput(false);
      const nextInputs = [...sess.inputs, line];
      void runRemotePythonStep(nextInputs, false);
      return;
    }

    if (sess.kind === 'remote_prompt') {
      if (sess.dynamicMultiline) {
        if (line === '') {
          setAwaitingInput(false);
          termRef.current?.writeln(`\x1b[36mCompiling & running ${currentLang.label}...\x1b[0m`);
          const joined = sess.inputs.length > 0 ? sess.inputs.join('\n') + '\n' : '';
          void executeRemoteBatch(joined, []);
          return;
        }
        sess.inputs.push(line);
        termRef.current?.write('\x1b[36m>\x1b[0m ');
        return;
      }

      sess.inputs.push(line);
      const nextIdx = sess.currentIdx + 1;
      if (nextIdx < sess.prompts.length) {
        const nextPrompt = sess.prompts[nextIdx].label || '> ';
        sess.currentIdx = nextIdx;
        if (sess.prompts[nextIdx].raw_literal && sess.prompts[nextIdx].label) {
          sess.printedPrefixes.push(sess.prompts[nextIdx].label);
        }
        termRef.current?.write(nextPrompt);
        return;
      }

      setAwaitingInput(false);
      termRef.current?.writeln(`\x1b[36mCompiling & running ${currentLang.label}...\x1b[0m`);
      const joined = sess.inputs.join('\n') + '\n';
      void executeRemoteBatch(joined, sess.printedPrefixes);
    }
  };

  const focusPreviewFrame = () => {
    window.setTimeout(() => {
      try {
        previewIframeRef.current?.focus();
        previewIframeRef.current?.contentWindow?.focus();
      } catch {
        // ignore sandbox focus errors
      }
    }, 80);
  };

  const handleRun = async () => {
    if (isPreviewMode) {
      setPreviewErrors([]);
      if (selectedLangId === 'css') {
        setPreviewDoc(buildPreviewDocument(companionHtml, code));
      } else {
        setPreviewDoc(buildPreviewDocument(code));
      }
      setPreviewNonce((n) => n + 1);
      setRightTab('preview');
      focusPreviewFrame();
      notify('ok', `${currentLang.label} preview updated & focused.`);
      return;
    }

    if (running) {
      stopActiveSession(true);
    }

    setRunning(true);
    setAwaitingInput(false);
    setLastResult(null);
    setRightTab('terminal');
    termRef.current?.resetBuffer();

    // SQL and Batch Input mode run directly via REST execute
    if (isSql || inputMode === 'batch') {
      termRef.current?.clear();
      termRef.current?.writeln(
        `\x1b[36mCompiling & executing ${currentLang.label} (${currentLang.version_label})...\x1b[0m`
      );
      await executeRemoteBatch(stdin);
      return;
    }

    // Interactive Terminal Mode (default — Programiz-style!)
    if (currentLang.local_interactive) {
      startLocalWebSocketRun();
      return;
    }

    await startRemoteInteractiveFlow();
  };

  const handleRunTests = async () => {
    if (isPreviewMode) {
      notify('err', 'HTML and CSS use Live Preview instead of stdin/stdout test cases.');
      return;
    }
    if (testCases.length === 0) {
      setRightTab('tests');
      notify('err', 'Add at least one test case first.');
      return;
    }
    if (runningTests) return;
    setRunningTests(true);
    setRightTab('tests');
    setTestReport(null);

    try {
      const report = await api.runCodeTestCases({
        language: selectedLangId,
        code,
        test_cases: testCases,
      });
      setTestReport(report);
      if (report.compile_error) {
        notify('err', 'Compilation error during test run.');
      } else if (report.passed_count === report.total_count) {
        notify('ok', `All ${report.passed_count}/${report.total_count} test cases passed!`);
      } else {
        notify('err', `${report.passed_count}/${report.total_count} test cases passed.`);
      }
    } catch (err: any) {
      notify('err', err?.message || 'Could not run test cases.');
    } finally {
      setRunningTests(false);
    }
  };

  const handleSave = async () => {
    if (saving) return;
    const cleanTitle = title.trim() || `${currentLang.label} Program`;
    setSaving(true);
    try {
      const outputSummary = lastResult
        ? [lastResult.compile_output, lastResult.stdout, lastResult.stderr].filter(Boolean).join('\n').slice(0, 8000)
        : undefined;
      if (activeProgramId) {
        const updated = await api.updateCodeProgram(activeProgramId, {
          title: cleanTitle,
          language: selectedLangId,
          code,
          stdin,
          companion_html: selectedLangId === 'css' ? companionHtml : undefined,
          test_cases: testCases,
          last_output: outputSummary,
          last_status: lastResult?.status,
        });
        setSavedPrograms((prev) => [updated, ...prev.filter((p) => p.id !== updated.id)]);
        notify('ok', `Updated "${updated.title}".`);
      } else {
        const created = await api.createCodeProgram({
          title: cleanTitle,
          language: selectedLangId,
          code,
          stdin,
          companion_html: selectedLangId === 'css' ? companionHtml : undefined,
          test_cases: testCases,
          last_output: outputSummary,
          last_status: lastResult?.status,
        });
        setActiveProgramId(created.id);
        setSavedPrograms((prev) => [created, ...prev]);
        notify('ok', `Saved "${created.title}" to your workspace.`);
      }
    } catch (err: any) {
      notify('err', err?.message || 'Failed to save program.');
    } finally {
      setSaving(false);
    }
  };

  const handleLoadProgram = (prog: CodeProgramItem) => {
    stopActiveSession(false);
    setActiveProgramId(prog.id);
    setSelectedLangId(prog.language);
    setTitle(prog.title);
    setCode(prog.code);
    setStdin(prog.stdin || '');
    setCompanionHtml(prog.companion_html || '');
    setTestCases(prog.test_cases || []);
    setTestReport(null);
    setCssEditorTab('css');
    const spec = languages.find((l) => l.id === prog.language);
    if (spec?.mode === 'preview') {
      setRightTab('preview');
    } else {
      setRightTab('terminal');
      window.setTimeout(() => {
        termRef.current?.clear();
        if (prog.last_output) {
          termRef.current?.writeln(
            `\x1b[90mLoaded "${prog.title}" (last status: ${prog.last_status || 'Saved'})\x1b[0m`
          );
          prog.last_output.split('\n').forEach((ln) => termRef.current?.writeln(ln));
        } else {
          termRef.current?.writeln(`\x1b[36mLoaded "${prog.title}". Click Run to execute.\x1b[0m`);
        }
      }, 20);
    }
    setSavedDrawerOpen(false);
    notify('ok', `Loaded "${prog.title}".`);
  };

  const handleDeleteProgram = async (progId: number, progTitle: string) => {
    if (!confirm(`Delete saved program "${progTitle}"?`)) return;
    try {
      await api.deleteCodeProgram(progId);
      setSavedPrograms((prev) => prev.filter((p) => p.id !== progId));
      if (activeProgramId === progId) {
        setActiveProgramId(null);
      }
      notify('ok', `Deleted "${progTitle}".`);
    } catch (err: any) {
      notify('err', err?.message || 'Could not delete program.');
    }
  };

  const handleAddTestCase = () => {
    const nextIdx = testCases.length + 1;
    setTestCases((prev) => [
      ...prev,
      { id: `tc-${Date.now()}`, name: `Test Case ${nextIdx}`, input: '', expected_output: '' },
    ]);
  };

  const handleUpdateTestCase = (id: string, patch: Partial<CodeTestCaseItem>) => {
    setTestCases((prev) => prev.map((tc) => (tc.id === id ? { ...tc, ...patch } : tc)));
  };

  const handleRemoveTestCase = (id: string) => {
    setTestCases((prev) => prev.filter((tc) => tc.id !== id));
  };

  const handleCopyCode = async () => {
    try {
      await navigator.clipboard.writeText(code);
      setCopiedCode(true);
      window.setTimeout(() => setCopiedCode(false), 1600);
    } catch {
      // ignore
    }
  };

  const handleCopyOutput = async () => {
    const text = lastResult
      ? [lastResult.compile_output, lastResult.stdout, lastResult.stderr].filter(Boolean).join('\n')
      : lastTranscriptRef.current;
    try {
      await navigator.clipboard.writeText(text);
      setCopiedOut(true);
      window.setTimeout(() => setCopiedOut(false), 1600);
    } catch {
      // ignore
    }
  };

  const handleDownload = () => {
    const filename = `${(title.trim() || 'main').replace(/[^a-zA-Z0-9_-]+/g, '_')}.${currentLang.extension}`;
    const blob = new Blob([code], { type: 'text/plain;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    a.click();
    URL.revokeObjectURL(url);
  };

  runRef.current = () => {
    void handleRun();
  };
  saveRef.current = () => {
    void handleSave();
  };

  const handleEditorMount: OnMount = (editor, monaco) => {
    editor.addCommand(monaco.KeyMod.CtrlCmd | monaco.KeyCode.Enter, () => {
      runRef.current();
    });
    editor.addCommand(monaco.KeyMod.CtrlCmd | monaco.KeyCode.KeyS, () => {
      saveRef.current();
    });
  };

  const filteredPrograms = programFilterLang
    ? savedPrograms.filter((p) => p.language === programFilterLang)
    : savedPrograms;

  const editorFilename =
    selectedLangId === 'java'
      ? 'Main.java'
      : selectedLangId === 'css' && cssEditorTab === 'html'
      ? 'preview.html'
      : `main.${currentLang.extension}`;

  if (loadingInit) {
    return (
      <div className="h-full flex items-center justify-center p-8 text-ink-muted text-xs gap-2">
        <Loader2 size={16} className="animate-spin text-focus" />
        <span>Initializing Multi-Language Code IDE...</span>
      </div>
    );
  }

  return (
    <div className="h-full w-full flex flex-col overflow-hidden bg-transparent">
      {/* Top IDE Toolbar */}
      <div className="border-b glass-surface px-3 md:px-4 py-2.5 flex flex-wrap items-center justify-between gap-2 flex-shrink-0">
        <div className="flex flex-wrap items-center gap-2 min-w-0">
          <button
            type="button"
            onClick={() => {
              setSavedDrawerOpen((prev) => !prev);
              void refreshSavedPrograms();
            }}
            className={`px-2.5 py-1.5 rounded-lg border text-xs font-semibold flex items-center gap-1.5 transition-colors ${
              savedDrawerOpen
                ? 'border-focus bg-focus/12 text-focus'
                : 'border-border bg-surface/80 hover:border-focus/40 text-ink'
            }`}
            title="Open saved programs"
          >
            <FolderOpen size={14} className="text-focus" />
            <span className="hidden sm:inline">Saved ({savedPrograms.length})</span>
          </button>

          <div className="flex items-center gap-1.5">
            <Code2 size={15} className="text-focus flex-shrink-0" />
            <select
              aria-label="Select programming language"
              value={selectedLangId}
              onChange={(e) => handleLanguageChange(e.target.value)}
              className="text-xs font-semibold rounded-lg bg-canvas border border-border px-2.5 py-1.5 text-ink focus:outline-none focus:border-focus"
            >
              {languages.map((lang) => (
                <option key={lang.id} value={lang.id}>
                  {lang.label} ({lang.version_label})
                </option>
              ))}
            </select>
          </div>

          <input
            type="text"
            aria-label="Program title"
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            placeholder="Program name..."
            className="text-xs rounded-lg bg-canvas border border-border px-2.5 py-1.5 text-ink w-36 sm:w-48 focus:outline-none focus:border-focus"
          />
        </div>

        <div className="flex flex-wrap items-center gap-1.5">
          <select
            aria-label="Editor font size"
            value={fontSize}
            onChange={(e) => setFontSize(Number(e.target.value))}
            className="text-[11px] font-mono rounded-lg bg-canvas border border-border px-1.5 py-1.5 text-ink-muted focus:outline-none"
          >
            <option value={12}>12px</option>
            <option value={14}>14px</option>
            <option value={16}>16px</option>
          </select>

          <button
            type="button"
            onClick={() => applyLanguageDefaults(currentLang)}
            title="New / Reset to starter template"
            className="p-1.5 rounded-lg border border-border bg-surface/80 hover:bg-surface-muted text-ink-muted hover:text-ink transition-colors"
          >
            <RotateCcw size={14} />
          </button>

          <button
            type="button"
            onClick={() => void handleCopyCode()}
            title="Copy code"
            className="p-1.5 rounded-lg border border-border bg-surface/80 hover:bg-surface-muted text-ink-muted hover:text-ink transition-colors"
          >
            {copiedCode ? <Check size={14} className="text-good" /> : <Copy size={14} />}
          </button>

          <button
            type="button"
            onClick={handleDownload}
            title="Download source file"
            className="p-1.5 rounded-lg border border-border bg-surface/80 hover:bg-surface-muted text-ink-muted hover:text-ink transition-colors"
          >
            <Download size={14} />
          </button>

          <button
            type="button"
            onClick={() => void handleSave()}
            disabled={saving}
            className="px-2.5 py-1.5 rounded-lg border border-border bg-surface/80 hover:border-focus/40 text-xs font-semibold text-ink flex items-center gap-1.5 disabled:opacity-50 transition-colors"
          >
            {saving ? <Loader2 size={13} className="animate-spin" /> : <Save size={13} className="text-focus" />}
            <span>{activeProgramId ? 'Update' : 'Save'}</span>
          </button>

          {!isPreviewMode && (
            <button
              type="button"
              onClick={() => void handleRunTests()}
              disabled={runningTests || running}
              className="px-2.5 py-1.5 rounded-lg border border-focus/30 bg-focus/10 hover:bg-focus/20 text-xs font-semibold text-focus flex items-center gap-1.5 disabled:opacity-50 transition-colors"
            >
              {runningTests ? <Loader2 size={13} className="animate-spin" /> : <FlaskConical size={13} />}
              <span className="hidden sm:inline">Run Tests</span>
            </button>
          )}

          {running && !isPreviewMode && (
            <button
              type="button"
              onClick={() => stopActiveSession(true)}
              className="px-2.5 py-1.5 rounded-lg bg-weak/15 border border-weak/30 hover:bg-weak/25 text-weak text-xs font-semibold flex items-center gap-1 transition-colors"
            >
              <Square size={11} className="fill-current" />
              <span>Stop</span>
            </button>
          )}

          <button
            type="button"
            onClick={() => void handleRun()}
            disabled={running && !awaitingInput}
            className="px-3.5 py-1.5 rounded-lg bg-focus hover:bg-focus-hover text-white text-xs font-semibold flex items-center gap-1.5 shadow-sm disabled:opacity-50 transition-colors"
          >
            {running && !awaitingInput ? (
              <Loader2 size={14} className="animate-spin" />
            ) : isPreviewMode ? (
              <Eye size={14} />
            ) : (
              <Play size={14} />
            )}
            <span>{isPreviewMode ? 'Preview' : running ? 'Re-run' : 'Run'}</span>
          </button>
        </div>
      </div>

      {/* Toast Feedback Strip */}
      {toast && (
        <div
          className={`px-4 py-1.5 text-xs font-medium border-b flex items-center justify-between ${
            toast.kind === 'ok'
              ? 'bg-good/10 border-good/25 text-good'
              : 'bg-weak/10 border-weak/25 text-weak'
          }`}
        >
          <span>{toast.text}</span>
          <button type="button" onClick={() => setToast(null)} className="hover:opacity-75">
            <X size={13} />
          </button>
        </div>
      )}

      {/* Main Split Workspace */}
      <div className="flex-1 min-h-0 flex overflow-hidden relative">
        {/* Saved Programs Sidebar */}
        {savedDrawerOpen && (
          <aside className="w-64 md:w-72 border-r glass-surface-strong flex flex-col p-3 gap-2.5 z-20 absolute md:relative inset-y-0 left-0 shadow-xl md:shadow-none">
            <div className="flex items-center justify-between">
              <span className="font-heading font-bold text-xs text-ink">Saved Programs</span>
              <div className="flex items-center gap-1">
                <button
                  type="button"
                  onClick={() => applyLanguageDefaults(currentLang)}
                  title="New program"
                  className="p-1 rounded-lg hover:bg-surface-muted text-focus"
                >
                  <FilePlus2 size={14} />
                </button>
                <button
                  type="button"
                  onClick={() => setSavedDrawerOpen(false)}
                  className="p-1 rounded-lg hover:bg-surface-muted text-ink-muted"
                >
                  <X size={14} />
                </button>
              </div>
            </div>

            <select
              value={programFilterLang}
              onChange={(e) => setProgramFilterLang(e.target.value)}
              className="text-xs rounded-lg bg-canvas border border-border px-2 py-1 text-ink focus:outline-none"
            >
              <option value="">All Languages</option>
              {languages.map((l) => (
                <option key={l.id} value={l.id}>
                  {l.label}
                </option>
              ))}
            </select>

            <div className="flex-1 overflow-y-auto space-y-1.5 pr-0.5">
              {filteredPrograms.length === 0 ? (
                <p className="text-[11px] text-ink-muted text-center py-6">
                  No saved programs yet. Write code and click Save.
                </p>
              ) : (
                filteredPrograms.map((p) => (
                  <div
                    key={p.id}
                    onClick={() => handleLoadProgram(p)}
                    className={`group p-2.5 rounded-xl border text-xs cursor-pointer transition-colors ${
                      activeProgramId === p.id
                        ? 'border-focus/40 bg-focus/10'
                        : 'border-border/70 bg-surface/70 hover:border-focus/30'
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-semibold text-ink truncate">{p.title}</span>
                      <button
                        type="button"
                        aria-label={`Delete ${p.title}`}
                        onClick={(e) => {
                          e.stopPropagation();
                          void handleDeleteProgram(p.id, p.title);
                        }}
                        className="opacity-70 md:opacity-0 md:group-hover:opacity-100 p-1 rounded text-ink-muted hover:text-weak transition-opacity"
                      >
                        <Trash2 size={12} />
                      </button>
                    </div>
                    <div className="flex items-center justify-between text-[10px] font-mono text-ink-muted mt-1">
                      <span className="uppercase text-focus">{p.language}</span>
                      <span>{new Date(p.updated_at).toLocaleDateString()}</span>
                    </div>
                  </div>
                ))
              )}
            </div>
          </aside>
        )}

        {/* Editor + Output Responsive Split */}
        <div className="flex-1 min-w-0 grid grid-cols-1 lg:grid-cols-12 min-h-0 overflow-hidden">
          {/* Left: Monaco Editor */}
          <section className="lg:col-span-7 flex flex-col min-h-[300px] border-b lg:border-b-0 lg:border-r border-border/80 bg-surface/40 overflow-hidden">
            <div className="h-9 px-3 border-b border-border/70 bg-surface-muted/40 flex items-center justify-between text-[11px] font-mono flex-shrink-0">
              <div className="flex items-center gap-1.5">
                {selectedLangId === 'css' ? (
                  <>
                    <button
                      type="button"
                      onClick={() => setCssEditorTab('css')}
                      className={`px-2.5 py-1 rounded-md font-semibold transition-colors ${
                        cssEditorTab === 'css' ? 'bg-focus text-white' : 'text-ink-muted hover:text-ink'
                      }`}
                    >
                      styles.css
                    </button>
                    <button
                      type="button"
                      onClick={() => setCssEditorTab('html')}
                      className={`px-2.5 py-1 rounded-md font-semibold transition-colors ${
                        cssEditorTab === 'html' ? 'bg-focus text-white' : 'text-ink-muted hover:text-ink'
                      }`}
                    >
                      preview.html
                    </button>
                  </>
                ) : (
                  <span className="text-ink font-semibold">{editorFilename}</span>
                )}
              </div>
              <span className="text-[10px] text-ink-muted hidden sm:inline">
                Ctrl+Enter Run · Ctrl+S Save
              </span>
            </div>

            <div className="flex-1 min-h-0">
              <Editor
                height="100%"
                language={
                  selectedLangId === 'css' && cssEditorTab === 'html'
                    ? 'html'
                    : currentLang.monaco_language
                }
                theme={isDark ? 'vs-dark' : 'vs'}
                value={selectedLangId === 'css' && cssEditorTab === 'html' ? companionHtml : code}
                onChange={(val) => {
                  if (selectedLangId === 'css' && cssEditorTab === 'html') {
                    setCompanionHtml(val ?? '');
                  } else {
                    setCode(val ?? '');
                  }
                }}
                onMount={handleEditorMount}
                options={{
                  fontSize,
                  fontFamily: '"JetBrains Mono", Menlo, Monaco, "Courier New", monospace',
                  minimap: { enabled: false },
                  automaticLayout: true,
                  wordWrap: 'on',
                  scrollBeyondLastLine: false,
                  padding: { top: 12, bottom: 12 },
                  smoothScrolling: true,
                  tabSize: selectedLangId === 'python' ? 4 : 2,
                }}
              />
            </div>
          </section>

          {/* Right: Interactive Terminal / Batch Input / Test Cases / HTML-CSS Preview */}
          <section className="lg:col-span-5 flex flex-col min-h-[260px] bg-surface/30 overflow-hidden">
            {/* Output Tabs */}
            <div className="h-9 px-2 border-b border-border/70 bg-surface-muted/40 flex items-center justify-between gap-2 flex-shrink-0">
              <div className="flex items-center gap-1 overflow-x-auto">
                {isPreviewMode ? (
                  <button
                    type="button"
                    onClick={() => setRightTab('preview')}
                    className="px-2.5 py-1 rounded-md text-[11px] font-semibold bg-focus/15 text-focus flex items-center gap-1.5"
                  >
                    <Eye size={12} />
                    <span>Live Preview</span>
                  </button>
                ) : (
                  <>
                    <button
                      type="button"
                      onClick={() => setRightTab('terminal')}
                      className={`px-2.5 py-1 rounded-md text-[11px] font-semibold flex items-center gap-1.5 transition-colors ${
                        rightTab === 'terminal'
                          ? 'bg-focus/15 text-focus'
                          : 'text-ink-muted hover:text-ink'
                      }`}
                    >
                      <TerminalIcon size={12} />
                      <span>Terminal</span>
                      {awaitingInput && (
                        <span className="h-1.5 w-1.5 rounded-full bg-focus animate-pulse" />
                      )}
                    </button>
                    <button
                      type="button"
                      onClick={() => setRightTab('input')}
                      className={`px-2.5 py-1 rounded-md text-[11px] font-semibold flex items-center gap-1.5 transition-colors ${
                        rightTab === 'input'
                          ? 'bg-focus/15 text-focus'
                          : 'text-ink-muted hover:text-ink'
                      }`}
                    >
                      <Keyboard size={12} />
                      <span>{isSql ? 'Setup SQL' : 'Batch Input'}</span>
                    </button>
                    <button
                      type="button"
                      onClick={() => setRightTab('tests')}
                      className={`px-2.5 py-1 rounded-md text-[11px] font-semibold flex items-center gap-1.5 transition-colors ${
                        rightTab === 'tests'
                          ? 'bg-focus/15 text-focus'
                          : 'text-ink-muted hover:text-ink'
                      }`}
                    >
                      <FlaskConical size={12} />
                      <span>Tests ({testCases.length})</span>
                    </button>
                  </>
                )}
              </div>

              {rightTab === 'terminal' && !isPreviewMode && (
                <div className="flex items-center gap-1 flex-shrink-0">
                  <button
                    type="button"
                    onClick={() => void handleCopyOutput()}
                    title="Copy output"
                    className="p-1 rounded text-ink-muted hover:text-ink"
                  >
                    {copiedOut ? <Check size={12} className="text-good" /> : <Copy size={12} />}
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      stopActiveSession(false);
                      termRef.current?.clear();
                      setLastResult(null);
                      lastTranscriptRef.current = '';
                    }}
                    title="Clear terminal"
                    className="p-1 rounded text-ink-muted hover:text-ink text-[10px] font-mono"
                  >
                    Clear
                  </button>
                </div>
              )}

              {isPreviewMode && (
                <div className="flex items-center gap-1 flex-shrink-0">
                  <button
                    type="button"
                    onClick={focusPreviewFrame}
                    className="p-1 rounded text-ink-muted hover:text-focus"
                    title="Focus preview for keyboard controls (games)"
                  >
                    <Gamepad2 size={13} />
                  </button>
                  <button
                    type="button"
                    onClick={() => setPreviewExpanded((prev) => !prev)}
                    className="p-1 rounded text-ink-muted hover:text-ink"
                    title={previewExpanded ? 'Exit fullscreen preview' : 'Expand preview'}
                  >
                    {previewExpanded ? <Minimize2 size={12} /> : <Maximize2 size={12} />}
                  </button>
                  <button
                    type="button"
                    onClick={() => void handleRun()}
                    className="p-1 rounded text-ink-muted hover:text-ink"
                    title="Reload preview"
                  >
                    <RefreshCw size={12} />
                  </button>
                </div>
              )}
            </div>

            {/* Tab Content */}
            <div className="flex-1 min-h-0 flex flex-col p-2.5 gap-2.5 overflow-y-auto">
              {isPreviewMode ? (
                <div
                  className={
                    previewExpanded
                      ? 'fixed inset-3 z-50 flex flex-col rounded-2xl border border-focus/40 bg-surface shadow-2xl overflow-hidden'
                      : 'flex-1 min-h-[300px] lg:min-h-0 flex flex-col gap-2'
                  }
                >
                  {previewExpanded && (
                    <div className="h-10 px-3 border-b border-border bg-surface-muted/60 flex items-center justify-between flex-shrink-0">
                      <span className="text-xs font-semibold text-ink flex items-center gap-1.5">
                        <Eye size={13} className="text-focus" />
                        <span>{title || 'HTML/CSS Live Preview'}</span>
                      </span>
                      <div className="flex items-center gap-1.5">
                        <button
                          type="button"
                          onClick={focusPreviewFrame}
                          className="px-2 py-1 rounded-md border border-border bg-surface text-[11px] font-medium text-ink hover:border-focus/40"
                        >
                          Focus Controls
                        </button>
                        <button
                          type="button"
                          onClick={() => void handleRun()}
                          className="px-2 py-1 rounded-md border border-border bg-surface text-[11px] font-medium text-ink hover:border-focus/40 flex items-center gap-1"
                        >
                          <RefreshCw size={11} />
                          <span>Restart</span>
                        </button>
                        <button
                          type="button"
                          onClick={() => setPreviewExpanded(false)}
                          className="p-1 rounded-md hover:bg-surface-muted text-ink-muted hover:text-ink"
                          aria-label="Close fullscreen preview"
                        >
                          <X size={15} />
                        </button>
                      </div>
                    </div>
                  )}

                  <div className="relative flex-1 min-h-[280px] rounded-xl overflow-hidden border border-border bg-white shadow-inner">
                    <iframe
                      key={previewNonce}
                      ref={previewIframeRef}
                      tabIndex={0}
                      title="HTML/CSS Live Sandbox Preview"
                      sandbox="allow-scripts allow-modals allow-forms allow-popups"
                      srcDoc={previewDoc}
                      className="absolute inset-0 w-full h-full border-0 bg-white"
                    />
                  </div>

                  {previewErrors.length > 0 && (
                    <div className="rounded-xl border border-weak/30 bg-weak/10 px-3 py-2 text-[11px] font-mono text-weak flex items-start justify-between gap-2 flex-shrink-0">
                      <div className="flex items-start gap-2 min-w-0">
                        <AlertCircle size={14} className="flex-shrink-0 mt-0.5" />
                        <div className="space-y-0.5 min-w-0">
                          {previewErrors.map((errMsg, idx) => (
                            <p key={idx} className="break-words">
                              {errMsg}
                            </p>
                          ))}
                        </div>
                      </div>
                      <button
                        type="button"
                        onClick={() => setPreviewErrors([])}
                        className="text-weak hover:opacity-75 flex-shrink-0"
                        aria-label="Clear preview errors"
                      >
                        <X size={12} />
                      </button>
                    </div>
                  )}
                </div>
              ) : rightTab === 'terminal' ? (
                <>
                  <div className="flex-1 min-h-[200px]">
                    <XtermOutput
                      ref={termRef}
                      darkMode={isDark}
                      interactive={awaitingInput}
                      onSubmitLine={handleTerminalSubmitLine}
                      onCancel={() => stopActiveSession(true)}
                    />
                  </div>

                  {/* Interactive / Batch Input Mode Control Bar */}
                  <div className="rounded-xl border border-border bg-canvas/70 p-2.5 space-y-2 flex-shrink-0">
                    {isSql ? (
                      <>
                        <div className="flex items-center justify-between text-[10px] font-mono uppercase tracking-wider text-ink-muted">
                          <span>Optional Setup SQL</span>
                          {lastResult && (
                            <span className={lastResult.ok ? 'text-good font-semibold' : 'text-weak font-semibold'}>
                              {lastResult.status}
                            </span>
                          )}
                        </div>
                        <textarea
                          value={stdin}
                          onChange={(e) => setStdin(e.target.value)}
                          rows={2}
                          placeholder="Optional seed SQL executed before your query..."
                          className="w-full rounded-lg bg-surface border border-border px-2.5 py-1.5 font-mono text-xs text-ink focus:outline-none focus:border-focus resize-y"
                        />
                      </>
                    ) : (
                      <>
                        <div className="flex items-center justify-between gap-2">
                          <div className="inline-flex rounded-lg border border-border bg-surface p-0.5 text-[10px] font-semibold">
                            <button
                              type="button"
                              onClick={() => setInputMode('interactive')}
                              className={`px-2 py-1 rounded-md transition-colors ${
                                inputMode === 'interactive'
                                  ? 'bg-focus text-white'
                                  : 'text-ink-muted hover:text-ink'
                              }`}
                            >
                              Interactive Terminal
                            </button>
                            <button
                              type="button"
                              onClick={() => setInputMode('batch')}
                              className={`px-2 py-1 rounded-md transition-colors ${
                                inputMode === 'batch'
                                  ? 'bg-focus text-white'
                                  : 'text-ink-muted hover:text-ink'
                              }`}
                            >
                              Batch Input
                            </button>
                          </div>

                          {awaitingInput ? (
                            <span className="text-[10px] font-mono font-semibold text-focus animate-pulse">
                              Waiting for input...
                            </span>
                          ) : lastResult ? (
                            <span
                              className={`text-[10px] font-mono font-semibold ${
                                lastResult.ok ? 'text-good' : 'text-weak'
                              }`}
                            >
                              {lastResult.status}
                            </span>
                          ) : null}
                        </div>

                        {inputMode === 'interactive' ? (
                          <p className="text-[11px] text-ink-muted leading-snug">
                            {awaitingInput
                              ? 'Type your input directly inside the terminal above and press Enter.'
                              : currentLang.local_interactive
                              ? 'Live interactive terminal active — click Run and type values right inside the terminal.'
                              : 'Click Run — when your code asks for input, type directly inside the terminal above.'}
                          </p>
                        ) : (
                          <div className="space-y-1">
                            <div className="flex items-center justify-between text-[10px] font-mono text-ink-muted">
                              <span>Pre-filled stdin</span>
                              {currentLang.default_stdin && (
                                <button
                                  type="button"
                                  onClick={() => setStdin(currentLang.default_stdin)}
                                  className="text-focus hover:underline"
                                >
                                  Use sample input
                                </button>
                              )}
                            </div>
                            <textarea
                              value={stdin}
                              onChange={(e) => setStdin(e.target.value)}
                              rows={2}
                              placeholder="Enter input lines passed upfront to stdin..."
                              className="w-full rounded-lg bg-surface border border-border px-2.5 py-1.5 font-mono text-xs text-ink focus:outline-none focus:border-focus resize-y"
                            />
                          </div>
                        )}
                      </>
                    )}
                  </div>
                </>
              ) : rightTab === 'input' ? (
                <div className="flex-1 flex flex-col gap-2">
                  <div className="flex items-center justify-between">
                    <label className="text-xs font-semibold text-ink">
                      {isSql
                        ? 'Setup SQL (optional seed statements)'
                        : 'Batch Standard Input (stdin)'}
                    </label>
                    {!isSql && (
                      <button
                        type="button"
                        onClick={() => {
                          setInputMode('batch');
                          setRightTab('terminal');
                        }}
                        className="text-[11px] font-semibold text-focus hover:underline"
                      >
                        Use in next Run
                      </button>
                    )}
                  </div>
                  <p className="text-[11px] text-ink-muted">
                    {isSql
                      ? 'Statements entered here run in the fresh in-memory SQLite database before your editor query.'
                      : 'Switch to Batch Input mode to pass all lines upfront instead of typing interactively in the terminal.'}
                  </p>
                  <textarea
                    value={stdin}
                    onChange={(e) => {
                      setStdin(e.target.value);
                      if (!isSql && e.target.value.length > 0) {
                        setInputMode('batch');
                      }
                    }}
                    placeholder="Type custom program input here..."
                    className="flex-1 min-h-[160px] w-full rounded-xl bg-surface border border-border p-3 font-mono text-xs text-ink focus:outline-none focus:border-focus resize-none"
                  />
                </div>
              ) : (
                <div className="space-y-3">
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-semibold text-ink">Sample Test Cases</span>
                    <div className="flex items-center gap-1.5">
                      <button
                        type="button"
                        onClick={handleAddTestCase}
                        className="px-2 py-1 rounded-lg border border-border bg-surface text-[11px] font-semibold text-ink flex items-center gap-1 hover:border-focus/40"
                      >
                        <Plus size={12} />
                        <span>Add</span>
                      </button>
                      <button
                        type="button"
                        onClick={() => void handleRunTests()}
                        disabled={runningTests}
                        className="px-2.5 py-1 rounded-lg bg-focus text-white text-[11px] font-semibold flex items-center gap-1 disabled:opacity-50"
                      >
                        {runningTests ? <Loader2 size={12} className="animate-spin" /> : <Play size={11} />}
                        <span>Run All</span>
                      </button>
                    </div>
                  </div>

                  {testReport && (
                    <div
                      className={`p-3 rounded-xl border text-xs flex items-center justify-between ${
                        !testReport.compile_error &&
                        testReport.passed_count === testReport.total_count &&
                        testReport.total_count > 0
                          ? 'bg-good/10 border-good/30 text-good'
                          : 'bg-weak/10 border-weak/30 text-weak'
                      }`}
                    >
                      <span className="font-semibold">
                        {testReport.compile_error
                          ? 'Compilation Error'
                          : `${testReport.passed_count} / ${testReport.total_count} Test Cases Passed`}
                      </span>
                      <span className="font-mono text-[10px] opacity-80">{testReport.engine_used}</span>
                    </div>
                  )}

                  {testReport?.compile_error && (
                    <pre className="p-2.5 rounded-xl bg-weak/10 border border-weak/30 text-weak text-[11px] font-mono overflow-x-auto whitespace-pre-wrap">
                      {testReport.compile_error}
                    </pre>
                  )}

                  <div className="space-y-2.5">
                    {testCases.map((tc) => {
                      const r = testReport?.results.find((item) => item.id === tc.id);
                      return (
                        <div
                          key={tc.id}
                          className="p-3 rounded-xl border border-border bg-surface/80 space-y-2 text-xs"
                        >
                          <div className="flex items-center justify-between gap-2">
                            <input
                              type="text"
                              value={tc.name}
                              onChange={(e) => handleUpdateTestCase(tc.id, { name: e.target.value })}
                              className="font-semibold text-ink bg-transparent border-b border-transparent focus:border-focus focus:outline-none text-xs flex-1 min-w-0"
                            />
                            {r && (
                              <span
                                className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-mono font-semibold ${
                                  r.passed
                                    ? 'bg-good/15 text-good'
                                    : 'bg-weak/15 text-weak'
                                }`}
                              >
                                {r.passed ? <CheckCircle2 size={11} /> : <XCircle size={11} />}
                                {r.status}
                              </span>
                            )}
                            <button
                              type="button"
                              onClick={() => handleRemoveTestCase(tc.id)}
                              className="p-1 text-ink-muted hover:text-weak"
                              title="Remove test case"
                            >
                              <Trash2 size={12} />
                            </button>
                          </div>

                          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                            <div>
                              <label className="text-[10px] font-mono uppercase text-ink-muted block mb-1">
                                Input
                              </label>
                              <textarea
                                value={tc.input}
                                onChange={(e) => handleUpdateTestCase(tc.id, { input: e.target.value })}
                                rows={2}
                                className="w-full rounded-lg bg-canvas border border-border px-2 py-1 font-mono text-[11px] text-ink focus:outline-none focus:border-focus"
                              />
                            </div>
                            <div>
                              <label className="text-[10px] font-mono uppercase text-ink-muted block mb-1">
                                Expected Output
                              </label>
                              <textarea
                                value={tc.expected_output}
                                onChange={(e) =>
                                  handleUpdateTestCase(tc.id, { expected_output: e.target.value })
                                }
                                rows={2}
                                className="w-full rounded-lg bg-canvas border border-border px-2 py-1 font-mono text-[11px] text-ink focus:outline-none focus:border-focus"
                              />
                            </div>
                          </div>

                          {r && (
                            <div className="pt-1.5 border-t border-border/60 text-[11px] font-mono space-y-1">
                              <div className="flex items-center justify-between text-ink-muted">
                                <span>Actual Output:</span>
                                <span>{r.time_ms} ms</span>
                              </div>
                              <pre className="p-2 rounded-lg bg-canvas border border-border overflow-x-auto whitespace-pre-wrap text-ink">
                                {r.actual_output || r.stderr || '(empty output)'}
                              </pre>
                            </div>
                          )}
                        </div>
                      );
                    })}
                  </div>
                </div>
              )}
            </div>
          </section>
        </div>
      </div>
    </div>
  );
};
