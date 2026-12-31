export interface AuthUser {
  id: number;
  username: string;
  email?: string;
  full_name?: string;
  role: string;
  is_active: boolean;
  created_at: string;
}

export interface AuthTokenResponse {
  access_token: string;
  token_type: string;
  refresh_token?: string;
  expires_in: number;
  user?: AuthUser;
}

export interface AuthSessionData {
  user: AuthUser;
  profile?: StudentProfile | null;
}

export interface CodeTestCaseItem {
  id: string;
  name: string;
  input: string;
  expected_output: string;
}

export interface CodeLanguageSpec {
  id: string;
  label: string;
  version_label: string;
  monaco_language: string;
  extension: string;
  mode: 'execute' | 'preview';
  starter_code: string;
  default_stdin: string;
  companion_html?: string;
  local_interactive?: boolean;
  sample_test_cases: CodeTestCaseItem[];
}

export interface CodeStdinPromptItem {
  label: string;
  raw_literal: boolean;
}

export interface CodeAnalyzeStdinResponse {
  language: string;
  needs_stdin: boolean;
  prompts: CodeStdinPromptItem[];
  has_loop_input: boolean;
  local_interactive_available: boolean;
  supports_remote_step: boolean;
}

export interface CodeInteractiveStepResponse {
  ok: boolean;
  language: string;
  engine_used: string;
  status: string;
  waiting_for_input: boolean;
  prompt: string;
  stdout: string;
  stderr: string;
  compile_output: string;
  exit_code: number;
  time_ms: number;
}

export interface CodeExecuteResponse {
  ok: boolean;
  language: string;
  engine_used: string;
  status: string;
  stdout: string;
  stderr: string;
  compile_output: string;
  exit_code: number;
  time_ms: number;
  memory_kb?: number | null;
  is_preview: boolean;
}

export interface CodeTestCaseResult {
  id: string;
  name: string;
  input: string;
  expected_output: string;
  actual_output: string;
  stderr: string;
  passed: boolean;
  status: string;
  time_ms: number;
}

export interface CodeTestRunResponse {
  language: string;
  engine_used: string;
  passed_count: number;
  total_count: number;
  compile_error: string;
  results: CodeTestCaseResult[];
}

export interface CodeProgramItem {
  id: number;
  title: string;
  language: string;
  code: string;
  stdin: string;
  companion_html?: string | null;
  test_cases: CodeTestCaseItem[];
  last_output?: string | null;
  last_status?: string | null;
  created_at: string;
  updated_at: string;
}

export interface StudentProfile {
  id?: number;
  name: string;
  course: string;
  branch: string;
  year: string;
  semester: string;
}

export interface StudentSettingsData {
  preferred_provider?: string;
  default_answer_style?: string;
  default_difficulty?: string;
  preferred_session_minutes?: number;
  weekly_study_hours?: number;
  timezone?: string;
  daily_max_study_hours?: number;
  preferred_study_windows_json?: string | null;
  auto_approve_routine_writes?: boolean;
  theme?: string;
}

export interface SyllabusTopic {
  id: number;
  subject_id?: number;
  unit_number: number;
  topic_name: string;
  is_completed: boolean;
  difficulty?: string;
  estimated_hours?: number;
}

export interface Subject {
  id: number;
  name: string;
  code: string;
  semester: string;
  description?: string;
  color?: string;
  topics_count?: number;
  completed_topics?: number;
  progress_percentage?: number;
  topics?: SyllabusTopic[];
  documents_count?: number;
}

export interface DocumentItem {
  id: number;
  filename: string;
  original_filename?: string;
  file_size?: number;
  size_kb?: number;
  file_type?: string;
  document_type?: string;
  status: 'UPLOADING' | 'PROCESSING' | 'INDEXING' | 'READY' | 'FAILED';
  total_pages: number;
  total_chunks: number;
  pages?: number;
  chunks?: number;
  subject_id: number;
  error_message?: string;
  created_at: string;
}

export interface DocumentChunkItem {
  id: number;
  document_id: number;
  chunk_index: number;
  page_number: number;
  content: string;
  token_count?: number;
  metadata_json?: string;
}

export interface DocumentSearchResult {
  query: string;
  total_results: number;
  chunks: Array<{
    id: number;
    document_id: number;
    document_name: string;
    page_number: number;
    content: string;
    similarity_score: number;
  }>;
  citations: Array<{
    document_name: string;
    page_number: number;
    excerpt: string;
    chunk_id?: string;
  }>;
  user_id?: number;
}

export interface Task {
  id: number;
  goal_id?: number;
  title: string;
  description?: string;
  status: 'PENDING' | 'IN_PROGRESS' | 'COMPLETED' | 'BLOCKED';
  scheduled_date?: string;
  priority?: number;
  effort_minutes?: number;
  subject_id?: number;
  agent_assigned?: string;
}

export interface Goal {
  id: number;
  title: string;
  objective: string;
  status: string;
  progress_percentage: number;
  deadline?: string;
  tasks_count: number;
  completed_tasks_count: number;
  tasks?: Task[];
  created_at?: string;
}

export interface CitationItem {
  document_name: string;
  page_number?: number;
  excerpt: string;
  chunk_id?: string;
  source_type?: 'document' | 'web';
  url?: string;
  title?: string;
  domain?: string;
}

export interface AgentStepTrace {
  step_id: number;
  agent_name: string;
  action_description: string;
  stage: string;
  tool_used?: string;
  duration_ms?: number;
  details?: Record<string, any>;
  timestamp: string;
}

export interface ChatAttachmentItem {
  id: string;
  filename: string;
  kind: 'image' | 'document';
  content_type: string;
  size_bytes: number;
  preview_url: string;
  total_pages?: number;
  char_count?: number;
  is_scanned_pdf?: boolean;
}

export interface AgentToolCallSummary {
  tool: string;
  status?: string;
  execution_time_ms?: number;
  arguments?: Record<string, any>;
}

export interface AgentPlanPreview {
  ok?: boolean;
  feasible?: boolean;
  subject_id?: number;
  subject_name?: string;
  requested_hours?: number;
  planned_hours?: number;
  planned_minutes?: number;
  horizon_days?: number;
  timezone?: string;
  daily_max_study_hours?: number;
  conflict_reason?: string;
  resolution_options?: string[];
  topic_allocations?: Array<{
    topic_name: string;
    unit_number?: number;
    allocated_hours: number;
    allocated_minutes: number;
    is_weak?: boolean;
  }>;
  sessions?: Array<{
    subject_id?: number;
    topic_name: string;
    unit_number?: number;
    session_date: string;
    start_time: string;
    end_time: string;
    duration_minutes: number;
    status?: string;
  }>;
  tasks?: Array<{
    title: string;
    scheduled_date: string;
    duration_minutes: number;
  }>;
  reminders?: Array<{
    title: string;
    remind_at: string;
  }>;
  reschedules?: Array<{
    session_id: number;
    topic_name: string;
    old_date: string;
    old_time: string;
    new_date: string;
    new_start_time: string;
    new_end_time: string;
    duration_minutes: number;
  }>;
  missed_count?: number;
}

export interface AgentTimelineEvent {
  type: string;
  state?: string;
  tool?: string;
  ok?: boolean;
  message?: string;
  timestamp: string;
}

export interface Message {
  id: number;
  conversation_id: number;
  role: 'user' | 'assistant' | 'system';
  content: string;
  agent_name?: string;
  tool_calls_json?: string;
  citations_json?: string;
  created_at: string;
  citations?: CitationItem[];
  attachments?: ChatAttachmentItem[];
  agent_run_id?: number;
  lifecycle_state?: string;
  approval_required?: boolean;
  approval_id?: number;
  approval_summary?: string;
  affected_utilities?: string[];
  approval_preview?: AgentPlanPreview;
  verification?: Record<string, any>;
  tool_calls?: AgentToolCallSummary[];
  timeline?: AgentTimelineEvent[];
}

export interface Conversation {
  id: number;
  title: string;
  subject_id?: number;
  created_at: string;
  updated_at: string;
}

export interface DashboardSummary {
  student_name: string;
  course: string;
  year: string;
  semester: string;
  branch: string;
  total_subjects: number;
  total_topics: number;
  completed_topics: number;
  study_progress: number;
  total_materials: number;
  upcoming_exams: number;
  quiz_accuracy: number;
  weak_topics: Array<{ topic_name: string; failure_rate?: number; priority?: string }>;
  pending_tasks_today: number;
  total_attempts: number;
}

export interface QuizQuestion {
  id: number;
  order_index: number;
  question_type: string;
  question_text: string;
  options?: string[];
  max_marks: number;
  difficulty: string;
  topic_name?: string;
  explanation?: string | null;
  correct_answer?: string | null;
}

export interface QuizAnswer {
  question_id: number;
  user_answer: string;
  is_correct: boolean;
  score: number;
  max_marks: number;
  explanation?: string;
  model_answer?: string;
  improvement_suggestions?: string;
}

export interface QuizAttempt {
  id: number;
  subject_id?: number;
  unit_number?: number;
  topic_name?: string;
  exam_kind: string;
  status: string;
  total_marks: number;
  user_marks: number;
  percentage: number;
  questions_count: number;
  grounded?: boolean;
  time_spent_seconds?: number;
  time_limit_minutes?: number;
  created_at: string;
  questions?: QuizQuestion[];
  answers?: QuizAnswer[];
}

export interface StudyTaskItem {
  id: number;
  plan_id?: number;
  subject_id?: number;
  topic_name: string;
  task_type: string;
  title: string;
  scheduled_date: string;
  duration_minutes: number;
  status: 'PENDING' | 'IN_PROGRESS' | 'COMPLETED';
  priority: number;
}

export interface StudyPlanItem {
  id: number;
  title: string;
  horizon: string;
  status: string;
  exam_focus?: string;
  notes?: string;
  tasks: StudyTaskItem[];
  created_at: string;
}

export interface PerformanceData {
  total_exams: number;
  average_percentage: number;
  total_questions_answered: number;
  accuracy_rate: number;
  subject_breakdown?: Array<{
    subject_id: number;
    subject_name: string;
    attempts: number;
    avg_score: number;
  }>;
  daily_trend?: Array<{
    date: string;
    score: number;
    exams_count: number;
  }>;
}

export interface WeakTopic {
  topic_name: string;
  subject_name?: string;
  subject_id?: number;
  failure_rate: number;
  attempts_count: number;
  priority: 'HIGH' | 'MEDIUM' | 'LOW';
  recommended_action?: string;
}

export interface KnowledgeMapData {
  nodes?: Array<{ id: string; name: string; type: string; mastery: number }>;
  links?: Array<{ source: string; target: string; relationship: string }>;
  mastery_percentage?: number;
  subjects?: Array<{
    id: number;
    name: string;
    mastery: number;
    topics: Array<{ name: string; mastery: number }>;
  }>;
}

export interface ReadinessReport {
  student_name: string;
  subject_name: string;
  overall_readiness_score: number;
  strengths?: string[];
  weaknesses?: string[];
  recommendations?: string[];
  markdown_report: string;
  html_report?: string;
  generated_at?: string;
}

export interface MemoryItem {
  id: number;
  key: string;
  value: string;
  memory_type: string;
  confidence: number;
  importance: number;
  created_at: string;
}

export interface ToolCallItem {
  id: number;
  tool_name: string;
  status: string;
  execution_time_ms: number;
  tool_input?: string;
  tool_output?: string;
  created_at?: string;
}

export interface AgentRunItem {
  id: number;
  agent_name: string;
  input_query: string;
  status: string;
  lifecycle_state?: string;
  correlation_id?: string;
  state_history?: Array<{ state: string; timestamp: string; note?: string }>;
  verification?: Record<string, any> | null;
  output_preview?: string;
  output_result?: string;
  tool_calls_count?: number;
  started_at?: string;
  finished_at?: string;
  plan_json?: string;
  execution_trace_json?: string;
  error_message?: string;
  tool_calls?: ToolCallItem[];
}

export interface StudySessionItem {
  id: number;
  plan_id?: number | null;
  goal_id?: number | null;
  subject_id?: number | null;
  topic_name: string;
  unit_number?: number | null;
  session_date: string;
  start_time: string;
  end_time: string;
  duration_minutes: number;
  status: string;
  source: string;
  notes?: string | null;
  completed_at?: string | null;
}

export interface StudyHoursSummary {
  total_sessions: number;
  planned_hours: number;
  completed_hours: number;
  missed_hours: number;
  remaining_hours: number;
  completed_minutes: number;
  missed_minutes: number;
  remaining_minutes: number;
  missed_session_ids: number[];
}

export interface ReminderItem {
  id: number;
  study_session_id?: number | null;
  study_task_id?: number | null;
  calendar_event_id?: number | null;
  title: string;
  remind_at: string;
  channel: string;
  status: string;
  created_at: string;
}

export interface ActionApprovalItem {
  id: number;
  approval_key: string;
  agent_run_id?: number | null;
  conversation_id?: number | null;
  summary: string;
  affected_utilities: string[];
  preview: AgentPlanPreview;
  status: 'PENDING' | 'APPROVED' | 'EXECUTED' | 'REJECTED' | 'FAILED';
  execution_result?: Record<string, any> | null;
  created_at: string;
  decided_at?: string | null;
}

export interface SystemDiagnosticsData {
  documents_count: number;
  subjects_count: number;
  document_chunks_count: number;
  vector_store_count: number;
  upload_storage_bytes: number;
  upload_storage_mb: number;
  database_url_masked: string;
  database_engine?: string;
  vector_store_engine?: string;
}

export interface VoiceCapabilities {
  cloud_stt_available: boolean;
  preferred_cloud_stt: 'gemini' | 'openai' | 'none';
  max_file_size_mb: number;
  supported_formats: string[];
  tts_strategy: string;
  providers: {
    gemini_audio: { available: boolean; model: string };
    openai_whisper: { available: boolean; model: string };
    browser_web_speech: { available: boolean; description?: string };
  };
}

export interface VoiceTranscribeResponse {
  transcript: string;
  provider: string;
  model: string;
  mime_type: string;
  language: string;
  bytes_processed: number;
}

export interface ProviderTelemetry {
  gemini: {
    configured: boolean;
    model: string;
    connection: string;
    detail: string;
  };
  grok?: {
    configured: boolean;
    model: string;
    connection: string;
    detail?: string;
  };
  openai: {
    configured: boolean;
    model: string;
    connection: string;
    detail?: string;
  };
  active_provider: string;
  preferred_provider?: string;
}

export type CalendarEventType = 'CLASSWORK' | 'EXAM' | 'HOLIDAY' | 'LAB' | 'DEADLINE' | 'EVENT';
export type TimetableSlotType = 'LECTURE' | 'LAB' | 'TUTORIAL' | 'BREAK';

export interface CalendarEventItem {
  id: number;
  semester: string;
  title: string;
  event_type: CalendarEventType;
  start_date: string;
  end_date?: string | null;
  notes?: string | null;
  created_at: string;
}

export interface TimetableSlotItem {
  id: number;
  semester: string;
  section: string;
  day_of_week: string;
  period_number: number;
  start_time: string;
  end_time: string;
  subject_name: string;
  subject_code?: string | null;
  faculty?: string | null;
  room?: string | null;
  slot_type: TimetableSlotType;
  created_at: string;
}

export interface CalendarSummaryData {
  today_date: string;
  today_day: string;
  next_exam?: {
    id: number;
    title: string;
    event_type: CalendarEventType;
    semester: string;
    start_date: string;
    end_date: string;
    days_remaining: number;
  } | null;
  upcoming_events: CalendarEventItem[];
  today_classes: TimetableSlotItem[];
  semesters: string[];
  sections: string[];
}

export type CodeBattleDifficulty = 'low' | 'medium' | 'high';

export interface CodeBattleChecklistItem {
  difficulty: CodeBattleDifficulty;
  topic: string;
  title: string;
  problem_code: string;
  runnable: boolean;
  solved: boolean;
}

export interface CodeBattleCatalog {
  total_problems: number;
  by_difficulty: Record<CodeBattleDifficulty, number>;
  by_source: Record<string, number>;
  difficulty_meta: Record<
    CodeBattleDifficulty,
    { label: string; points: number; minutes_per_problem: number; description: string }
  >;
  languages: Array<{
    id: string;
    label: string;
    version_label: string;
    monaco_language: string;
    extension: string;
  }>;
  checklist_total: number;
  checklist_items: CodeBattleChecklistItem[];
  user_stats: {
    battles_completed: number;
    problems_solved: number;
    best_score: number;
    avg_accuracy: number;
  };
}

export interface CodeBattleSampleCase {
  input: string;
  expected_output: string;
  explanation?: string;
}

export interface CodeBattleProblem {
  id: number;
  code: string;
  title: string;
  difficulty: CodeBattleDifficulty;
  topic: string;
  source: string;
  source_label: string;
  source_url?: string | null;
  points: number;
  time_limit_ms: number;
  memory_limit_mb: number;
  recommended_minutes: number;
  statement: string;
  input_format: string;
  output_format: string;
  constraints: string;
  sample_cases: CodeBattleSampleCase[];
  hidden_case_count: number;
  total_case_count: number;
  starter_templates: Record<string, string>;
  complexity_hint?: string | null;
  editorial_hint?: string | null;
}

export interface CodeBattleTestResult {
  index: number;
  name: string;
  is_sample: boolean;
  passed: boolean;
  status: string;
  time_ms: number;
  input?: string;
  expected_output?: string;
  actual_output?: string;
  expected_preview?: string;
  actual_preview?: string;
  stderr?: string;
  diagnosis?: string;
}

export interface CodeBattleSampleRunResponse {
  problem_id: number;
  language: string;
  engine_used: string;
  passed_count: number;
  total_count: number;
  compile_error: string;
  results: CodeBattleTestResult[];
}

export interface CodeBattleSubmission {
  id: number;
  problem_id: number;
  language: string;
  code: string;
  verdict: string;
  passed_cases: number;
  total_cases: number;
  score: number;
  max_score: number;
  time_ms: number;
  compile_output: string;
  stderr: string;
  error_analysis: string;
  test_results: CodeBattleTestResult[];
  submitted_at?: string | null;
}

export interface CodeBattleAttemptSummary {
  id: number;
  title: string;
  difficulty: CodeBattleDifficulty;
  num_problems: number;
  language: string;
  generation_mode: string;
  anti_copy_enabled: boolean;
  status: 'IN_PROGRESS' | 'SUBMITTED' | 'EXPIRED';
  total_score: number;
  max_score: number;
  accuracy: number;
  solved_count: number;
  duration_seconds: number;
  time_limit_seconds: number;
  integrity_status: 'CLEAN' | 'WARNING' | 'FLAGGED';
  tab_switch_count: number;
  copy_block_count: number;
  paste_block_count: number;
  started_at?: string | null;
  submitted_at?: string | null;
}

export interface CodeBattleAttemptDetail {
  id: number;
  title: string;
  difficulty: CodeBattleDifficulty;
  num_problems: number;
  language: string;
  include_online: boolean;
  generation_mode: string;
  anti_copy_enabled: boolean;
  time_limit_seconds: number;
  remaining_seconds: number;
  started_at?: string | null;
  deadline_at?: string | null;
  submitted_at?: string | null;
  duration_seconds: number;
  status: 'IN_PROGRESS' | 'SUBMITTED' | 'EXPIRED';
  total_score: number;
  max_score: number;
  accuracy: number;
  solved_count: number;
  integrity_status: 'CLEAN' | 'WARNING' | 'FLAGGED';
  integrity_counts: {
    tab_switches: number;
    window_blurs: number;
    copy_blocks: number;
    paste_blocks: number;
    large_paste_bursts: number;
    fullscreen_exits: number;
  };
  integrity_events: Array<{
    id: number;
    event_type: string;
    detail?: string | null;
    created_at?: string | null;
  }>;
  drafts: Record<string, { language: string; code: string }>;
  problems: CodeBattleProblem[];
  submissions: CodeBattleSubmission[];
}

export interface CodeBattleLeaderboardRow {
  rank: number;
  username: string;
  battles: number;
  total_points: number;
  avg_accuracy: number;
  total_solved: number;
}
