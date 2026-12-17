"""Performance analytics and weak-topic detection."""
from __future__ import annotations

from collections import defaultdict
from typing import Any, Dict, List, Tuple

from sqlalchemy.orm import Session

from database.academic_crud import get_exam_attempts
from database.models import ExamAnswer, ExamAttempt, ExamQuestion, Subject

MIN_EVIDENCE = 2  # do not label weak from a single question


def _topic_key(question: ExamQuestion) -> Tuple[int, str]:
    subject_id = int(question.subject_id or 0)
    topic = (question.topic_name or "General").strip() or "General"
    return subject_id, topic


def compute_performance(db: Session, user_id: Optional[int] = None) -> Dict[str, Any]:
    from database.crud import get_subjects
    attempts = [
        a
        for a in get_exam_attempts(db, user_id=user_id)
        if a.status in {"SUBMITTED", "EXPIRED"}
    ]
    subject_names = {s.id: f"{s.name} ({s.code})" for s in get_subjects(db, user_id=user_id)}

    overall_score = 0.0
    overall_max = 0.0
    by_subject = defaultdict(lambda: {"score": 0.0, "max": 0.0, "attempts": 0})
    by_topic = defaultdict(lambda: {"score": 0.0, "max": 0.0, "n": 0, "correct": 0})
    by_type = defaultdict(lambda: {"score": 0.0, "max": 0.0, "n": 0})
    by_diff = defaultdict(lambda: {"score": 0.0, "max": 0.0, "n": 0})
    history = []

    for attempt in sorted(attempts, key=lambda a: a.submitted_at or a.created_at):
        overall_score += float(attempt.total_score or 0)
        overall_max += float(attempt.max_score or 0)
        sid = attempt.subject_id or 0
        by_subject[sid]["score"] += float(attempt.total_score or 0)
        by_subject[sid]["max"] += float(attempt.max_score or 0)
        by_subject[sid]["attempts"] += 1
        history.append(
            {
                "id": attempt.id,
                "title": attempt.title,
                "accuracy": float(attempt.accuracy or 0),
                "score": float(attempt.total_score or 0),
                "max_score": float(attempt.max_score or 0),
                "kind": attempt.exam_kind,
                "difficulty": attempt.difficulty,
                "submitted_at": attempt.submitted_at,
                "subject": subject_names.get(attempt.subject_id, "General"),
            }
        )
        for q in attempt.questions or []:
            ans = next((a for a in (attempt.answers or []) if a.question_id == q.id), None)
            score = float(ans.score) if ans else 0.0
            max_m = float(q.max_marks or 1)
            key = _topic_key(q)
            by_topic[key]["score"] += score
            by_topic[key]["max"] += max_m
            by_topic[key]["n"] += 1
            if ans and ans.is_correct:
                by_topic[key]["correct"] += 1
            by_type[q.question_type]["score"] += score
            by_type[q.question_type]["max"] += max_m
            by_type[q.question_type]["n"] += 1
            diff = (q.difficulty or attempt.difficulty or "medium").lower()
            by_diff[diff]["score"] += score
            by_diff[diff]["max"] += max_m
            by_diff[diff]["n"] += 1

    def acc(score, mx):
        return round((score / mx) * 100, 1) if mx else 0.0

    subjects_out = []
    for sid, data in by_subject.items():
        subjects_out.append(
            {
                "subject_id": sid,
                "name": subject_names.get(sid, "General"),
                "accuracy": acc(data["score"], data["max"]),
                "attempts": data["attempts"],
            }
        )

    types_out = [
        {"question_type": k, "accuracy": acc(v["score"], v["max"]), "n": v["n"]}
        for k, v in sorted(by_type.items())
    ]
    diff_out = [
        {"difficulty": k, "accuracy": acc(v["score"], v["max"]), "n": v["n"]}
        for k, v in sorted(by_diff.items())
    ]

    topics_out = []
    for (sid, topic), data in by_topic.items():
        topics_out.append(
            {
                "subject_id": sid,
                "subject": subject_names.get(sid, "General"),
                "topic_name": topic,
                "accuracy": acc(data["score"], data["max"]),
                "n": data["n"],
                "correct": data["correct"],
            }
        )

    quizzes = [h for h in history if str(h.get("kind", "")).lower() in {"quiz", "practice_quiz", "practice"}]
    exams = [h for h in history if str(h.get("kind", "")).lower() not in {"quiz", "practice_quiz", "practice"}]

    subject_breakdown = [
        {
            "subject_id": s["subject_id"],
            "subject_name": s["name"],
            "avg_score": s["accuracy"],
            "attempts": s["attempts"],
        }
        for s in sorted(subjects_out, key=lambda x: x["accuracy"], reverse=True)
    ]

    daily_map = defaultdict(lambda: {"scores": [], "count": 0})
    for h in history:
        dt = h.get("submitted_at")
        date_key = dt.strftime("%Y-%m-%d") if hasattr(dt, "strftime") else "Recent"
        daily_map[date_key]["scores"].append(float(h.get("accuracy") or 0.0))
        daily_map[date_key]["count"] += 1
    daily_trend = [
        {
            "date": d_key,
            "score": round(sum(val["scores"]) / max(1, len(val["scores"])), 1),
            "exams_count": val["count"],
        }
        for d_key, val in daily_map.items()
    ]

    return {
        "overall_accuracy": acc(overall_score, overall_max),
        "total_attempts": len(attempts),
        "quiz_count": len(quizzes),
        "exam_count": len(exams),
        "subject_performance": sorted(subjects_out, key=lambda x: x["accuracy"]),
        "subject_breakdown": subject_breakdown,
        "daily_trend": daily_trend,
        "topic_mastery": sorted(topics_out, key=lambda x: x["accuracy"]),
        "question_type_performance": types_out,
        "difficulty_performance": diff_out,
        "history": history,
        "recent": history[-8:],
    }


def _build_weak_entry(
    subject_id: int,
    subject_name: str,
    topic_name: str,
    accuracy: float,
    attempts_count: int,
    reason: str,
) -> Dict[str, Any]:
    failure_rate = round(max(0.0, min(1.0, (100.0 - float(accuracy)) / 100.0)), 2)
    priority = "HIGH" if accuracy < 35.0 else ("MEDIUM" if accuracy < 50.0 else "LOW")
    return {
        "subject_id": subject_id,
        "subject": subject_name,
        "subject_name": subject_name,
        "topic_name": topic_name,
        "accuracy": round(float(accuracy), 1),
        "failure_rate": failure_rate,
        "n": attempts_count,
        "attempts_count": attempts_count,
        "priority": priority,
        "reason": reason,
        "recommended_action": f"Review core concepts in {topic_name} and complete a targeted 5-question practice quiz.",
    }


def detect_weak_topics(db: Session, user_id: Optional[int] = None) -> List[Dict[str, Any]]:
    """
    Weak topics require at least MIN_EVIDENCE graded questions AND
    (accuracy < 50% or recent accuracy < 45% with n>=2).
    """
    from database.crud import get_subjects
    stats = compute_performance(db, user_id=user_id)
    subject_names = {s.id: f"{s.name} ({s.code})" for s in get_subjects(db, user_id=user_id)}
    weak = []
    for topic in stats["topic_mastery"]:
        if topic["n"] < MIN_EVIDENCE:
            continue
        if topic["accuracy"] < 50.0:
            weak.append(
                _build_weak_entry(
                    subject_id=topic["subject_id"],
                    subject_name=topic.get("subject", subject_names.get(topic["subject_id"], "General")),
                    topic_name=topic["topic_name"],
                    accuracy=topic["accuracy"],
                    attempts_count=topic["n"],
                    reason="Low accuracy across multiple questions",
                )
            )
    # Repeated recent mistakes
    attempts = [
        a
        for a in get_exam_attempts(db, user_id=user_id)
        if a.status in {"SUBMITTED", "EXPIRED"}
    ]
    recent = sorted(attempts, key=lambda a: a.submitted_at or a.created_at)[-3:]
    recent_topic = defaultdict(lambda: {"score": 0.0, "max": 0.0, "n": 0})
    for attempt in recent:
        for q in attempt.questions or []:
            ans = next((a for a in (attempt.answers or []) if a.question_id == q.id), None)
            key = _topic_key(q)
            recent_topic[key]["n"] += 1
            recent_topic[key]["max"] += float(q.max_marks or 1)
            recent_topic[key]["score"] += float(ans.score) if ans else 0.0
    already = {(w["subject_id"], w["topic_name"]) for w in weak}
    for (sid, name), data in recent_topic.items():
        if data["n"] < MIN_EVIDENCE:
            continue
        acc_val = (data["score"] / data["max"] * 100) if data["max"] else 0.0
        if acc_val < 45.0 and (sid, name) not in already:
            weak.append(
                _build_weak_entry(
                    subject_id=sid,
                    subject_name=subject_names.get(sid, "General"),
                    topic_name=name,
                    accuracy=acc_val,
                    attempts_count=data["n"],
                    reason="Repeated low scores in recent attempts",
                )
            )
    return sorted(weak, key=lambda w: w.get("accuracy", 0))


def strong_topics(db: Session, user_id: Optional[int] = None) -> List[Dict[str, Any]]:
    stats = compute_performance(db, user_id=user_id)
    return [
        t
        for t in stats["topic_mastery"]
        if t["n"] >= MIN_EVIDENCE and t["accuracy"] >= 75.0
    ]


def generate_knowledge_map(
    db: Session,
    subject_id: Optional[int] = None,
    user_id: Optional[int] = None,
) -> Dict[str, Any]:
    """
    Constructs a topic graph / knowledge map:
    Returns nodes (subject, unit, topic, mastery level) and relationships/edges.
    """
    from database.crud import get_subjects
    subjects = get_subjects(db, user_id=user_id)
    if subject_id:
        subjects = [s for s in subjects if s.id == subject_id]

    nodes = []
    edges = []
    subjects_map_out = []
    perf = compute_performance(db, user_id=user_id)
    topic_acc = {t["topic_name"].lower(): t["accuracy"] for t in perf.get("topic_mastery", [])}
    subj_acc_map = {s["subject_id"]: s["accuracy"] for s in perf.get("subject_performance", [])}

    for s in subjects:
        s_node_id = f"subj_{s.id}"
        completed_cnt = sum(1 for t in s.topics if t.is_completed)
        syllabus_pct = (completed_cnt / len(s.topics) * 100.0) if s.topics else 0.0
        subj_mastery_pct = round(subj_acc_map.get(s.id, syllabus_pct), 1)

        nodes.append({
            "id": s_node_id,
            "name": s.name,
            "label": s.name,
            "type": "subject",
            "code": s.code,
            "mastery": round(subj_mastery_pct / 100.0, 2),
        })

        prev_topic_id = None
        topics_list_out = []
        for t in s.topics:
            t_node_id = f"topic_{t.id}"
            accuracy = topic_acc.get(t.topic_name.lower(), 75.0 if t.is_completed else 35.0)
            mastery_tier = "Mastered" if accuracy >= 75 else ("Developing" if accuracy >= 50 else "Weak")

            nodes.append({
                "id": t_node_id,
                "name": t.topic_name,
                "label": t.topic_name,
                "unit": t.unit_number,
                "type": "topic",
                "completed": t.is_completed,
                "accuracy": round(accuracy, 1),
                "mastery": round(accuracy / 100.0, 2),
                "tier": mastery_tier
            })
            topics_list_out.append({
                "id": t.id,
                "name": t.topic_name,
                "mastery": round(accuracy, 1),
                "completed": t.is_completed,
            })

            # Edge from subject to topic
            edges.append({
                "source": s_node_id,
                "target": t_node_id,
                "relation": "contains"
            })

            # Sequential prerequisite edge between topics within a subject
            if prev_topic_id:
                edges.append({
                    "source": prev_topic_id,
                    "target": t_node_id,
                    "relation": "prerequisite"
                })
            prev_topic_id = t_node_id

        if topics_list_out:
            avg_topic_mastery = round(
                sum(x["mastery"] for x in topics_list_out) / len(topics_list_out),
                1,
            )
        else:
            avg_topic_mastery = subj_mastery_pct

        subjects_map_out.append({
            "id": s.id,
            "name": s.name,
            "code": s.code,
            "mastery": avg_topic_mastery,
            "topics": topics_list_out,
        })

    overall_mastery_pct = (
        round(sum(x["mastery"] for x in subjects_map_out) / len(subjects_map_out), 1)
        if subjects_map_out
        else 0.0
    )

    return {
        "mastery_percentage": overall_mastery_pct,
        "subjects": subjects_map_out,
        "nodes": nodes,
        "edges": edges,
        "total_nodes": len(nodes),
        "total_edges": len(edges)
    }
