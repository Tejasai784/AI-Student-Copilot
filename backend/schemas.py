"""Pydantic v2 schemas for API requests, responses, and standard envelopes."""
from __future__ import annotations

from typing import Generic, TypeVar, Optional, List, Any, Dict
from datetime import datetime, date, timezone
from pydantic import BaseModel, Field, ConfigDict, field_serializer

T = TypeVar("T")


class ApiResponse(BaseModel, Generic[T]):
    """Standard API response envelope."""
    success: bool = True
    data: Optional[T] = None
    error: Optional[str] = None
    message: Optional[str] = None


# ============================================================================
# Auth & User Schemas
# ============================================================================

class UserRegisterRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=50)
    email: Optional[str] = None
    password: str = Field(..., min_length=6, max_length=100)
    full_name: Optional[str] = None
    course: Optional[str] = Field(default=None, max_length=120)
    branch: Optional[str] = Field(default=None, max_length=120)
    year: Optional[str] = Field(default=None, max_length=60)
    semester: Optional[str] = Field(default=None, max_length=60)


class UserLoginRequest(BaseModel):
    username: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    refresh_token: Optional[str] = None
    expires_in: int
    user: Optional[UserResponse] = None


class UserResponse(BaseModel):
    id: int
    username: str
    email: Optional[str] = None
    full_name: Optional[str] = None
    role: str
    is_active: bool
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)



class AuthSessionProfile(BaseModel):
    name: str
    course: str
    branch: str
    year: str
    semester: str

    model_config = ConfigDict(from_attributes=True)



class AuthSessionResponse(BaseModel):
    user: UserResponse
    profile: Optional[AuthSessionProfile] = None


class ProfileUpdateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    course: str = Field(..., min_length=1, max_length=100)
    branch: str = "Computer Science"
    year: str = "3rd Year"
    semester: str = "6th Semester"


class ProfileResponse(BaseModel):
    id: int
    name: str
    course: str
    branch: str
    year: str
    semester: str
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)



# ============================================================================
# Subjects & Syllabus Schemas
# ============================================================================

class TopicResponse(BaseModel):
    id: int
    subject_id: int
    unit_number: int
    topic_name: str
    is_completed: bool

    model_config = ConfigDict(from_attributes=True)



class TopicCreateRequest(BaseModel):
    unit_number: int = Field(1, ge=1, le=20)
    topic_name: str = Field(..., min_length=1, max_length=255)


class SubjectCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=150)
    code: str = Field(..., min_length=1, max_length=50)
    semester: str = Field(..., min_length=1, max_length=50)
    description: Optional[str] = None


class SubjectResponse(BaseModel):
    id: int
    name: str
    code: str
    semester: str
    description: Optional[str] = None
    topics_count: int = 0
    completed_topics: int = 0
    progress_percentage: float = 0.0

    model_config = ConfigDict(from_attributes=True)



# ============================================================================
# Documents & RAG Schemas
# ============================================================================

class DocumentResponse(BaseModel):
    id: int
    filename: str
    file_size: int
    subject_id: int
    unit_number: Optional[int] = None
    topic_name: Optional[str] = None
    document_type: str
    status: str
    total_pages: int
    total_chunks: int
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)



class DocumentChunkResponse(BaseModel):
    id: int
    document_id: int
    subject_id: int
    unit_number: Optional[int]
    page_number: int
    chunk_index: int
    content: str
    char_count: int

    model_config = ConfigDict(from_attributes=True)



class DocumentStatusResponse(BaseModel):
    document_id: int
    status: str
    error_message: Optional[str] = None
    total_pages: int = 0
    total_chunks: int = 0

    model_config = ConfigDict(from_attributes=True)



class ValidatedCitationResponse(BaseModel):
    source_id: str
    vector_id: str
    document_id: Optional[int] = None
    document_name: Optional[str] = None
    page_number: Any = 1
    chunk_index: int = 0
    topic_name: str = "General"
    score: float = 0.0
    user_id: Optional[int] = None
    char_count: int = 0
    excerpt: str = ""
    is_valid: bool = True
    is_cited: bool = True


class DocumentSearchResponse(BaseModel):
    query: str
    total_results: int
    chunks: List[Dict[str, Any]]
    citations: List[ValidatedCitationResponse]
    user_id: Optional[int] = None


# ============================================================================
# Chat & Tutor Schemas
# ============================================================================

class CitationItem(BaseModel):
    document_name: str
    page_number: Optional[int] = 1
    excerpt: str = ""
    chunk_id: Optional[str] = None
    source_type: str = "document"  # "document" | "web"
    url: Optional[str] = None
    title: Optional[str] = None
    domain: Optional[str] = None


class ChatAttachmentItem(BaseModel):
    id: str
    filename: str
    kind: str  # "image" | "document"
    content_type: str
    size_bytes: int
    preview_url: str
    total_pages: int = 0
    char_count: int = 0
    is_scanned_pdf: bool = False


class ChatQueryRequest(BaseModel):
    question: str = ""
    subject_id: Optional[int] = None
    difficulty: str = "medium"
    style: str = "Simple explanation"
    conversation_id: Optional[int] = None
    attachment_ids: List[str] = Field(default_factory=list)
    preferred_provider: Optional[str] = None
    agent_mode: Optional[bool] = None
    auto_approve: Optional[bool] = None


class ChatQueryResponse(BaseModel):
    answer: str
    citations: List[CitationItem] = []
    confidence_score: float = 0.85
    provider_used: str = "offline"
    model_used: str = "local"
    is_fallback: bool = False
    context_chunks_used: int = 0
    conversation_id: Optional[int] = None
    attachments: List[ChatAttachmentItem] = Field(default_factory=list)
    agent_run_id: Optional[int] = None
    lifecycle_state: Optional[str] = None
    approval_required: bool = False
    approval_id: Optional[int] = None
    approval_summary: Optional[str] = None
    affected_utilities: List[str] = Field(default_factory=list)
    approval_preview: Optional[Dict[str, Any]] = None
    tool_calls: List[Dict[str, Any]] = Field(default_factory=list)


class ChatStreamRequest(BaseModel):
    question: str = ""
    subject_id: Optional[int] = None
    style: str = "Simple explanation"
    conversation_id: Optional[int] = None
    attachment_ids: List[str] = Field(default_factory=list)
    preferred_provider: Optional[str] = None
    agent_mode: Optional[bool] = None
    auto_approve: Optional[bool] = None


class ConversationCreateRequest(BaseModel):
    title: Optional[str] = "New Conversation"
    subject_id: Optional[int] = None


class ConversationUpdateRequest(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)


class ConversationResponse(BaseModel):
    id: int
    title: str
    subject_id: Optional[int] = None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)



class MessageResponse(BaseModel):
    id: int
    conversation_id: int
    role: str
    content: str
    agent_name: Optional[str] = None
    tool_calls_json: Optional[str] = None
    citations_json: Optional[str] = None
    attachments: List[ChatAttachmentItem] = Field(default_factory=list)
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)



# ============================================================================
# Goals & Autonomous Execution Schemas
# ============================================================================

class GoalCreateRequest(BaseModel):
    prompt: str = Field(..., min_length=5)
    subject_id: Optional[int] = None


class GoalResponse(BaseModel):
    id: int
    title: str
    objective: str
    subject_id: Optional[int] = None
    deadline: Optional[datetime] = None
    priority: int = 1
    status: str = "ACTIVE"
    progress_percentage: float = 0.0
    tasks_count: int = 0
    completed_tasks_count: int = 0
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)



class TaskResponse(BaseModel):
    id: int
    goal_id: Optional[int] = None
    order_index: int
    title: str
    description: Optional[str] = None
    agent_assigned: str
    effort_estimate_minutes: int
    status: str
    result_summary: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)



# ============================================================================
# Study Plans & Quizzes
# ============================================================================

class PlanGenerateRequest(BaseModel):
    subject_id: Optional[int] = None
    horizon: str = "weekly"
    exam_focus: Optional[str] = None
    daily_minutes: int = 45


class StudyTaskResponse(BaseModel):
    id: int
    plan_id: int
    subject_id: Optional[int] = None
    title: str
    task_type: str
    topic_name: Optional[str] = None
    unit_number: Optional[int] = None
    scheduled_date: date
    duration_minutes: int
    priority: int
    status: str
    notes: Optional[str] = None
    completed_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)



class StudyPlanResponse(BaseModel):
    id: int
    title: str
    horizon: str
    status: str
    exam_focus: Optional[str] = None
    notes: Optional[str] = None
    tasks: List[StudyTaskResponse] = []
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)



class QuizGenerateRequest(BaseModel):
    subject_id: Optional[int] = None
    unit_number: Optional[int] = None
    topic_name: Optional[str] = None
    num_questions: int = Field(5, ge=1, le=30)
    difficulty: str = "medium"
    exam_kind: str = "practice"
    question_types: Optional[List[str]] = None
    time_limit_seconds: Optional[int] = None
    preferred_provider: Optional[str] = None


class ExamQuestionResponse(BaseModel):
    id: int
    order_index: int
    question_type: str
    question_text: str
    options: Optional[List[str]] = None
    max_marks: float
    difficulty: str
    topic_name: Optional[str] = None
    unit_number: Optional[int] = None
    explanation: Optional[str] = None


class ExamAttemptResponse(BaseModel):
    id: int
    title: str
    exam_kind: str
    subject_id: Optional[int] = None
    difficulty: str
    status: str
    total_score: float
    max_score: float
    accuracy: float
    grounded: bool
    questions: List[ExamQuestionResponse] = []
    started_at: datetime
    submitted_at: Optional[datetime] = None


class QuizSubmitRequest(BaseModel):
    answers: Dict[int, str]  # question_id -> user_answer


# ============================================================================
# Memory & Analytics Schemas
# ============================================================================

class MemoryCreateRequest(BaseModel):
    key: str = Field(..., min_length=1, max_length=150)
    value: str = Field(..., min_length=1)
    memory_type: str = "preference"
    confidence: float = 1.0
    importance: int = Field(3, ge=1, le=5)


class MemoryResponse(BaseModel):
    id: int
    memory_type: str
    key: str
    value: str
    confidence: float
    importance: int
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)



class ProviderDiagnosticsResponse(BaseModel):
    gemini_configured: bool
    gemini_connection: str
    active_provider: str
    active_model: str
    fallback_models: List[str] = []
    openai_configured: bool = False
    openai_connection: str = "NOT CONFIGURED"


# ============================================================================
# Academic Calendar & Section Timetable Schemas
# ============================================================================

class CalendarEventCreateRequest(BaseModel):
    semester: str = Field("Current Semester", min_length=1, max_length=60)
    title: str = Field(..., min_length=1, max_length=200)
    event_type: str = "EVENT"
    start_date: date
    end_date: Optional[date] = None
    notes: Optional[str] = None


class CalendarEventUpdateRequest(BaseModel):
    semester: Optional[str] = Field(None, min_length=1, max_length=60)
    title: Optional[str] = Field(None, min_length=1, max_length=200)
    event_type: Optional[str] = None
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    notes: Optional[str] = None


class CalendarEventResponse(BaseModel):
    id: int
    semester: str
    title: str
    event_type: str
    start_date: date
    end_date: Optional[date] = None
    notes: Optional[str] = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)



class TimetableSlotCreateRequest(BaseModel):
    semester: str = Field("Current Semester", min_length=1, max_length=60)
    section: str = Field("Section A", min_length=1, max_length=40)
    day_of_week: str
    period_number: int = Field(1, ge=1, le=12)
    start_time: str = Field(..., min_length=4, max_length=10)
    end_time: str = Field(..., min_length=4, max_length=10)
    subject_name: str = Field(..., min_length=1, max_length=150)
    subject_code: Optional[str] = Field(None, max_length=40)
    faculty: Optional[str] = Field(None, max_length=120)
    room: Optional[str] = Field(None, max_length=80)
    slot_type: str = "LECTURE"


class TimetableSlotUpdateRequest(BaseModel):
    semester: Optional[str] = Field(None, min_length=1, max_length=60)
    section: Optional[str] = Field(None, min_length=1, max_length=40)
    day_of_week: Optional[str] = None
    period_number: Optional[int] = Field(None, ge=1, le=12)
    start_time: Optional[str] = Field(None, min_length=4, max_length=10)
    end_time: Optional[str] = Field(None, min_length=4, max_length=10)
    subject_name: Optional[str] = Field(None, min_length=1, max_length=150)
    subject_code: Optional[str] = Field(None, max_length=40)
    faculty: Optional[str] = Field(None, max_length=120)
    room: Optional[str] = Field(None, max_length=80)
    slot_type: Optional[str] = None


class TimetableSlotResponse(BaseModel):
    id: int
    semester: str
    section: str
    day_of_week: str
    period_number: int
    start_time: str
    end_time: str
    subject_name: str
    subject_code: Optional[str] = None
    faculty: Optional[str] = None
    room: Optional[str] = None
    slot_type: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)



class TimetableCsvImportRequest(BaseModel):
    csv_text: str = Field(..., min_length=5, max_length=50000)
    default_semester: str = Field("Current Semester", min_length=1, max_length=60)
    default_section: str = Field("Section A", min_length=1, max_length=40)
    replace_section: bool = False


class CalendarSummaryResponse(BaseModel):
    today_date: date
    today_day: str
    next_exam: Optional[Dict[str, Any]] = None
    upcoming_events: List[CalendarEventResponse] = []
    today_classes: List[TimetableSlotResponse] = []
    semesters: List[str] = []
    sections: List[str] = []


# ============================================================================
# Autonomous Study Agent 3.0 — Sessions, Reminders & Hybrid Approvals
# ============================================================================

class AgentV3RunRequest(BaseModel):
    query: str = Field(..., min_length=2)
    subject_id: Optional[int] = None
    conversation_id: Optional[int] = None
    preferred_provider: Optional[str] = None
    auto_approve: Optional[bool] = None


class ApprovalDecisionRequest(BaseModel):
    decision: str = Field("approve", description="approve | reject | cancel")
    edited_preview: Optional[Dict[str, Any]] = None


class ActionApprovalResponse(BaseModel):
    id: int
    approval_key: str
    agent_run_id: Optional[int] = None
    conversation_id: Optional[int] = None
    summary: str
    affected_utilities: List[str] = []
    preview: Dict[str, Any] = {}
    status: str
    execution_result: Optional[Dict[str, Any]] = None
    created_at: datetime
    decided_at: Optional[datetime] = None


class StudySessionResponse(BaseModel):
    id: int
    plan_id: Optional[int] = None
    goal_id: Optional[int] = None
    subject_id: Optional[int] = None
    topic_name: str
    unit_number: Optional[int] = None
    session_date: date
    start_time: str
    end_time: str
    duration_minutes: int
    status: str
    source: str
    notes: Optional[str] = None
    completed_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)



class StudySessionUpdateRequest(BaseModel):
    status: Optional[str] = None
    session_date: Optional[date] = None
    start_time: Optional[str] = None
    end_time: Optional[str] = None
    duration_minutes: Optional[int] = Field(None, ge=15, le=600)
    notes: Optional[str] = None


class ReminderResponse(BaseModel):
    id: int
    study_session_id: Optional[int] = None
    study_task_id: Optional[int] = None
    calendar_event_id: Optional[int] = None
    title: str
    remind_at: datetime
    channel: str
    status: str
    created_at: datetime

    @field_serializer("remind_at", "created_at")
    def _serialize_utc(self, dt: datetime) -> str:
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")

    model_config = ConfigDict(from_attributes=True)



class ReminderUpdateRequest(BaseModel):
    status: str = Field(..., description="PENDING | SENT | DISMISSED | ACKNOWLEDGED")

# ============================================================================
# Multi-Language Online Coding IDE Schemas
# ============================================================================

class CodeTestCaseItem(BaseModel):
    id: str = Field(default="tc-1", max_length=40)
    name: str = Field(default="Sample Test", max_length=100)
    input: str = Field(default="", max_length=16000)
    expected_output: str = Field(default="", max_length=16000)


class CodeExecuteRequest(BaseModel):
    language: str = Field(..., min_length=1, max_length=30)
    code: str = Field(..., max_length=65000)
    stdin: str = Field(default="", max_length=16000)


class CodeExecuteResponse(BaseModel):
    ok: bool
    language: str
    engine_used: str
    status: str  # Accepted | Compilation Error | Runtime Error | Time Limit Exceeded | Preview Ready | Error
    stdout: str = ""
    stderr: str = ""
    compile_output: str = ""
    exit_code: int = 0
    time_ms: float = 0.0
    memory_kb: Optional[float] = None
    is_preview: bool = False


class CodeTestRunRequest(BaseModel):
    language: str = Field(..., min_length=1, max_length=30)
    code: str = Field(..., max_length=65000)
    test_cases: List[CodeTestCaseItem] = Field(default_factory=list, max_length=10)


class CodeTestCaseResult(BaseModel):
    id: str
    name: str
    input: str
    expected_output: str
    actual_output: str = ""
    stderr: str = ""
    passed: bool = False
    status: str = "Error"
    time_ms: float = 0.0


class CodeTestRunResponse(BaseModel):
    language: str
    engine_used: str
    passed_count: int = 0
    total_count: int = 0
    compile_error: str = ""
    results: List[CodeTestCaseResult] = Field(default_factory=list)


class CodeProgramCreateRequest(BaseModel):
    title: str = Field(..., min_length=1, max_length=160)
    language: str = Field(..., min_length=1, max_length=30)
    code: str = Field(default="", max_length=65000)
    stdin: str = Field(default="", max_length=16000)
    companion_html: Optional[str] = Field(default=None, max_length=65000)
    test_cases: List[CodeTestCaseItem] = Field(default_factory=list, max_length=10)
    last_output: Optional[str] = Field(default=None, max_length=32000)
    last_status: Optional[str] = Field(default=None, max_length=50)


class CodeProgramUpdateRequest(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=160)
    language: Optional[str] = Field(default=None, min_length=1, max_length=30)
    code: Optional[str] = Field(default=None, max_length=65000)
    stdin: Optional[str] = Field(default=None, max_length=16000)
    companion_html: Optional[str] = Field(default=None, max_length=65000)
    test_cases: Optional[List[CodeTestCaseItem]] = Field(default=None, max_length=10)
    last_output: Optional[str] = Field(default=None, max_length=32000)
    last_status: Optional[str] = Field(default=None, max_length=50)


class CodeStdinPromptItem(BaseModel):
    label: str = ""
    raw_literal: bool = False


class CodeAnalyzeStdinRequest(BaseModel):
    language: str = Field(..., min_length=1, max_length=30)
    code: str = Field(..., max_length=65000)


class CodeAnalyzeStdinResponse(BaseModel):
    language: str
    needs_stdin: bool = False
    prompts: List[CodeStdinPromptItem] = Field(default_factory=list)
    has_loop_input: bool = False
    local_interactive_available: bool = False
    supports_remote_step: bool = False


class CodeInteractiveStepRequest(BaseModel):
    language: str = Field(..., min_length=1, max_length=30)
    code: str = Field(..., max_length=65000)
    inputs: List[str] = Field(default_factory=list, max_length=50)


class CodeInteractiveStepResponse(BaseModel):
    ok: bool
    language: str
    engine_used: str
    status: str
    waiting_for_input: bool = False
    prompt: str = ""
    stdout: str = ""
    stderr: str = ""
    compile_output: str = ""
    exit_code: int = 0
    time_ms: float = 0.0


class CodeProgramResponse(BaseModel):
    id: int
    title: str
    language: str
    code: str
    stdin: str = ""
    companion_html: Optional[str] = None
    test_cases: List[CodeTestCaseItem] = Field(default_factory=list)
    last_output: Optional[str] = None
    last_status: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)
