from typing import Optional, List, Dict, Any
from sqlalchemy.orm import Session
from sqlalchemy import func, or_
from database.models import (
    StudentProfile, Subject, SyllabusTopic, Document, DocumentChunk,
    User, Conversation, Message, Goal, Task, AgentRun, ToolCall,
    Memory, Evaluation, ProgressRecord
)
from backend.logging_config import logger

# ============================================================================
# Student Profile CRUD
# ============================================================================

def _scope_user(query, column, user_id: Optional[int]):
    """Applies strict per-student scoping when user_id is provided (allowing legacy NULL rows for user 1)."""
    if user_id is None:
        return query
    if user_id == 1:
        return query.filter(or_(column == 1, column.is_(None)))
    return query.filter(column == user_id)


def get_student_profile(db: Session, user_id: Optional[int] = None) -> Optional[StudentProfile]:
    """Retrieves the student profile scoped to user_id when provided."""
    q = _scope_user(db.query(StudentProfile), StudentProfile.user_id, user_id)
    return q.order_by(StudentProfile.id.asc()).first()

def create_or_update_student_profile(
    db: Session,
    name: str,
    course: str,
    branch: str,
    year: str,
    semester: str,
    user_id: Optional[int] = None,
) -> StudentProfile:
    """Creates or updates the student's academic profile."""
    profile = get_student_profile(db, user_id=user_id)
    if profile:
        profile.name = name.strip()
        profile.course = course.strip()
        profile.branch = branch.strip()
        profile.year = year.strip()
        profile.semester = semester.strip()
        if user_id is not None and profile.user_id is None:
            profile.user_id = user_id
        logger.info(f"Updated student profile: {profile.name}")
    else:
        profile = StudentProfile(
            user_id=user_id,
            name=name.strip(),
            course=course.strip(),
            branch=branch.strip(),
            year=year.strip(),
            semester=semester.strip()
        )
        db.add(profile)
        logger.info(f"Created new student profile: {profile.name}")
    
    db.flush()
    return profile

# ============================================================================
# Subject CRUD
# ============================================================================

def get_subjects(db: Session, user_id: Optional[int] = None) -> List[Subject]:
    """Returns registered subjects ordered by name (optionally scoped by user_id)."""
    q = _scope_user(db.query(Subject), Subject.user_id, user_id)
    return q.order_by(Subject.name.asc()).all()

def get_subject_by_id(db: Session, subject_id: int) -> Optional[Subject]:
    """Finds a subject by its primary key."""
    return db.query(Subject).filter(Subject.id == subject_id).first()

def get_subject_by_code(db: Session, code: str, user_id: Optional[int] = None) -> Optional[Subject]:
    """Finds a subject by code (case-insensitive)."""
    q = _scope_user(db.query(Subject), Subject.user_id, user_id)
    return q.filter(func.lower(Subject.code) == code.strip().lower()).first()

def create_subject(
    db: Session,
    name: str,
    code: str,
    semester: str,
    description: Optional[str] = None,
    user_id: Optional[int] = None,
) -> Subject:
    """Creates a new subject."""
    subject = Subject(
        user_id=user_id,
        name=name.strip(),
        code=code.strip().upper(),
        semester=semester.strip(),
        description=description.strip() if description else None
    )
    db.add(subject)
    db.flush()
    logger.info(f"Created subject: {subject.name} ({subject.code})")
    return subject

def update_subject(
    db: Session,
    subject_id: int,
    name: str,
    code: str,
    semester: str,
    description: Optional[str] = None
) -> Optional[Subject]:
    """Updates an existing subject."""
    subject = get_subject_by_id(db, subject_id)
    if not subject:
        return None
    subject.name = name.strip()
    subject.code = code.strip().upper()
    subject.semester = semester.strip()
    subject.description = description.strip() if description else None
    db.flush()
    logger.info(f"Updated subject {subject_id}: {subject.name}")
    return subject

def delete_subject(db: Session, subject_id: int) -> bool:
    """Deletes a subject and its associated topics (via cascade)."""
    subject = get_subject_by_id(db, subject_id)
    if not subject:
        return False
    db.delete(subject)
    db.flush()
    logger.info(f"Deleted subject ID {subject_id}")
    return True

# ============================================================================
# Syllabus Topic CRUD
# ============================================================================

def get_topics_by_subject(db: Session, subject_id: int) -> List[SyllabusTopic]:
    """Returns topics for a given subject ordered by unit number and id."""
    return db.query(SyllabusTopic).filter(
        SyllabusTopic.subject_id == subject_id
    ).order_by(SyllabusTopic.unit_number.asc(), SyllabusTopic.id.asc()).all()

def add_topic(
    db: Session,
    subject_id: int,
    unit_number: int,
    topic_name: str
) -> SyllabusTopic:
    """Adds a single topic to a subject."""
    topic = SyllabusTopic(
        subject_id=subject_id,
        unit_number=unit_number,
        topic_name=topic_name.strip()
    )
    db.add(topic)
    db.flush()
    logger.info(f"Added topic '{topic.topic_name}' (Unit {unit_number}) to subject {subject_id}")
    return topic

def bulk_add_topics(
    db: Session,
    subject_id: int,
    topics_data: List[Dict[str, Any]]
) -> List[SyllabusTopic]:
    """Adds multiple topics to a subject."""
    created_topics = []
    for item in topics_data:
        topic = SyllabusTopic(
            subject_id=subject_id,
            unit_number=int(item.get("unit_number", 1)),
            topic_name=item["topic_name"].strip(),
            is_completed=bool(item.get("is_completed", False))
        )
        db.add(topic)
        created_topics.append(topic)
    db.flush()
    logger.info(f"Bulk added {len(created_topics)} topics to subject {subject_id}")
    return created_topics

def toggle_topic_completion(db: Session, topic_id: int) -> Optional[SyllabusTopic]:
    """Toggles topic completion status."""
    topic = db.query(SyllabusTopic).filter(SyllabusTopic.id == topic_id).first()
    if topic:
        topic.is_completed = not topic.is_completed
        db.flush()
    return topic

def delete_topic(db: Session, topic_id: int) -> bool:
    """Deletes a single topic."""
    topic = db.query(SyllabusTopic).filter(SyllabusTopic.id == topic_id).first()
    if not topic:
        return False
    db.delete(topic)
    db.flush()
    return True

# ============================================================================
# Document CRUD
# ============================================================================

def create_document(
    db: Session,
    filename: str,
    stored_filename: str,
    file_path: str,
    file_size: int,
    subject_id: int,
    unit_number: Optional[int] = None,
    topic_name: Optional[str] = None,
    document_type: str = "Lecture Notes"
) -> Document:
    """Creates a new Document metadata record in PENDING status."""
    doc = Document(
        filename=filename,
        stored_filename=stored_filename,
        file_path=file_path,
        file_size=file_size,
        subject_id=subject_id,
        unit_number=unit_number,
        topic_name=topic_name.strip() if topic_name else None,
        document_type=document_type,
        status="PENDING"
    )
    db.add(doc)
    db.flush()
    logger.info(f"Created Document record: {doc.filename} (ID: {doc.id}) for Subject {subject_id}")
    return doc

def get_documents(
    db: Session,
    subject_id: Optional[int] = None,
    user_id: Optional[int] = None,
) -> List[Document]:
    """Returns documents, optionally filtered by subject and user, ordered by creation date."""
    query = _scope_user(db.query(Document), Document.user_id, user_id)
    if subject_id:
        query = query.filter(Document.subject_id == subject_id)
    return query.order_by(Document.created_at.desc()).all()

def get_document_by_id(db: Session, document_id: int) -> Optional[Document]:
    """Finds a document by ID."""
    return db.query(Document).filter(Document.id == document_id).first()

def update_document_status(
    db: Session,
    document_id: int,
    status: str,
    error_message: Optional[str] = None,
    total_pages: int = 0,
    total_chunks: int = 0
) -> Optional[Document]:
    """Updates document processing status and metrics."""
    doc = get_document_by_id(db, document_id)
    if not doc:
        return None
    doc.status = status
    doc.error_message = error_message
    if total_pages > 0:
        doc.total_pages = total_pages
    if total_chunks > 0:
        doc.total_chunks = total_chunks
    db.flush()
    logger.info(f"Updated Document {document_id} status to '{status}' (Pages: {total_pages}, Chunks: {total_chunks})")
    return doc

def delete_document_record(db: Session, document_id: int) -> bool:
    """Deletes document record and cascaded chunks from database."""
    doc = get_document_by_id(db, document_id)
    if not doc:
        return False
    db.delete(doc)
    db.flush()
    logger.info(f"Deleted Document ID {document_id}")
    return True

# ============================================================================
# Document Chunk CRUD
# ============================================================================

def bulk_add_document_chunks(db: Session, chunks_data: List[Dict[str, Any]]) -> List[DocumentChunk]:
    """Inserts a batch of document chunks."""
    created = []
    for item in chunks_data:
        chunk = DocumentChunk(
            document_id=item["document_id"],
            subject_id=item["subject_id"],
            unit_number=item.get("unit_number"),
            chunk_index=item["chunk_index"],
            page_number=item["page_number"],
            content=item["content"],
            char_count=item.get("char_count", len(item["content"])),
            vector_id=item["vector_id"],
            embedding_json=item.get("embedding_json")
        )
        db.add(chunk)
        created.append(chunk)
    db.flush()
    logger.info(f"Stored {len(created)} document chunks in DB.")
    return created

def get_document_chunks(db: Session, document_id: int) -> List[DocumentChunk]:
    """Returns chunks belonging to a document ordered by index."""
    return db.query(DocumentChunk).filter(
        DocumentChunk.document_id == document_id
    ).order_by(DocumentChunk.chunk_index.asc()).all()

# ============================================================================
# Dashboard Summary
# ============================================================================

def get_dashboard_summary(db: Session, user_id: Optional[int] = None) -> Dict[str, Any]:
    """Calculates summary statistics for the dashboard scoped by user_id when provided."""
    profile = get_student_profile(db, user_id=user_id)
    subjects = get_subjects(db, user_id=user_id)
    total_subjects = len(subjects)
    subject_ids = [s.id for s in subjects]

    if user_id is not None:
        if subject_ids:
            total_topics = (
                db.query(func.count(SyllabusTopic.id))
                .filter(SyllabusTopic.subject_id.in_(subject_ids))
                .scalar()
                or 0
            )
            completed_topics = (
                db.query(func.count(SyllabusTopic.id))
                .filter(
                    SyllabusTopic.subject_id.in_(subject_ids),
                    SyllabusTopic.is_completed.is_(True),
                )
                .scalar()
                or 0
            )
        else:
            total_topics = 0
            completed_topics = 0
    else:
        total_topics = db.query(func.count(SyllabusTopic.id)).scalar() or 0
        completed_topics = db.query(func.count(SyllabusTopic.id)).filter(
            SyllabusTopic.is_completed.is_(True)
        ).scalar() or 0

    progress_percentage = (
        round((completed_topics / total_topics) * 100, 1) if total_topics > 0 else 0.0
    )

    doc_q = _scope_user(db.query(func.count(Document.id)), Document.user_id, user_id)
    total_materials = doc_q.filter(
        Document.status.in_(["COMPLETED", "READY", "Ready", "Completed"])
    ).scalar() or 0

    from database.models import ExamAttempt, UpcomingExam, StudyTask, StudyPlan
    from datetime import date as date_cls

    att_q = _scope_user(db.query(ExamAttempt), ExamAttempt.user_id, user_id)
    submitted = att_q.filter(ExamAttempt.status.in_(["SUBMITTED", "EXPIRED"])).all()
    quiz_accuracy = 0.0
    if submitted:
        quiz_accuracy = round(sum(a.accuracy for a in submitted) / len(submitted), 1)

    if user_id is not None:
        upcoming = (
            db.query(func.count(UpcomingExam.id))
            .filter(
                UpcomingExam.exam_date >= date_cls.today(),
                UpcomingExam.subject_id.in_(subject_ids),
            )
            .scalar()
            or 0
        ) if subject_ids else 0
        today_tasks = (
            _scope_user(
                db.query(func.count(StudyTask.id)).join(StudyPlan, StudyTask.plan_id == StudyPlan.id),
                StudyPlan.user_id,
                user_id,
            )
            .filter(
                StudyTask.scheduled_date == date_cls.today(),
                StudyTask.status == "PENDING",
            )
            .scalar()
            or 0
        )
    else:
        upcoming = db.query(func.count(UpcomingExam.id)).filter(
            UpcomingExam.exam_date >= date_cls.today()
        ).scalar() or 0

        today_tasks = db.query(func.count(StudyTask.id)).filter(
            StudyTask.scheduled_date == date_cls.today(),
            StudyTask.status == "PENDING",
        ).scalar() or 0

    return {
        "student_name": profile.name if profile else None,
        "course": profile.course if profile else None,
        "year": profile.year if profile else None,
        "semester": profile.semester if profile else None,
        "branch": profile.branch if profile else None,
        "total_subjects": total_subjects,
        "total_topics": total_topics,
        "completed_topics": completed_topics,
        "study_progress": progress_percentage,
        "total_materials": total_materials,
        "upcoming_exams": int(upcoming),
        "quiz_accuracy": float(quiz_accuracy),
        "weak_topics": [],
        "pending_tasks_today": int(today_tasks),
        "total_attempts": len(submitted),
    }


# ============================================================================
# Goal & Task CRUD
# ============================================================================

def create_goal(
    db: Session,
    title: str,
    objective: str,
    deadline: Optional[Any] = None,
    constraints: Optional[str] = None,
    required_resources: Optional[str] = None,
    subject_id: Optional[int] = None,
    user_id: Optional[int] = None,
    priority: int = 1
) -> Goal:
    if user_id is not None:
        user_exists = db.query(User.id).filter(User.id == user_id).first()
        if not user_exists:
            default_user = ensure_default_user(db)
            user_id = default_user.id if default_user else None

    if subject_id is not None:
        subject_exists = db.query(Subject.id).filter(Subject.id == subject_id).first()
        if not subject_exists:
            subject_id = None

    goal = Goal(
        title=title.strip(),
        objective=objective.strip(),
        deadline=deadline,
        constraints=constraints,
        required_resources=required_resources,
        subject_id=subject_id,
        user_id=user_id,
        priority=priority,
        status="ACTIVE",
        progress_percentage=0.0
    )
    db.add(goal)
    db.flush()
    logger.info(f"Created goal: {goal.title} (ID: {goal.id})")
    return goal


def get_goals(db: Session, user_id: Optional[int] = None, status: Optional[str] = None) -> List[Goal]:
    query = db.query(Goal)
    if user_id:
        query = query.filter(Goal.user_id == user_id)
    if status:
        query = query.filter(Goal.status == status)
    return query.order_by(Goal.priority.asc(), Goal.created_at.desc()).all()

def get_goal_by_id(db: Session, goal_id: int) -> Optional[Goal]:
    return db.query(Goal).filter(Goal.id == goal_id).first()

def update_goal_progress(db: Session, goal_id: int) -> Optional[Goal]:
    goal = get_goal_by_id(db, goal_id)
    if not goal or not goal.tasks:
        return goal
    total = len(goal.tasks)
    completed = sum(1 for t in goal.tasks if t.status == "COMPLETED")
    goal.progress_percentage = round((completed / total) * 100.0, 1)
    if completed == total and total > 0:
        goal.status = "COMPLETED"
    db.flush()
    return goal

def create_task(
    db: Session,
    goal_id: Optional[int],
    title: str,
    description: Optional[str] = None,
    agent_assigned: str = "Study Agent",
    dependencies: Optional[str] = None,
    effort_estimate_minutes: int = 30,
    scheduled_date: Optional[Any] = None,
    order_index: int = 0
) -> Task:
    task = Task(
        goal_id=goal_id,
        title=title.strip(),
        description=description,
        agent_assigned=agent_assigned,
        dependencies=dependencies,
        effort_estimate_minutes=effort_estimate_minutes,
        scheduled_date=scheduled_date,
        order_index=order_index,
        status="PENDING"
    )
    db.add(task)
    db.flush()
    if goal_id:
        update_goal_progress(db, goal_id)
    return task

def update_task_status(db: Session, task_id: int, status: str, result_summary: Optional[str] = None) -> Optional[Task]:
    task = db.query(Task).filter(Task.id == task_id).first()
    if not task:
        return None
    task.status = status
    if result_summary:
        task.result_summary = result_summary
    db.flush()
    if task.goal_id:
        update_goal_progress(db, task.goal_id)
    return task

def toggle_task_completion(db: Session, task_id: int) -> Optional[Task]:
    task = db.query(Task).filter(Task.id == task_id).first()
    if not task:
        return None
    task.status = "COMPLETED" if task.status != "COMPLETED" else "PENDING"
    db.flush()
    if task.goal_id:
        update_goal_progress(db, task.goal_id)
    return task


# ============================================================================
# Conversation & Message CRUD
# ============================================================================

def create_conversation(db: Session, title: str = "New Conversation", user_id: Optional[int] = None, subject_id: Optional[int] = None) -> Conversation:
    # Ensure user exists for foreign key constraint
    if user_id is not None:
        user_exists = db.query(User.id).filter(User.id == user_id).first()
        if not user_exists:
            default_user = ensure_default_user(db)
            user_id = default_user.id if default_user else None

    # Ensure subject exists if subject_id is provided
    if subject_id is not None:
        subject_exists = db.query(Subject.id).filter(Subject.id == subject_id).first()
        if not subject_exists:
            subject_id = None

    conv = Conversation(
        title=title,
        user_id=user_id,
        subject_id=subject_id
    )
    db.add(conv)
    db.flush()
    return conv


def get_conversations(db: Session, user_id: Optional[int] = None, limit: int = 20) -> List[Conversation]:
    query = db.query(Conversation)
    if user_id:
        query = query.filter(Conversation.user_id == user_id)
    return query.order_by(Conversation.updated_at.desc()).limit(limit).all()

def get_conversation_by_id(db: Session, conv_id: int) -> Optional[Conversation]:
    return db.query(Conversation).filter(Conversation.id == conv_id).first()

def add_message(
    db: Session,
    conversation_id: int,
    role: str,
    content: str,
    agent_name: Optional[str] = None,
    tool_calls_json: Optional[str] = None,
    citations_json: Optional[str] = None
) -> Message:
    msg = Message(
        conversation_id=conversation_id,
        role=role,
        content=content,
        agent_name=agent_name,
        tool_calls_json=tool_calls_json,
        citations_json=citations_json
    )
    db.add(msg)
    conv = get_conversation_by_id(db, conversation_id)
    if conv:
        from database.models import utc_now
        conv.updated_at = utc_now()
    db.flush()
    return msg

def get_messages(db: Session, conversation_id: int) -> List[Message]:
    return (
        db.query(Message)
        .filter(Message.conversation_id == conversation_id)
        .order_by(Message.created_at.asc(), Message.id.asc())
        .all()
    )

def update_conversation_title(db: Session, conv_id: int, title: str) -> Optional[Conversation]:
    conv = get_conversation_by_id(db, conv_id)
    if not conv:
        return None
    conv.title = title
    from database.models import utc_now
    conv.updated_at = utc_now()
    db.flush()
    return conv

def delete_conversation(db: Session, conv_id: int) -> bool:
    conv = get_conversation_by_id(db, conv_id)
    if not conv:
        return False
    db.query(Message).filter(Message.conversation_id == conv_id).delete()
    db.delete(conv)
    db.flush()
    return True


# ============================================================================
# Memory CRUD
# ============================================================================

def save_memory(
    db: Session,
    key: str,
    value: str,
    memory_type: str = "preference",
    context: Optional[str] = None,
    confidence: float = 1.0,
    importance: int = 3,
    is_sensitive: bool = False,
    user_id: Optional[int] = None
) -> Memory:
    if user_id is not None:
        user_exists = db.query(User.id).filter(User.id == user_id).first()
        if not user_exists:
            default_user = ensure_default_user(db)
            user_id = default_user.id if default_user else None

    mem_q = db.query(Memory).filter(Memory.key == key.strip())
    if user_id is not None:
        mem_q = _scope_user(mem_q, Memory.user_id, user_id)
    existing = mem_q.first()
    if existing:
        existing.value = value.strip()
        existing.memory_type = memory_type
        existing.context = context
        existing.confidence = confidence
        existing.importance = importance
        existing.is_sensitive = is_sensitive
        if user_id is not None:
            existing.user_id = user_id
        db.flush()
        return existing
    mem = Memory(
        user_id=user_id,
        memory_type=memory_type,
        key=key.strip(),
        value=value.strip(),
        context=context,
        confidence=confidence,
        importance=importance,
        is_sensitive=is_sensitive
    )
    db.add(mem)
    db.flush()
    return mem


def get_memories(
    db: Session,
    memory_type: Optional[str] = None,
    exclude_sensitive: bool = False,
    user_id: Optional[int] = None
) -> List[Memory]:
    query = db.query(Memory)
    if memory_type:
        query = query.filter(Memory.memory_type == memory_type)
    if exclude_sensitive:
        query = query.filter(Memory.is_sensitive == False)
    if user_id is not None:
        query = _scope_user(query, Memory.user_id, user_id)
    return query.order_by(Memory.importance.desc(), Memory.created_at.desc()).all()

def delete_memory(db: Session, memory_id: int, user_id: Optional[int] = None) -> bool:
    q = db.query(Memory).filter(Memory.id == memory_id)
    if user_id is not None:
        q = _scope_user(q, Memory.user_id, user_id)
    mem = q.first()
    if mem:
        db.delete(mem)
        db.flush()
        return True
    return False


# ============================================================================
# Agent Run & Tool Call & Evaluation CRUD
# ============================================================================

def create_agent_run(
    db: Session,
    agent_name: str,
    input_query: str,
    plan_json: Optional[str] = None,
    user_id: Optional[int] = None,
    conversation_id: Optional[int] = None,
    lifecycle_state: str = "RECEIVED",
    correlation_id: Optional[str] = None,
) -> AgentRun:
    import json as _json
    from datetime import datetime, timezone
    initial_hist = _json.dumps(
        [{"state": lifecycle_state, "timestamp": datetime.now(timezone.utc).isoformat(), "note": "Run created"}]
    )
    run = AgentRun(
        user_id=user_id,
        conversation_id=conversation_id,
        correlation_id=correlation_id,
        agent_name=agent_name,
        input_query=input_query,
        plan_json=plan_json,
        status="RUNNING",
        lifecycle_state=lifecycle_state,
        state_history_json=initial_hist,
    )
    db.add(run)
    db.flush()
    return run

def finish_agent_run(
    db: Session,
    run_id: int,
    status: str,
    output_result: Optional[str] = None,
    execution_trace_json: Optional[str] = None,
    error_message: Optional[str] = None,
    retry_count: int = 0,
    lifecycle_state: Optional[str] = None,
    verification_json: Optional[str] = None,
) -> Optional[AgentRun]:
    run = db.query(AgentRun).filter(AgentRun.id == run_id).first()
    if not run:
        return None
    from database.models import utc_now
    run.status = status
    run.output_result = output_result
    run.execution_trace_json = execution_trace_json
    run.error_message = error_message
    run.retry_count = retry_count
    if lifecycle_state:
        run.lifecycle_state = lifecycle_state
    if verification_json is not None:
        run.verification_json = verification_json
    run.finished_at = utc_now()
    db.flush()
    return run

def log_tool_call(
    db: Session,
    tool_name: str,
    tool_input_json: str,
    tool_output_json: Optional[str] = None,
    status: str = "SUCCESS",
    execution_time_ms: float = 0.0,
    agent_run_id: Optional[int] = None,
    tool_call_id: Optional[str] = None,
    error_code: Optional[str] = None,
    idempotency_key: Optional[str] = None,
) -> ToolCall:
    from database.models import utc_now
    tc = ToolCall(
        agent_run_id=agent_run_id,
        tool_call_id=tool_call_id,
        tool_name=tool_name,
        tool_input_json=tool_input_json,
        tool_output_json=tool_output_json,
        status=status,
        error_code=error_code,
        idempotency_key=idempotency_key,
        execution_time_ms=execution_time_ms,
        completed_at=utc_now(),
    )
    db.add(tc)
    db.flush()
    return tc

def save_evaluation(
    db: Session,
    agent_run_id: int,
    overall_score: float,
    factual_consistency: float = 1.0,
    completeness: float = 1.0,
    relevance: float = 1.0,
    feedback: Optional[str] = None,
    retry_required: bool = False,
    revision_notes: Optional[str] = None
) -> Evaluation:
    ev = Evaluation(
        agent_run_id=agent_run_id,
        overall_score=overall_score,
        factual_consistency=factual_consistency,
        completeness=completeness,
        relevance=relevance,
        feedback=feedback,
        retry_required=retry_required,
        revision_notes=revision_notes
    )
    db.add(ev)
    db.flush()
    return ev

def get_agent_runs(db: Session, limit: int = 20, user_id: Optional[int] = None) -> List[AgentRun]:
    q = _scope_user(db.query(AgentRun), AgentRun.user_id, user_id)
    return q.order_by(AgentRun.started_at.desc()).limit(limit).all()


# ============================================================================
# User CRUD & Default User Seeding
# ============================================================================

def get_user_by_id(db: Session, user_id: int) -> Optional[User]:
    """Retrieves a user by primary key ID."""
    return db.query(User).filter(User.id == user_id).first()


def get_user_by_username(db: Session, username: str) -> Optional[User]:
    """Retrieves a user by username."""
    return db.query(User).filter(User.username == username.strip()).first()


def ensure_default_user(db: Session) -> User:
    """Ensures a default student user (id=1) exists in the database.

    This guarantees foreign key integrity for conversations, memories, goals,
    and profile records when the application runs in single-user or demo mode.
    """
    user = db.query(User).filter(User.id == 1).first()
    if user:
        return user

    user = db.query(User).filter(User.username == "student").first()
    if user:
        return user

    profile = db.query(StudentProfile).first()
    name = profile.name if profile and profile.name else "Student"

    from backend.security import hash_password
    try:
        user = User(
            id=1,
            username="student",
            email="student@ai-copilot.local",
            full_name=name,
            hashed_password=hash_password("Copilot123!"),
            role="student",
            is_active=True,
        )
        db.add(user)
        db.flush()
        from database.database import sync_users_sequence
        sync_users_sequence(db)
        logger.info(f"Seeded default student user: id={user.id}, username='{user.username}'.")
        return user
    except Exception as e:
        db.rollback()
        logger.warning(f"Could not seed default user with id=1 ({e}), attempting auto-generated id fallback.")
        user = db.query(User).filter(User.id == 1).first()
        if user:
            return user
        user = User(
            username="student",
            email="student@ai-copilot.local",
            full_name=name,
            hashed_password=hash_password("Copilot123!"),
            role="student",
            is_active=True,
        )
        db.add(user)
        db.flush()
        logger.info(f"Seeded default student user with auto-id: id={user.id}.")
        return user

