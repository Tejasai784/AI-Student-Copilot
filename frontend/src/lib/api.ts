import {
  ActionApprovalItem,
  StudentProfile,
  StudentSettingsData,
  Subject,
  SyllabusTopic,
  DocumentItem,
  DocumentChunkItem,
  DocumentSearchResult,
  Goal,
  Task,
  Conversation,
  Message,
  DashboardSummary,
  ProviderTelemetry,
  CitationItem,
  ChatAttachmentItem,
  QuizAttempt,
  ReminderItem,
  StudyHoursSummary,
  StudyPlanItem,
  StudySessionItem,
  StudyTaskItem,
  PerformanceData,
  WeakTopic,
  KnowledgeMapData,
  ReadinessReport,
  MemoryItem,
  AgentRunItem,
  SystemDiagnosticsData,
  VoiceCapabilities,
  VoiceTranscribeResponse,
  AuthUser,
  AuthTokenResponse,
  AuthSessionData,
  CodeLanguageSpec,
  CodeExecuteResponse,
  CodeAnalyzeStdinResponse,
  CodeInteractiveStepResponse,
  CodeTestCaseItem,
  CodeTestRunResponse,
  CodeProgramItem,
  CalendarEventItem,
  TimetableSlotItem,
  CalendarSummaryData,
  CodeBattleCatalog,
  CodeBattleAttemptSummary,
  CodeBattleAttemptDetail,
  CodeBattleSampleRunResponse,
  CodeBattleLeaderboardRow,
} from '../types';

const BROWSER_WANDBOX_COMPILERS: Record<string, string[]> = {
  python: ['cpython-3.13.18', 'cpython-3.14.10'],
  c: ['gcc-13.2.0-c', 'gcc-head-c'],
  cpp: ['gcc-13.2.0', 'gcc-head'],
  java: ['openjdk-jdk-21+35', 'openjdk-jdk-22+36'],
  javascript: ['nodejs-20.17.0', 'nodejs-18.20.4'],
  rust: ['rust-1.99.1', 'rust-1.98.1'],
  go: ['go-1.26.11', 'go-1.25.14'],
  php: ['php-8.3.12', 'php-8.2.24'],
};

function normalizeTestOutput(text: string): string {
  const lines = (text || '').replace(/\r\n/g, '\n').split('\n').map((ln) => ln.replace(/\s+$/, ''));
  while (lines.length > 0 && lines[lines.length - 1] === '') lines.pop();
  return lines.join('\n');
}

async function executeViaBrowserWandbox(
  language: string,
  code: string,
  stdin: string
): Promise<CodeExecuteResponse | null> {
  const lang = (language || '').trim().toLowerCase();
  const compilers = BROWSER_WANDBOX_COMPILERS[lang];
  if (!compilers || compilers.length === 0) return null;

  const preparedCode =
    lang === 'java'
      ? code.replace(/\bpublic\s+(class\s+[A-Za-z_][A-Za-z0-9_]*)/, '$1')
      : code;

  const t0 = performance.now();
  for (const compiler of compilers) {
    try {
      const resp = await fetch('https://wandbox.org/api/compile.json', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ compiler, code: preparedCode, stdin: stdin || '' }),
      });
      if (!resp.ok) continue;
      const data = await resp.json();
      const elapsed = Math.round((performance.now() - t0) * 10) / 10;
      const rawStatus = String(data.status ?? '');
      const exitCode = /^-?\d+$/.test(rawStatus) ? parseInt(rawStatus, 10) : 1;
      const signal = String(data.signal ?? '').trim();
      const compileOut = [data.compiler_error || '', data.compiler_output || ''].filter(Boolean).join('\n').trim();
      const stdout = String(data.program_output ?? '');
      let stderr = String(data.program_error ?? '');

      let status = 'Accepted';
      if (compileOut && exitCode !== 0 && !stdout && !stderr) {
        status = 'Compilation Error';
      } else if (signal && signal.toUpperCase().includes('KILL')) {
        status = 'Time Limit Exceeded';
      } else if (exitCode !== 0 || signal) {
        status = 'Runtime Error';
        if (signal && !stderr) stderr = `Terminated by signal: ${signal}`;
      }

      return {
        ok: status === 'Accepted',
        language: lang,
        engine_used: `Wandbox Direct (${compiler})`,
        status,
        stdout,
        stderr,
        compile_output: status === 'Compilation Error' ? compileOut : '',
        exit_code: exitCode,
        time_ms: elapsed,
        memory_kb: null,
        is_preview: false,
      };
    } catch {
      continue;
    }
  }
  return null;
}

async function runPythonInteractiveViaBrowserWandbox(
  code: string,
  inputs: string[]
): Promise<CodeInteractiveStepResponse | null> {
  const sentinelStart = '<<ASIP_STDIN_PROMPT:';
  const sentinelEnd = ':END>>';
  const harness = [
    'import builtins as _asip_builtins, json as _asip_json, sys as _asip_sys',
    `_asip_inputs = ${JSON.stringify(inputs)}`,
    '_asip_idx = 0',
    'class _AsipNeedInput(BaseException):',
    '    pass',
    'def _asip_input(prompt=""):',
    '    global _asip_idx',
    '    p = "" if prompt is None else str(prompt)',
    '    if _asip_idx < len(_asip_inputs):',
    '        val = _asip_inputs[_asip_idx]',
    '        _asip_idx += 1',
    '        _asip_sys.stdout.write("<<ASIP_REPLAY:" + _asip_json.dumps(p) + ":END>>")',
    '        _asip_sys.stdout.flush()',
    '        return val',
    `    _asip_sys.stdout.write(${JSON.stringify(sentinelStart)} + _asip_json.dumps(p) + ${JSON.stringify(sentinelEnd)})`,
    '    _asip_sys.stdout.flush()',
    '    raise _AsipNeedInput()',
    '_asip_builtins.input = _asip_input',
    'try:',
    `    exec(compile(${JSON.stringify(code)}, "main.py", "exec"), {"__name__": "__main__"})`,
    'except _AsipNeedInput:',
    '    pass',
  ].join('\n');

  const res = await executeViaBrowserWandbox('python', harness, '');
  if (!res) return null;

  const cleaned = (res.stdout || '').replace(/<<ASIP_REPLAY:[\s\S]*?:END>>/g, '');
  const sIdx = cleaned.indexOf(sentinelStart);
  if (sIdx !== -1) {
    const eIdx = cleaned.indexOf(sentinelEnd, sIdx + sentinelStart.length);
    if (eIdx !== -1) {
      let prompt = '';
      try {
        prompt = String(JSON.parse(cleaned.slice(sIdx + sentinelStart.length, eIdx)));
      } catch {
        prompt = '';
      }
      return {
        ok: true,
        language: 'python',
        engine_used: res.engine_used,
        status: 'Waiting for Input',
        waiting_for_input: true,
        prompt,
        stdout: cleaned.slice(0, sIdx),
        stderr: res.stderr,
        compile_output: res.compile_output,
        exit_code: 0,
        time_ms: res.time_ms,
      };
    }
  }

  return {
    ok: res.ok,
    language: 'python',
    engine_used: res.engine_used,
    status: res.status,
    waiting_for_input: false,
    prompt: '',
    stdout: cleaned,
    stderr: res.stderr,
    compile_output: res.compile_output,
    exit_code: res.exit_code,
    time_ms: res.time_ms,
  };
}

export function getApiBase(): string {
  if (typeof window !== 'undefined') {
    const host = window.location.hostname;
    if (host === 'localhost' || host === '127.0.0.1' || host === '::1') {
      return '/api/v1';
    }
  }
  return ((import.meta as any).env?.VITE_API_URL || '').replace(/\/$/, '') + '/api/v1';
}

const API_BASE = getApiBase();
const TOKEN_STORAGE_KEY = 'asip_access_token';

export function getAccessToken(): string | null {
  try {
    return window.localStorage.getItem(TOKEN_STORAGE_KEY);
  } catch {
    return null;
  }
}

export function setAccessToken(token: string | null): void {
  try {
    if (token) {
      window.localStorage.setItem(TOKEN_STORAGE_KEY, token);
    } else {
      window.localStorage.removeItem(TOKEN_STORAGE_KEY);
    }
    window.dispatchEvent(new Event('asip-auth-changed'));
  } catch {
    // ignore storage limits
  }
}

export function getAuthHeaders(): Record<string, string> {
  const token = getAccessToken();
  return token ? { Authorization: `Bearer ${token}` } : {};
}

export async function apiFetch(url: string, init: RequestInit = {}): Promise<Response> {
  const headers = new Headers(init.headers || {});
  const authHeaders = getAuthHeaders();
  Object.entries(authHeaders).forEach(([k, v]) => {
    if (!headers.has(k)) headers.set(k, v);
  });
  return fetch(url, {
    ...init,
    credentials: init.credentials || 'include',
    headers,
  });
}

async function handleResponse<T>(res: Response): Promise<T> {
  if (!res.ok) {
    let errMsg = `Request failed: ${res.status} ${res.statusText}`;
    try {
      const errJson = await res.json();
      errMsg = errJson.detail || errJson.message || errMsg;
    } catch {
      // ignore
    }
    throw new Error(errMsg);
  }
  const json = await res.json();
  return json.data !== undefined ? json.data : json;
}

export const api = {
  // 1. Dashboard & Profile
  async getDashboard(): Promise<DashboardSummary> {
    const res = await apiFetch(`${API_BASE}/students/dashboard`);
    return handleResponse<DashboardSummary>(res);
  },

  async getProfile(): Promise<StudentProfile> {
    const res = await apiFetch(`${API_BASE}/students/profile`);
    return handleResponse<StudentProfile>(res);
  },

  async updateProfile(profile: Partial<StudentProfile>): Promise<StudentProfile> {
    const res = await apiFetch(`${API_BASE}/students/profile`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(profile),
    });
    return handleResponse<StudentProfile>(res);
  },

  async getSettings(): Promise<StudentSettingsData> {
    const res = await apiFetch(`${API_BASE}/students/settings`);
    return handleResponse<StudentSettingsData>(res);
  },

  async updateSettings(settings: Partial<StudentSettingsData>): Promise<StudentSettingsData> {
    const res = await apiFetch(`${API_BASE}/students/settings`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(settings),
    });
    return handleResponse<StudentSettingsData>(res);
  },

  // 2. Subjects & Topics
  async getSubjects(): Promise<Subject[]> {
    const res = await apiFetch(`${API_BASE}/subjects`);
    return handleResponse<Subject[]>(res);
  },

  async getSubject(id: number): Promise<Subject> {
    const res = await apiFetch(`${API_BASE}/subjects/${id}`);
    return handleResponse<Subject>(res);
  },

  async createSubject(data: { name: string; code: string; semester: string; description?: string }): Promise<Subject> {
    const res = await apiFetch(`${API_BASE}/subjects`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(data),
    });
    return handleResponse<Subject>(res);
  },

  async seedDefaultSubjects(): Promise<Subject[]> {
    const res = await apiFetch(`${API_BASE}/subjects/seed-defaults`, {
      method: 'POST',
    });
    return handleResponse<Subject[]>(res);
  },

  async addTopic(subjectId: number, data: { unit_number: number; topic_name: string }): Promise<SyllabusTopic> {
    const res = await apiFetch(`${API_BASE}/subjects/${subjectId}/topics`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(data),
    });
    return handleResponse<SyllabusTopic>(res);
  },

  async toggleTopic(subjectId: number, topicId: number): Promise<SyllabusTopic> {
    const res = await apiFetch(`${API_BASE}/subjects/${subjectId}/topics/${topicId}/toggle`, {
      method: 'PATCH',
    });
    return handleResponse<SyllabusTopic>(res);
  },

  // 3. Documents & Knowledge Retrieval
  async getDocuments(subjectId?: number): Promise<DocumentItem[]> {
    const url = subjectId ? `${API_BASE}/documents?subject_id=${subjectId}` : `${API_BASE}/documents`;
    const res = await apiFetch(url);
    return handleResponse<DocumentItem[]>(res);
  },

  async getDocument(id: number): Promise<DocumentItem> {
    const res = await apiFetch(`${API_BASE}/documents/${id}`);
    return handleResponse<DocumentItem>(res);
  },

  async getDocumentChunks(id: number): Promise<DocumentChunkItem[]> {
    const res = await apiFetch(`${API_BASE}/documents/${id}/chunks`);
    return handleResponse<DocumentChunkItem[]>(res);
  },

  async uploadDocument(formData: FormData): Promise<DocumentItem> {
    const res = await apiFetch(`${API_BASE}/documents/upload`, {
      method: 'POST',
      body: formData,
    });
    return handleResponse<DocumentItem>(res);
  },

  async uploadTextNote(data: {
    title: string;
    content: string;
    subject_id?: number;
    unit_number?: number;
    topic_name?: string;
    document_type?: string;
  }): Promise<DocumentItem> {
    const res = await apiFetch(`${API_BASE}/documents/upload-text`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(data),
    });
    return handleResponse<DocumentItem>(res);
  },

  async deleteDocument(id: number): Promise<void> {
    const res = await apiFetch(`${API_BASE}/documents/${id}`, {
      method: 'DELETE',
    });
    await handleResponse<null>(res);
  },

  async searchDocuments(query: string, subjectId?: number): Promise<DocumentSearchResult> {
    let url = `${API_BASE}/documents/search?query=${encodeURIComponent(query)}&top_k=6`;
    if (subjectId) url += `&subject_id=${subjectId}`;
    const res = await apiFetch(url);
    return handleResponse<DocumentSearchResult>(res);
  },

  // 4. Goals & Tasks
  async getGoals(): Promise<Goal[]> {
    const res = await apiFetch(`${API_BASE}/goals`);
    return handleResponse<Goal[]>(res);
  },

  async getGoal(id: number): Promise<Goal> {
    const res = await apiFetch(`${API_BASE}/goals/${id}`);
    return handleResponse<Goal>(res);
  },

  async createGoalFromPrompt(prompt: string, subjectId?: number): Promise<Goal> {
    const res = await apiFetch(`${API_BASE}/goals`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ prompt, subject_id: subjectId }),
    });
    return handleResponse<Goal>(res);
  },

  async toggleGoalTask(taskId: number): Promise<Task> {
    const res = await apiFetch(`${API_BASE}/goals/tasks/${taskId}/toggle`, {
      method: 'PATCH',
    });
    return handleResponse<Task>(res);
  },

  // 5. Adaptive Study Planner
  async getCurrentStudyPlan(): Promise<StudyPlanItem | null> {
    const res = await apiFetch(`${API_BASE}/study-plan`);
    return handleResponse<StudyPlanItem | null>(res);
  },

  async generateStudyPlan(data: { horizon?: string; exam_focus?: string; daily_minutes?: number }): Promise<StudyPlanItem> {
    const res = await apiFetch(`${API_BASE}/study-plan/generate`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(data),
    });
    return handleResponse<StudyPlanItem>(res);
  },

  async toggleStudyTask(taskId: number): Promise<StudyTaskItem> {
    const res = await apiFetch(`${API_BASE}/study-plan/tasks/${taskId}/toggle`, {
      method: 'PATCH',
    });
    return handleResponse<StudyTaskItem>(res);
  },

  async getStudySessions(params?: {
    start_date?: string;
    end_date?: string;
    subject_id?: number;
    status?: string;
  }): Promise<{ sessions: StudySessionItem[]; hours_summary: StudyHoursSummary }> {
    const qs = new URLSearchParams();
    if (params?.start_date) qs.set('start_date', params.start_date);
    if (params?.end_date) qs.set('end_date', params.end_date);
    if (params?.subject_id) qs.set('subject_id', String(params.subject_id));
    if (params?.status) qs.set('status', params.status);
    const suffix = qs.toString() ? `?${qs.toString()}` : '';
    const res = await apiFetch(`${API_BASE}/study-plan/sessions${suffix}`);
    return handleResponse<{ sessions: StudySessionItem[]; hours_summary: StudyHoursSummary }>(res);
  },

  async updateStudySession(
    sessionId: number,
    data: Partial<{
      status: string;
      session_date: string;
      start_time: string;
      end_time: string;
      duration_minutes: number;
      notes: string;
    }>
  ): Promise<any> {
    const res = await apiFetch(`${API_BASE}/study-plan/sessions/${sessionId}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(data),
    });
    return handleResponse<any>(res);
  },

  async getReminders(status?: string): Promise<ReminderItem[]> {
    const url = status
      ? `${API_BASE}/study-plan/reminders?status=${encodeURIComponent(status)}`
      : `${API_BASE}/study-plan/reminders`;
    const res = await apiFetch(url);
    return handleResponse<ReminderItem[]>(res);
  },

  async updateReminderStatus(id: number, status: string): Promise<ReminderItem> {
    const res = await apiFetch(`${API_BASE}/study-plan/reminders/${id}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ status }),
    });
    return handleResponse<ReminderItem>(res);
  },

  getRemindersIcsUrl(): string {
    return `${API_BASE}/study-plan/reminders/export.ics`;
  },

  // 6. Quizzes & Mock Exams
  async generateQuiz(data: {
    subject_id?: number;
    unit_number?: number;
    topic_name?: string;
    num_questions: number;
    difficulty: string;
    question_types?: string[];
    time_limit_seconds?: number;
    exam_kind: string;
  }): Promise<QuizAttempt> {
    const res = await apiFetch(`${API_BASE}/quizzes/generate`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(data),
    });
    return handleResponse<QuizAttempt>(res);
  },

  async getQuizAttempt(attemptId: number): Promise<QuizAttempt> {
    const res = await apiFetch(`${API_BASE}/quizzes/${attemptId}`);
    return handleResponse<QuizAttempt>(res);
  },

  async recordQuizAnswer(attemptId: number, questionId: number, userAnswer: string): Promise<void> {
    const res = await apiFetch(`${API_BASE}/quizzes/${attemptId}/answer`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ question_id: questionId, user_answer: userAnswer }),
    });
    await handleResponse<null>(res);
  },

  async submitQuiz(attemptId: number, answers?: Record<string, string>): Promise<QuizAttempt> {
    const res = await apiFetch(`${API_BASE}/quizzes/${attemptId}/submit`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ answers: answers || {} }),
    });
    return handleResponse<QuizAttempt>(res);
  },

  async getQuizHistory(subjectId?: number): Promise<QuizAttempt[]> {
    const url = subjectId ? `${API_BASE}/quizzes/history/list?subject_id=${subjectId}` : `${API_BASE}/quizzes/history/list`;
    const res = await apiFetch(url);
    return handleResponse<QuizAttempt[]>(res);
  },

  // 7. Analytics & Weak Topics
  async getPerformance(): Promise<PerformanceData> {
    const res = await apiFetch(`${API_BASE}/analytics/performance`);
    return handleResponse<PerformanceData>(res);
  },

  async getWeakTopics(): Promise<WeakTopic[]> {
    const res = await apiFetch(`${API_BASE}/analytics/weak-topics`);
    return handleResponse<WeakTopic[]>(res);
  },

  async getKnowledgeMap(): Promise<KnowledgeMapData> {
    const res = await apiFetch(`${API_BASE}/analytics/knowledge-map`);
    return handleResponse<KnowledgeMapData>(res);
  },

  // 8. Readiness Reports
  async getExamReadiness(subjectId?: number): Promise<ReadinessReport> {
    const url = subjectId ? `${API_BASE}/reports/exam-readiness?subject_id=${subjectId}` : `${API_BASE}/reports/exam-readiness`;
    const res = await apiFetch(url);
    return handleResponse<ReadinessReport>(res);
  },

  getReportDownloadUrl(subjectId?: number, format: 'markdown' | 'html' = 'markdown'): string {
    const base = `${API_BASE}/reports/download?format=${format}`;
    return subjectId ? `${base}&subject_id=${subjectId}` : base;
  },

  // 9. Long-term Personalization & Memory
  async getMemories(type?: string): Promise<MemoryItem[]> {
    const url = type ? `${API_BASE}/memory?memory_type=${encodeURIComponent(type)}` : `${API_BASE}/memory`;
    const res = await apiFetch(url);
    return handleResponse<MemoryItem[]>(res);
  },

  async addMemory(data: { key: string; value: string; memory_type: string; confidence?: number; importance?: number }): Promise<MemoryItem> {
    const res = await apiFetch(`${API_BASE}/memory`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(data),
    });
    return handleResponse<MemoryItem>(res);
  },

  async deleteMemory(id: number): Promise<void> {
    const res = await apiFetch(`${API_BASE}/memory/${id}`, {
      method: 'DELETE',
    });
    await handleResponse<null>(res);
  },

  // 10. Multi-Agent Orchestration & Traces
  async getAgentRuns(limit: number = 20): Promise<AgentRunItem[]> {
    const res = await apiFetch(`${API_BASE}/agents/runs?limit=${limit}`);
    return handleResponse<AgentRunItem[]>(res);
  },

  async getAgentRun(id: number): Promise<AgentRunItem> {
    const res = await apiFetch(`${API_BASE}/agents/runs/${id}`);
    return handleResponse<AgentRunItem>(res);
  },

  async orchestrateQuery(query: string, subjectId?: number): Promise<any> {
    const res = await apiFetch(`${API_BASE}/agents/orchestrate`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ query, subject_id: subjectId }),
    });
    return handleResponse<any>(res);
  },

  async runAutonomousPrep(goalPrompt: string, subjectId?: number): Promise<any> {
    const res = await apiFetch(`${API_BASE}/agents/autonomous/prepare`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ goal_prompt: goalPrompt, subject_id: subjectId }),
    });
    return handleResponse<any>(res);
  },

  async getApprovals(status?: string): Promise<ActionApprovalItem[]> {
    const url = status
      ? `${API_BASE}/agents/approvals?status=${encodeURIComponent(status)}`
      : `${API_BASE}/agents/approvals`;
    const res = await apiFetch(url);
    return handleResponse<ActionApprovalItem[]>(res);
  },

  async getApproval(id: number): Promise<ActionApprovalItem> {
    const res = await apiFetch(`${API_BASE}/agents/approvals/${id}`);
    return handleResponse<ActionApprovalItem>(res);
  },

  async decideApproval(
    id: number,
    decision: 'approve' | 'reject' | 'cancel',
    editedPreview?: Record<string, any>
  ): Promise<any> {
    const res = await apiFetch(`${API_BASE}/agents/approvals/${id}/approve`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ decision, edited_preview: editedPreview }),
    });
    return handleResponse<any>(res);
  },

  async cancelAgentRun(runId: number): Promise<any> {
    const res = await apiFetch(`${API_BASE}/agents/runs/${runId}/cancel`, {
      method: 'POST',
    });
    return handleResponse<any>(res);
  },

  // 11. Diagnostics & Health
  async getSystemDiagnostics(): Promise<SystemDiagnosticsData> {
    const res = await apiFetch(`${API_BASE}/diagnostics/system`);
    return handleResponse<SystemDiagnosticsData>(res);
  },

  async getHealthDiagnostics(): Promise<{ status: string; app_name: string; version: string; database_connected: boolean; vector_store_indexed_chunks: number }> {
    const res = await apiFetch(`${API_BASE}/diagnostics/health`);
    return handleResponse<any>(res);
  },

  async getActiveProviderFast(): Promise<{
    gemini: boolean;
    openai: boolean;
    offline: boolean;
    gemini_model: string;
    openai_model: string;
    preferred: string;
    active: string;
  }> {
    const res = await apiFetch(`${API_BASE}/providers`);
    return handleResponse(res);
  },

  async getProvidersTelemetry(refresh = false): Promise<ProviderTelemetry> {
    const url = refresh ? `${API_BASE}/providers/telemetry?refresh=true` : `${API_BASE}/providers/telemetry`;
    const res = await apiFetch(url);
    return handleResponse<ProviderTelemetry>(res);
  },

  async testProviderConnection(): Promise<{ provider_name: string; connected: boolean; detail: string; telemetry?: ProviderTelemetry }> {
    const res = await apiFetch(`${API_BASE}/providers/test`, { method: 'POST' });
    const json = await res.json();
    return json.data || json;
  },

  async configureProviders(data: {
    gemini_api_key?: string;
    gemini_model?: string;
    grok_api_key?: string;
    grok_model?: string;
    openai_api_key?: string;
    openai_model?: string;
    preferred_provider?: string;
  }): Promise<ProviderTelemetry> {
    const res = await apiFetch(`${API_BASE}/providers/configure`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(data),
    });
    const json = await res.json();
    if (!res.ok) {
      throw new Error(json.detail || json.message || 'Configuration failed.');
    }
    return json.data;
  },

  // 12. Conversations & Messages
  async getConversations(): Promise<Conversation[]> {
    const res = await apiFetch(`${API_BASE}/chat/conversations`);
    return handleResponse<Conversation[]>(res);
  },

  async createConversation(title?: string, subjectId?: number): Promise<Conversation> {
    const res = await apiFetch(`${API_BASE}/chat/conversations`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ title: title || 'New Conversation', subject_id: subjectId }),
    });
    return handleResponse<Conversation>(res);
  },

  async updateConversationTitle(convId: number, title: string): Promise<Conversation> {
    const res = await apiFetch(`${API_BASE}/chat/conversations/${convId}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ title }),
    });
    return handleResponse<Conversation>(res);
  },

  async deleteConversation(convId: number): Promise<{ deleted: boolean }> {
    const res = await apiFetch(`${API_BASE}/chat/conversations/${convId}`, {
      method: 'DELETE',
    });
    return handleResponse<{ deleted: boolean }>(res);
  },

  async getMessages(convId: number): Promise<Message[]> {
    const res = await apiFetch(`${API_BASE}/chat/conversations/${convId}/messages`);
    const msgs = await handleResponse<Message[]>(res);
    return msgs.map((m) => {
      let citations: CitationItem[] = [];
      if (m.citations_json) {
        try {
          citations = JSON.parse(m.citations_json);
        } catch {
          // ignore
        }
      }
      let attachments: ChatAttachmentItem[] = Array.isArray(m.attachments) ? m.attachments : [];
      if (attachments.length === 0 && m.tool_calls_json) {
        try {
          const parsed = JSON.parse(m.tool_calls_json);
          if (parsed && Array.isArray(parsed.attachments)) {
            attachments = parsed.attachments;
          }
        } catch {
          // ignore
        }
      }
      return { ...m, citations, attachments };
    });
  },

  async uploadChatAttachment(file: File): Promise<ChatAttachmentItem> {
    const form = new FormData();
    form.append('file', file, file.name);
    const res = await apiFetch(`${API_BASE}/chat/attachments`, {
      method: 'POST',
      body: form,
    });
    return handleResponse<ChatAttachmentItem>(res);
  },

  async deleteChatAttachment(attachmentId: string): Promise<void> {
    const res = await apiFetch(`${API_BASE}/chat/attachments/${encodeURIComponent(attachmentId)}`, {
      method: 'DELETE',
    });
    await handleResponse(res);
  },

  getAttachmentAbsoluteUrl(previewUrl: string): string {
    if (!previewUrl) return '';
    if (previewUrl.startsWith('http://') || previewUrl.startsWith('https://') || previewUrl.startsWith('blob:')) {
      return previewUrl;
    }
    const base = API_BASE.replace(/\/api\/v1$/, '');
    return `${base}${previewUrl.startsWith('/') ? previewUrl : `/${previewUrl}`}`;
  },

  async fetchChatAttachmentBlobUrl(previewUrl: string): Promise<string> {
    const fullUrl = this.getAttachmentAbsoluteUrl(previewUrl);
    const res = await apiFetch(fullUrl);
    if (!res.ok) {
      throw new Error(`Failed to load attachment (${res.status})`);
    }
    const blob = await res.blob();
    return URL.createObjectURL(blob);
  },

  async askQuestion(data: {
    question: string;
    conversation_id?: number;
    subject_id?: number;
    style?: string;
    attachment_ids?: string[];
  }): Promise<{
    answer: string;
    citations: CitationItem[];
    confidence_score: number;
    provider_used: string;
    model_used: string;
    is_fallback: boolean;
    conversation_id: number;
    attachments?: ChatAttachmentItem[];
  }> {
    const res = await apiFetch(`${API_BASE}/chat/ask`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(data),
    });
    return handleResponse(res);
  },

  // 13. Voice Assistant & Speech API
  async getVoiceCapabilities(): Promise<VoiceCapabilities> {
    const res = await apiFetch(`${API_BASE}/voice/capabilities`);
    return handleResponse<VoiceCapabilities>(res);
  },

  async transcribeAudio(
    audioBlob: Blob,
    filename = 'voice_recording.webm',
    options?: { language?: string; context_hint?: string }
  ): Promise<VoiceTranscribeResponse> {
    const form = new FormData();
    form.append('audio', audioBlob, filename);
    if (options?.language) form.append('language', options.language);
    if (options?.context_hint) form.append('context_hint', options.context_hint);

    const res = await apiFetch(`${API_BASE}/voice/transcribe`, {
      method: 'POST',
      body: form,
    });
    return handleResponse<VoiceTranscribeResponse>(res);
  },

  // 14. Multi-Student Authentication & Account Switching
  async registerAccount(data: {
    username: string;
    password: string;
    full_name?: string;
    email?: string;
    course?: string;
    branch?: string;
    year?: string;
    semester?: string;
  }): Promise<AuthUser> {
    const res = await apiFetch(`${API_BASE}/auth/register`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(data),
    });
    return handleResponse<AuthUser>(res);
  },

  async loginAccount(username: string, password: string): Promise<AuthTokenResponse> {
    const res = await apiFetch(`${API_BASE}/auth/login`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ username, password }),
    });
    const data = await handleResponse<AuthTokenResponse>(res);
    if (data?.access_token) {
      setAccessToken(data.access_token);
    }
    return data;
  },

  async logoutAccount(): Promise<void> {
    const controller = typeof AbortController !== 'undefined' ? new AbortController() : null;
    const timer = controller ? setTimeout(() => controller.abort(), 2500) : null;
    try {
      await apiFetch(`${API_BASE}/auth/logout`, {
        method: 'POST',
        signal: controller?.signal,
      });
    } catch {
      // Clear local session token cleanly even if server is slow/unreachable
    } finally {
      if (timer) clearTimeout(timer);
      setAccessToken(null);
    }
  },

  async getCurrentUser(): Promise<AuthUser> {
    const res = await apiFetch(`${API_BASE}/auth/me`);
    return handleResponse<AuthUser>(res);
  },

  async getAuthSession(): Promise<AuthSessionData | null> {
    const res = await apiFetch(`${API_BASE}/auth/session`);
    if (res.status === 401 || res.status === 403) {
      if (typeof window !== 'undefined') {
        try {
          window.localStorage.removeItem(TOKEN_STORAGE_KEY);
        } catch {
          // ignore storage errors
        }
      }
      return null;
    }
    return handleResponse<AuthSessionData>(res);
  },

  async listRegisteredUsers(): Promise<AuthUser[]> {
    const res = await apiFetch(`${API_BASE}/auth/users`);
    return handleResponse<AuthUser[]>(res);
  },

  // 15. Multi-Language Online Coding IDE
  async getCodeLanguages(): Promise<CodeLanguageSpec[]> {
    const res = await apiFetch(`${API_BASE}/code/languages`);
    return handleResponse<CodeLanguageSpec[]>(res);
  },

  async executeCode(payload: {
    language: string;
    code: string;
    stdin: string;
  }): Promise<CodeExecuteResponse> {
    const res = await apiFetch(`${API_BASE}/code/execute`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    const data = await handleResponse<CodeExecuteResponse>(res);
    if (data.engine_used === 'unavailable' && payload.language in BROWSER_WANDBOX_COMPILERS) {
      const direct = await executeViaBrowserWandbox(payload.language, payload.code, payload.stdin);
      if (direct) return direct;
    }
    return data;
  },

  async analyzeCodeStdin(payload: {
    language: string;
    code: string;
  }): Promise<CodeAnalyzeStdinResponse> {
    const res = await apiFetch(`${API_BASE}/code/analyze-stdin`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    return handleResponse<CodeAnalyzeStdinResponse>(res);
  },

  async runCodeInteractiveStep(payload: {
    language: string;
    code: string;
    inputs: string[];
  }): Promise<CodeInteractiveStepResponse> {
    const res = await apiFetch(`${API_BASE}/code/interactive-step`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    const data = await handleResponse<CodeInteractiveStepResponse>(res);
    if (data.engine_used === 'unavailable' && payload.language === 'python') {
      const direct = await runPythonInteractiveViaBrowserWandbox(payload.code, payload.inputs);
      if (direct) return direct;
    }
    return data;
  },

  getCodeInteractiveWsUrl(): string {
    if (typeof window !== 'undefined') {
      const host = window.location.hostname;
      if (host === 'localhost' || host === '127.0.0.1' || host === '::1') {
        const proto = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
        return `${proto}//${window.location.host}/api/v1/code/ws/interactive`;
      }
    }
    const base = ((import.meta as any).env?.VITE_API_URL || '').replace(/\/$/, '');
    const wsBase = base.replace(/^https:/, 'wss:').replace(/^http:/, 'ws:');
    return `${wsBase}/api/v1/code/ws/interactive`;
  },

  async runCodeTestCases(payload: {
    language: string;
    code: string;
    test_cases: CodeTestCaseItem[];
  }): Promise<CodeTestRunResponse> {
    const res = await apiFetch(`${API_BASE}/code/test-cases/run`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    const data = await handleResponse<CodeTestRunResponse>(res);
    if (
      data.engine_used === 'unavailable' &&
      payload.language in BROWSER_WANDBOX_COMPILERS &&
      payload.test_cases.length > 0
    ) {
      const results = [];
      let passedCount = 0;
      let compileError = '';
      let engineUsed = 'Wandbox Direct';
      for (const tc of payload.test_cases.slice(0, 10)) {
        const r = await executeViaBrowserWandbox(payload.language, payload.code, tc.input || '');
        if (!r) return data;
        engineUsed = r.engine_used;
        if (r.status === 'Compilation Error' && r.compile_output) {
          compileError = r.compile_output;
          results.push({
            id: tc.id,
            name: tc.name,
            input: tc.input,
            expected_output: tc.expected_output,
            actual_output: '',
            stderr: r.compile_output,
            passed: false,
            status: 'Compilation Error',
            time_ms: r.time_ms,
          });
          break;
        }
        const passed = r.ok && normalizeTestOutput(r.stdout) === normalizeTestOutput(tc.expected_output);
        if (passed) passedCount += 1;
        results.push({
          id: tc.id,
          name: tc.name,
          input: tc.input,
          expected_output: tc.expected_output,
          actual_output: r.stdout,
          stderr: r.stderr || r.compile_output,
          passed,
          status: passed ? 'Passed' : r.ok ? 'Wrong Answer' : r.status,
          time_ms: r.time_ms,
        });
      }
      return {
        language: payload.language,
        engine_used: engineUsed,
        passed_count: passedCount,
        total_count: results.length,
        compile_error: compileError,
        results,
      };
    }
    return data;
  },

  async getCodePrograms(language?: string): Promise<CodeProgramItem[]> {
    const url = language
      ? `${API_BASE}/code/programs?language=${encodeURIComponent(language)}`
      : `${API_BASE}/code/programs`;
    const res = await apiFetch(url);
    return handleResponse<CodeProgramItem[]>(res);
  },

  async createCodeProgram(payload: {
    title: string;
    language: string;
    code: string;
    stdin: string;
    companion_html?: string;
    test_cases: CodeTestCaseItem[];
    last_output?: string;
    last_status?: string;
  }): Promise<CodeProgramItem> {
    const res = await apiFetch(`${API_BASE}/code/programs`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    return handleResponse<CodeProgramItem>(res);
  },

  async updateCodeProgram(
    id: number,
    payload: Partial<{
      title: string;
      language: string;
      code: string;
      stdin: string;
      companion_html: string;
      test_cases: CodeTestCaseItem[];
      last_output: string;
      last_status: string;
    }>
  ): Promise<CodeProgramItem> {
    const res = await apiFetch(`${API_BASE}/code/programs/${id}`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    return handleResponse<CodeProgramItem>(res);
  },

  async deleteCodeProgram(id: number): Promise<void> {
    const res = await apiFetch(`${API_BASE}/code/programs/${id}`, {
      method: 'DELETE',
    });
    await handleResponse(res);
  },

  // 15. Academic Calendar & Section Timetable
  async getCalendarEvents(params?: {
    semester?: string;
    event_type?: string;
  }): Promise<CalendarEventItem[]> {
    const qs = new URLSearchParams();
    if (params?.semester) qs.set('semester', params.semester);
    if (params?.event_type) qs.set('event_type', params.event_type);
    const suffix = qs.toString() ? `?${qs.toString()}` : '';
    const res = await apiFetch(`${API_BASE}/calendar/events${suffix}`);
    return handleResponse<CalendarEventItem[]>(res);
  },

  async createCalendarEvent(data: {
    semester: string;
    title: string;
    event_type: string;
    start_date: string;
    end_date?: string;
    notes?: string;
  }): Promise<CalendarEventItem> {
    const res = await apiFetch(`${API_BASE}/calendar/events`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(data),
    });
    return handleResponse<CalendarEventItem>(res);
  },

  async updateCalendarEvent(
    id: number,
    data: Partial<{
      semester: string;
      title: string;
      event_type: string;
      start_date: string;
      end_date: string;
      notes: string;
    }>
  ): Promise<CalendarEventItem> {
    const res = await apiFetch(`${API_BASE}/calendar/events/${id}`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(data),
    });
    return handleResponse<CalendarEventItem>(res);
  },

  async deleteCalendarEvent(id: number): Promise<void> {
    const res = await apiFetch(`${API_BASE}/calendar/events/${id}`, {
      method: 'DELETE',
    });
    await handleResponse<null>(res);
  },

  async downloadCalendarIcs(semester?: string): Promise<void> {
    const suffix = semester ? `?semester=${encodeURIComponent(semester)}` : '';
    const res = await apiFetch(`${API_BASE}/calendar/events/export-ics${suffix}`);
    if (!res.ok) throw new Error('Failed to export calendar file.');
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'academic-calendar.ics';
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  },

  async getTimetableSlots(params?: {
    semester?: string;
    section?: string;
    day_of_week?: string;
  }): Promise<TimetableSlotItem[]> {
    const qs = new URLSearchParams();
    if (params?.semester) qs.set('semester', params.semester);
    if (params?.section) qs.set('section', params.section);
    if (params?.day_of_week) qs.set('day_of_week', params.day_of_week);
    const suffix = qs.toString() ? `?${qs.toString()}` : '';
    const res = await apiFetch(`${API_BASE}/calendar/timetable${suffix}`);
    return handleResponse<TimetableSlotItem[]>(res);
  },

  async createTimetableSlot(data: {
    semester: string;
    section: string;
    day_of_week: string;
    period_number: number;
    start_time: string;
    end_time: string;
    subject_name: string;
    subject_code?: string;
    faculty?: string;
    room?: string;
    slot_type: string;
  }): Promise<TimetableSlotItem> {
    const res = await apiFetch(`${API_BASE}/calendar/timetable`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(data),
    });
    return handleResponse<TimetableSlotItem>(res);
  },

  async updateTimetableSlot(
    id: number,
    data: Partial<{
      semester: string;
      section: string;
      day_of_week: string;
      period_number: number;
      start_time: string;
      end_time: string;
      subject_name: string;
      subject_code: string;
      faculty: string;
      room: string;
      slot_type: string;
    }>
  ): Promise<TimetableSlotItem> {
    const res = await apiFetch(`${API_BASE}/calendar/timetable/${id}`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(data),
    });
    return handleResponse<TimetableSlotItem>(res);
  },

  async deleteTimetableSlot(id: number): Promise<void> {
    const res = await apiFetch(`${API_BASE}/calendar/timetable/${id}`, {
      method: 'DELETE',
    });
    await handleResponse<null>(res);
  },

  async importCalendarFile(
    file: File,
    opts: { semester: string; replace_semester?: boolean }
  ): Promise<{ imported_count: number; skipped_count: number; filename: string }> {
    const fd = new FormData();
    fd.append('file', file);
    fd.append('semester', opts.semester);
    fd.append('replace_semester', String(Boolean(opts.replace_semester)));
    const res = await apiFetch(`${API_BASE}/calendar/events/import-file`, {
      method: 'POST',
      body: fd,
    });
    return handleResponse(res);
  },

  async importTimetableFile(
    file: File,
    opts: { semester: string; section: string; replace_section?: boolean }
  ): Promise<{ imported_count: number; skipped_count: number; filename: string }> {
    const fd = new FormData();
    fd.append('file', file);
    fd.append('semester', opts.semester);
    fd.append('section', opts.section);
    fd.append('replace_section', String(Boolean(opts.replace_section)));
    const res = await apiFetch(`${API_BASE}/calendar/timetable/import-file`, {
      method: 'POST',
      body: fd,
    });
    return handleResponse(res);
  },

  async importTimetableCsv(data: {
    csv_text: string;
    default_semester: string;
    default_section: string;
    replace_section?: boolean;
  }): Promise<{ imported_count: number; skipped_count: number; errors: string[] }> {
    const res = await apiFetch(`${API_BASE}/calendar/timetable/import-csv`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(data),
    });
    return handleResponse(res);
  },

  async getCalendarSummary(section?: string): Promise<CalendarSummaryData> {
    const now = new Date();
    const localIso = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}-${String(
      now.getDate()
    ).padStart(2, '0')}`;
    const qs = new URLSearchParams({ today_override: localIso });
    if (section) qs.set('section', section);
    const res = await apiFetch(`${API_BASE}/calendar/summary?${qs.toString()}`);
    return handleResponse<CalendarSummaryData>(res);
  },

  // 16. Code Battle (Timed CodeChef-Style Contests & Anti-Copy Mode)
  async getCodeBattleCatalog(): Promise<CodeBattleCatalog> {
    const res = await apiFetch(`${API_BASE}/code-battle/catalog`);
    return handleResponse<CodeBattleCatalog>(res);
  },

  async startCodeBattle(payload: {
    num_problems: number;
    difficulty: 'low' | 'medium' | 'high';
    language: string;
    include_online: boolean;
    generation_mode: 'smart_mix' | 'ai_online';
    anti_copy_enabled: boolean;
    custom_time_minutes?: number;
  }): Promise<CodeBattleAttemptDetail> {
    const res = await apiFetch(`${API_BASE}/code-battle/attempts/start`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    return handleResponse<CodeBattleAttemptDetail>(res);
  },

  async getCodeBattleHistory(): Promise<CodeBattleAttemptSummary[]> {
    const res = await apiFetch(`${API_BASE}/code-battle/attempts`);
    return handleResponse<CodeBattleAttemptSummary[]>(res);
  },

  async getCodeBattleDetail(attemptId: number): Promise<CodeBattleAttemptDetail> {
    const res = await apiFetch(`${API_BASE}/code-battle/attempts/${attemptId}`);
    return handleResponse<CodeBattleAttemptDetail>(res);
  },

  async saveCodeBattleDraft(
    attemptId: number,
    payload: { problem_id: number; language: string; code: string }
  ): Promise<{ saved: boolean }> {
    const res = await apiFetch(`${API_BASE}/code-battle/attempts/${attemptId}/draft`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    return handleResponse<{ saved: boolean }>(res);
  },

  async logCodeBattleIntegrity(
    attemptId: number,
    payload: { event_type: string; detail?: string }
  ): Promise<{ recorded: boolean; integrity_status: string; counts: Record<string, number> }> {
    const res = await apiFetch(`${API_BASE}/code-battle/attempts/${attemptId}/integrity`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    return handleResponse(res);
  },

  async runCodeBattleSample(
    attemptId: number,
    payload: { problem_id: number; language: string; code: string }
  ): Promise<CodeBattleSampleRunResponse> {
    const res = await apiFetch(`${API_BASE}/code-battle/attempts/${attemptId}/run-sample`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    return handleResponse<CodeBattleSampleRunResponse>(res);
  },

  async submitCodeBattle(
    attemptId: number,
    payload: { solutions: Record<string, { language: string; code: string }>; timed_out?: boolean }
  ): Promise<CodeBattleAttemptDetail> {
    const res = await apiFetch(`${API_BASE}/code-battle/attempts/${attemptId}/submit`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    return handleResponse<CodeBattleAttemptDetail>(res);
  },

  async analyzeCodeBattleProblem(
    attemptId: number,
    problemId: number
  ): Promise<{ analysis: string; model_used: string }> {
    const res = await apiFetch(`${API_BASE}/code-battle/attempts/${attemptId}/analyze-problem`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ problem_id: problemId }),
    });
    return handleResponse<{ analysis: string; model_used: string }>(res);
  },

  async getCodeBattleLeaderboard(): Promise<CodeBattleLeaderboardRow[]> {
    const res = await apiFetch(`${API_BASE}/code-battle/leaderboard`);
    return handleResponse<CodeBattleLeaderboardRow[]>(res);
  },
};
