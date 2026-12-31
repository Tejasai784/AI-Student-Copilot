"""Pydantic Input and Output Schemas for Safe Agent Tools."""
from __future__ import annotations

from typing import Optional, Dict, Any, List
from pydantic import BaseModel, Field, ConfigDict


class BaseToolArgs(BaseModel):
    model_config = ConfigDict(extra="ignore")


class BaseToolOutput(BaseModel):
    ok: bool
    error: Optional[str] = None
    execution_time_ms: float = 0.0
    summary: Optional[str] = None


# ============================================================================
# Individual Tool Argument Schemas
# ============================================================================

class CalculatorInput(BaseToolArgs):
    expression: str = Field(..., min_length=1, description="Mathematical expression to evaluate (e.g., '25 * 4 + sqrt(144)').")


class PythonSandboxInput(BaseToolArgs):
    code: str = Field(..., min_length=1, description="Python source code to execute safely.")
    timeout_seconds: float = Field(3.0, ge=0.5, le=30.0, description="Max execution duration in seconds.")


class DocumentReaderInput(BaseToolArgs):
    document_id: Optional[int] = Field(1, description="ID of the document to inspect.")
    page_number: Optional[int] = Field(None, description="Optional specific page number to retrieve.")
    max_pages: int = Field(5, ge=1, le=50, description="Maximum number of pages to read.")


class SemanticSearchInput(BaseToolArgs):
    query: str = Field(..., min_length=1, description="Natural language search query.")
    top_k: int = Field(4, ge=1, le=20, description="Maximum number of chunks to retrieve.")
    subject_id: Optional[int] = Field(None, description="Optional subject ID filter.")
    unit_number: Optional[int] = Field(None, description="Optional unit number filter.")


class TabularReaderInput(BaseToolArgs):
    file_path: str = Field(..., min_length=1, description="Path to CSV or tabular file.")
    preview_rows: int = Field(5, ge=1, le=100, description="Number of sample rows to preview.")
    max_rows: Optional[int] = Field(None, description="Alias for preview_rows.")

    def model_post_init(self, __context: Any) -> None:
        if self.max_rows is not None:
            self.preview_rows = self.max_rows


class WebResearchInput(BaseToolArgs):
    query: str = Field(..., min_length=1, description="Topic or query to research.")
    max_results: int = Field(3, ge=1, le=10, description="Number of articles/summaries to return.")
    num_results: Optional[int] = Field(None, description="Alias for max_results.")

    def model_post_init(self, __context: Any) -> None:
        if self.num_results is not None:
            self.max_results = self.num_results


class QuizGeneratorInput(BaseToolArgs):
    topic: str = Field("General", description="Topic for the generated quiz questions.")
    num_questions: int = Field(3, ge=1, le=20, description="Number of questions to generate.")
    count: Optional[int] = Field(None, description="Alias for num_questions.")
    difficulty: str = Field("medium", description="Difficulty level: easy, medium, hard.")
    subject_id: Optional[int] = Field(None, description="Target subject ID (optional).")

    def model_post_init(self, __context: Any) -> None:
        if self.count is not None:
            self.num_questions = self.count


class ReportGeneratorInput(BaseToolArgs):
    subject_name: str = Field("Course Material", description="Subject title, e.g. 'Python Programming'.")
    readiness_score: float = Field(85.0, ge=0.0, le=100.0, description="Calculated student readiness percentage.")
    weak_topics: Optional[List[str]] = Field(None, description="List of topics requiring revision.")
    subject_id: Optional[int] = Field(None, description="Target subject ID (optional).")


class TaskManagerInput(BaseToolArgs):
    action: str = Field("list_goals", description="Action to perform: list_goals, get_goal, create_subtask, complete_task.")
    goal_id: Optional[int] = Field(None, description="Goal ID (for get_goal or create_subtask).")
    task_id: Optional[int] = Field(None, description="Task ID (for complete_task).")
    task_title: Optional[str] = Field(None, description="Title when creating a subtask.")
    title: Optional[str] = Field(None, description="Alias for task_title.")
    subject_id: Optional[int] = Field(None, description="Optional subject ID.")

    def model_post_init(self, __context: Any) -> None:
        if self.title is not None and not self.task_title:
            self.task_title = self.title


# ============================================================================
# Autonomous Study Agent 3.0 Academic & Scheduling Tool Schemas
# ============================================================================

class EmptyToolArgs(BaseToolArgs):
    pass


class SubjectLookupInput(BaseToolArgs):
    subject_id: Optional[int] = Field(None, description="Numeric subject ID if known.")
    subject_name: Optional[str] = Field(None, description="Subject name or code (e.g., 'DBMS', 'OS').")


class AvailableHoursInput(BaseToolArgs):
    start_date: Optional[str] = Field(None, description="ISO start date (YYYY-MM-DD); defaults to today.")
    horizon_days: int = Field(7, ge=1, le=30, description="Number of days to inspect.")
    daily_max_hours: Optional[float] = Field(None, ge=0.5, le=16.0, description="Optional daily max hours override.")


class GenerateStudyPlanInput(BaseToolArgs):
    subject_id: Optional[int] = Field(None, description="Numeric subject ID.")
    subject_name: Optional[str] = Field(None, description="Subject name or code (e.g., 'DBMS').")
    target_hours: float = Field(10.0, gt=0.0, le=120.0, description="Exact total study hours required.")
    horizon_days: int = Field(7, ge=1, le=30, description="Planning window in days.")
    start_date: Optional[str] = Field(None, description="ISO start date (YYYY-MM-DD); defaults to today.")
    daily_max_hours: Optional[float] = Field(None, ge=0.5, le=16.0, description="Optional daily study limit override.")


class DistributeHoursInput(BaseToolArgs):
    subject_id: Optional[int] = Field(None, description="Subject ID to load syllabus topics for.")
    subject_name: Optional[str] = Field(None, description="Subject name or code.")
    target_hours: float = Field(..., gt=0.0, le=120.0, description="Target hours to split across topics.")


class PrioritizeTopicsInput(BaseToolArgs):
    subject_id: Optional[int] = Field(None, description="Subject ID.")
    subject_name: Optional[str] = Field(None, description="Subject name or code.")


class CheckScheduleConflictsInput(BaseToolArgs):
    sessions: List[Dict[str, Any]] = Field(..., description="Candidate study session objects with session_date, start_time, end_time.")
    horizon_days: int = Field(7, ge=1, le=30, description="Horizon days to inspect timetable commitments.")
    start_date: Optional[str] = Field(None, description="Optional ISO start date.")
    daily_max_hours: Optional[float] = Field(None, ge=0.5, le=16.0, description="Daily max hours limit.")


class ValidateStudyPlanInput(BaseToolArgs):
    sessions: List[Dict[str, Any]] = Field(..., description="Proposed study sessions to validate.")
    target_hours: float = Field(..., gt=0.0, le=120.0, description="Requested target hours.")
    horizon_days: int = Field(7, ge=1, le=30, description="Horizon window in days.")
    daily_max_hours: Optional[float] = Field(None, ge=0.5, le=16.0, description="Daily max study hours.")


class RemainingHoursInput(BaseToolArgs):
    subject_id: Optional[int] = Field(None, description="Optional subject ID filter.")
    plan_id: Optional[int] = Field(None, description="Optional study plan ID filter.")


class CreateStudyPlanWriteInput(BaseToolArgs):
    subject_id: Optional[int] = Field(None, description="Subject ID.")
    subject_name: Optional[str] = Field(None, description="Subject name/code.")
    title: Optional[str] = Field(None, description="Plan title.")
    target_hours: float = Field(..., gt=0.0, le=120.0, description="Target study hours.")
    horizon_days: int = Field(7, ge=1, le=30, description="Days window.")
    sessions: List[Dict[str, Any]] = Field(default_factory=list, description="Pre-validated session objects to persist.")
    goal_id: Optional[int] = Field(None, description="Optional linked goal ID.")


class CreateStudySessionsWriteInput(BaseToolArgs):
    sessions: List[Dict[str, Any]] = Field(..., min_length=1, description="List of study sessions to save.")
    plan_id: Optional[int] = Field(None, description="Optional linked StudyPlan ID.")
    goal_id: Optional[int] = Field(None, description="Optional linked Goal ID.")


class UpdateStudySessionWriteInput(BaseToolArgs):
    session_id: int = Field(..., ge=1, description="ID of StudySession to update.")
    status: Optional[str] = Field(None, description="SCHEDULED, COMPLETED, MISSED, CANCELLED, RESCHEDULED.")
    session_date: Optional[str] = Field(None, description="New YYYY-MM-DD date.")
    start_time: Optional[str] = Field(None, description="New HH:MM start time.")
    end_time: Optional[str] = Field(None, description="New HH:MM end time.")
    duration_minutes: Optional[int] = Field(None, ge=15, le=600, description="Duration in minutes.")
    notes: Optional[str] = Field(None, description="Session notes.")


class CreateTasksWriteInput(BaseToolArgs):
    subject_id: Optional[int] = Field(None, description="Subject ID.")
    plan_id: Optional[int] = Field(None, description="Optional StudyPlan ID.")
    goal_id: Optional[int] = Field(None, description="Optional Goal ID.")
    goal_title: Optional[str] = Field(None, description="Title if creating a linked goal.")
    tasks: List[Dict[str, Any]] = Field(..., min_length=1, description="Task items with title, day_number, topic_name, estimated_minutes, scheduled_date.")


class UpdateTasksWriteInput(BaseToolArgs):
    task_id: Optional[int] = Field(None, ge=1, description="StudyTask ID.")
    goal_task_id: Optional[int] = Field(None, ge=1, description="GoalTask ID.")
    is_completed: bool = Field(True, description="Completion boolean.")
    scheduled_date: Optional[str] = Field(None, description="Optional new YYYY-MM-DD date.")


class CreateRemindersWriteInput(BaseToolArgs):
    reminders: List[Dict[str, Any]] = Field(..., min_length=1, description="Reminder items with title, remind_at, message, subject_id, session_id.")


class UpdateGoalProgressWriteInput(BaseToolArgs):
    goal_id: Optional[int] = Field(None, ge=1, description="Goal ID to recompute and sync.")


class MarkSessionCompletedWriteInput(BaseToolArgs):
    session_id: int = Field(..., ge=1, description="StudySession ID to mark COMPLETED.")
    notes: Optional[str] = Field(None, description="Completion notes.")


class RescheduleMissedInput(BaseToolArgs):
    session_id: Optional[int] = Field(None, ge=1, description="Specific missed StudySession ID; defaults to latest missed/overdue session.")
    subject_id: Optional[int] = Field(None, description="Optional subject filter.")
    horizon_days: int = Field(7, ge=1, le=21, description="Search window in days for replacement slots.")
    apply_changes: bool = Field(False, description="When True (and approved), persists rescheduled slot and updates linked task/reminder.")


class RecommendQuizInput(BaseToolArgs):
    subject_id: Optional[int] = Field(None, description="Subject ID.")
    subject_name: Optional[str] = Field(None, description="Subject name/code.")
    topic_name: Optional[str] = Field(None, description="Specific topic; defaults to top weak topic.")
    num_questions: int = Field(5, ge=1, le=20, description="Number of questions to generate/recommend.")
    difficulty: str = Field("medium", description="easy, medium, hard.")


class GenerateMockTestInput(BaseToolArgs):
    subject_id: Optional[int] = Field(None, description="Subject ID.")
    subject_name: Optional[str] = Field(None, description="Subject name/code.")
    duration_minutes: int = Field(45, ge=10, le=180, description="Mock exam duration in minutes.")
    question_count: int = Field(10, ge=3, le=50, description="Total number of exam questions.")
    create_exam_record: bool = Field(False, description="When True (approved write), creates an UpcomingExam / mock entry.")


class UpdateStudyRecommendationsInput(BaseToolArgs):
    subject_id: Optional[int] = Field(None, description="Optional subject ID.")
    focus_topic: Optional[str] = Field(None, description="Optional topic to prioritize in memory & recommendations.")


# ============================================================================
# Connected Application Utility Tool Schemas (Code Battle, IDE, Calendar, Calc, Materials)
# ============================================================================

class CodeBattleCatalogInput(BaseToolArgs):
    pass


class CodeBattleStartInput(BaseToolArgs):
    num_problems: int = Field(2, ge=1, le=6, description="Number of coding problems (1-6).")
    difficulty: str = Field("low", description="Contest difficulty: low, medium, or high.")
    language: str = Field("python", description="Default programming language (python, c, cpp, java, javascript, rust, go, php).")
    include_online: bool = Field(True, description="Blend online classic problems alongside checklist problems.")
    generation_mode: str = Field("smart_mix", description="smart_mix or ai_online.")
    anti_copy_enabled: bool = Field(True, description="Enable anti-copy focus mode during the contest.")
    custom_time_minutes: Optional[int] = Field(None, ge=5, le=240, description="Optional custom duration in minutes.")


class CodeBattleHistoryInput(BaseToolArgs):
    limit: int = Field(10, ge=1, le=50, description="Maximum items to return.")


class ListSavedProgramsInput(BaseToolArgs):
    language: Optional[str] = Field(None, description="Optional language filter (e.g., python, cpp, sql, html).")
    limit: int = Field(20, ge=1, le=100, description="Maximum programs to return.")


class SaveCodeProgramInput(BaseToolArgs):
    title: str = Field(..., min_length=1, max_length=160, description="Descriptive title for the saved program.")
    language: str = Field("python", description="Language ID (python, c, cpp, java, javascript, html, css, rust, go, php, sql).")
    code: str = Field(..., min_length=1, description="Complete source code to save into Code IDE.")
    stdin: str = Field("", description="Optional default custom input (stdin or SQL setup script).")
    companion_html: Optional[str] = Field(None, description="Optional companion HTML when saving CSS.")
    test_cases: List[Dict[str, Any]] = Field(default_factory=list, description="Optional sample test cases.")


class RunCodeIdeInput(BaseToolArgs):
    language: str = Field("python", description="Language ID (python, c, cpp, java, javascript, html, css, rust, go, php, sql).")
    code: str = Field(..., min_length=1, description="Complete source code to compile/execute.")
    stdin: str = Field("", description="Optional stdin input or SQL setup script.")


class GetCalendarEventsInput(BaseToolArgs):
    semester: Optional[str] = Field(None, description="Optional semester filter.")
    event_type: Optional[str] = Field(None, description="Optional type filter (CLASSWORK, EXAM, HOLIDAY, LAB, DEADLINE, EVENT).")


class AddCalendarEventInput(BaseToolArgs):
    title: str = Field(..., min_length=1, max_length=200, description="Event title.")
    event_type: str = Field("EVENT", description="CLASSWORK, EXAM, HOLIDAY, LAB, DEADLINE, or EVENT.")
    start_date: str = Field(..., description="ISO start date YYYY-MM-DD.")
    end_date: Optional[str] = Field(None, description="Optional ISO end date YYYY-MM-DD.")
    semester: str = Field("Current Semester", max_length=60, description="Semester label.")
    notes: Optional[str] = Field(None, description="Optional details or notes.")


class DeleteByIdInput(BaseToolArgs):
    record_id: int = Field(..., ge=1, description="Numeric ID of the record to delete.")


class AddTimetableSlotInput(BaseToolArgs):
    day_of_week: str = Field(..., description="Monday through Saturday.")
    start_time: str = Field(..., description="24-hour HH:MM start time (e.g., 09:00).")
    end_time: str = Field(..., description="24-hour HH:MM end time (e.g., 09:45).")
    subject_name: str = Field(..., min_length=1, max_length=150, description="Course or period title.")
    subject_code: Optional[str] = Field(None, max_length=40, description="Optional short code.")
    period_number: int = Field(1, ge=1, le=12, description="Period index (1-12).")
    faculty: Optional[str] = Field(None, max_length=120, description="Faculty name (optional).")
    room: Optional[str] = Field(None, max_length=80, description="Room label (optional).")
    slot_type: str = Field("LECTURE", description="LECTURE, LAB, TUTORIAL, or BREAK.")
    semester: str = Field("Current Semester", max_length=60, description="Semester label.")
    section: str = Field("Section A", max_length=40, description="Section label.")


class ScientificCalcInput(BaseToolArgs):
    operation: str = Field(
        "eval",
        description="Operation: eval, linear, quadratic, matrix_add, matrix_mul, matrix_det, matrix_inv, matrix_transpose, stats, base_convert.",
    )
    expression: Optional[str] = Field(None, description="Math expression for eval (e.g., 'sin(30) + nCr(5,2) + sqrt(16)').")
    angle_mode: str = Field("DEG", description="Angle mode for trig/inverse trig: DEG or RAD.")
    coefficients: Optional[List[float]] = Field(None, description="For linear [a, b] (ax+b=0) or quadratic [a, b, c] (ax^2+bx+c=0).")
    matrix_a: Optional[List[List[float]]] = Field(None, description="First numeric matrix as list of rows.")
    matrix_b: Optional[List[List[float]]] = Field(None, description="Second numeric matrix (for matrix_add or matrix_mul).")
    values: Optional[List[float]] = Field(None, description="Numeric dataset for stats.")
    value: Optional[str] = Field(None, description="Integer value string for base_convert (e.g., '255' or '1010').")
    from_base: int = Field(10, description="Source base (2, 8, 10, 16).")
    to_base: int = Field(2, description="Target base (2, 8, 10, 16).")


class ListMaterialsInput(BaseToolArgs):
    subject_id: Optional[int] = Field(None, description="Optional subject ID filter.")
    limit: int = Field(30, ge=1, le=100, description="Maximum documents to return.")


