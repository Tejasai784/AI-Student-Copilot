"""Academic Report & Study Guide Service.
Generates exportable readiness evaluations, syllabus summaries, and diagnostic checklists.
"""
from __future__ import annotations

from typing import Dict, Any, Optional
from datetime import datetime, timezone
from sqlalchemy.orm import Session

from database.crud import get_student_profile, get_subjects, get_goals, get_dashboard_summary
from services.analytics_service import compute_performance, detect_weak_topics, strong_topics
from tools.registry import get_tool_registry


def generate_exam_readiness_report(
    db: Session,
    subject_id: Optional[int] = None,
    user_id: Optional[int] = None,
) -> Dict[str, Any]:
    """Generates an academic readiness report for a subject or overall academic journey."""
    profile = get_student_profile(db, user_id=user_id)
    student_name = profile.name if profile and profile.name else "Student"
    subjects = get_subjects(db, user_id=user_id)
    target_subject = None
    if subject_id:
        from database.crud import get_subject_by_id
        target_subject = get_subject_by_id(db, subject_id)
    if not target_subject and subjects:
        target_subject = subjects[0]

    subject_name = target_subject.name if target_subject else "General Academic Studies"

    perf = compute_performance(db, user_id=user_id)
    total_attempts = int(perf.get("total_attempts", 0))
    accuracy = float(perf.get("overall_accuracy", 0.0))

    # Compute syllabus completion factor when no exams exist yet
    if target_subject and target_subject.topics:
        completed = sum(1 for t in target_subject.topics if t.is_completed)
        syllabus_pct = (completed / len(target_subject.topics)) * 100.0
    else:
        syllabus_pct = 0.0

    readiness_score = round(accuracy if total_attempts > 0 else syllabus_pct, 1)

    weak = detect_weak_topics(db, user_id=user_id)
    if subject_id:
        weak = [w for w in weak if w.get("subject_id") == subject_id]
    weak_names = [
        f"{w.get('topic_name', 'Topic')} ({w.get('accuracy', 0)}% accuracy)"
        for w in weak[:5]
    ]

    strong = strong_topics(db, user_id=user_id)
    if subject_id:
        strong = [s for s in strong if s.get("subject_id") == subject_id]
    strength_names = [
        f"{s.get('topic_name', 'Topic')} ({s.get('accuracy', 0)}% accuracy)"
        for s in strong[:5]
    ]
    if not strength_names and target_subject and target_subject.topics:
        strength_names = [
            f"Completed: {t.topic_name}" for t in target_subject.topics if t.is_completed
        ][:5]

    reg = get_tool_registry()
    rep_tool = reg.get_tool("report_generator")
    if rep_tool:
        tool_out = rep_tool.execute(
            subject_name=subject_name,
            student_name=student_name,
            readiness_score=readiness_score,
            weak_topics=weak_names,
            strengths=strength_names,
        )
        return tool_out

    return {
        "ok": True,
        "student_name": student_name,
        "subject": subject_name,
        "subject_name": subject_name,
        "readiness_score": readiness_score,
        "overall_readiness_score": readiness_score,
        "strengths": strength_names,
        "weaknesses": weak_names,
        "markdown_report": f"# Readiness Report: {subject_name}\nStudent: {student_name}\nReadiness Score: {readiness_score}%",
        "html_report": f"<h2>Readiness: {subject_name}</h2><p>Student: {student_name}</p>",
    }
