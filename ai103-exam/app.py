"""
app.py  –  AI-103 Microsoft Exam Practice Application
Flask backend serving the exam interface.
Uses server-side file storage for exam state to avoid cookie size limits.
"""

import json
import os
import random
import time
import uuid
from collections import defaultdict
from flask import Flask, jsonify, render_template, request, session

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "ai103-exam-secret-2024")

QUESTIONS_FILE = os.path.join(os.path.dirname(__file__), "data", "questions.json")
SESSIONS_DIR   = os.path.join(os.path.dirname(__file__), "data", "sessions")
os.makedirs(SESSIONS_DIR, exist_ok=True)

# ── Module Configuration ─────────────────────────────────────────────────────
MODULES = {
    "mock": {
        "id": "mock",
        "name": "Module 1 — Mock Exam",
        "description": "60 randomized questions · 1000 marks · Pass: 700 (70%)",
        "question_count": 60,
        "total_marks": 1000,
        "pass_mark": 700,
        "timed": True,
        "duration_minutes": 90,
        "icon": "🎯",
    },
    "full": {
        "id": "full",
        "name": "Module 2 — Full Question Bank",
        "description": "All questions · No time limit · Study mode",
        "question_count": None,
        "total_marks": None,
        "pass_mark": None,
        "timed": False,
        "duration_minutes": None,
        "icon": "📚",
    },
}


# ── Session file helpers ──────────────────────────────────────────────────────

def session_path(sid: str) -> str:
    return os.path.join(SESSIONS_DIR, f"{sid}.json")

def load_exam_session(sid: str) -> dict | None:
    path = session_path(sid)
    if not os.path.exists(path):
        return None
    with open(path) as f:
        return json.load(f)

def save_exam_session(sid: str, data: dict):
    with open(session_path(sid), "w") as f:
        json.dump(data, f)

def get_current_exam() -> dict | None:
    sid = session.get("exam_sid")
    if not sid:
        return None
    return load_exam_session(sid)

def update_current_exam(exam: dict):
    sid = session.get("exam_sid")
    if sid:
        save_exam_session(sid, exam)


# ── Data helpers ──────────────────────────────────────────────────────────────

def load_questions() -> list[dict]:
    with open(QUESTIONS_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


# ── API Routes ────────────────────────────────────────────────────────────────

@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/modules")
def api_modules():
    qs = load_questions()
    mods = []
    for mid, m in MODULES.items():
        info = dict(m)
        if info["question_count"] is None:
            info["question_count"] = len(qs)
        mods.append(info)
    return jsonify(mods)


@app.route("/api/start/<module_id>", methods=["POST"])
def api_start(module_id):
    if module_id not in MODULES:
        return jsonify({"error": "Invalid module"}), 404

    cfg = MODULES[module_id]
    qs  = load_questions()
    random.shuffle(qs)

    if cfg["question_count"] and cfg["question_count"] < len(qs):
        selected = qs[: cfg["question_count"]]
    else:
        selected = qs

    total_marks = cfg["total_marks"] or len(selected) * 10
    mpq = total_marks / len(selected)

    sid = str(uuid.uuid4())
    exam = {
        "module_id":  module_id,
        "questions":  selected,
        "start_time": time.time(),
        "answers":    {},
    }
    save_exam_session(sid, exam)
    session["exam_sid"] = sid

    return jsonify({
        "module":            cfg,
        "total_questions":   len(selected),
        "marks_per_question": round(mpq, 4),
        "total_marks":       total_marks,
        "pass_mark":         cfg["pass_mark"],
        "duration_minutes":  cfg["duration_minutes"],
    })


@app.route("/api/question/<int:idx>")
def api_question(idx):
    exam = get_current_exam()
    if not exam:
        return jsonify({"error": "No active session"}), 400
    questions = exam["questions"]
    if idx < 0 or idx >= len(questions):
        return jsonify({"error": "Out of range"}), 404

    q = questions[idx]
    return jsonify({
        "idx":         idx,
        "total":       len(questions),
        "id":          q["id"],
        "pillar":      q["pillar"],
        "pillar_label": q["pillar_label"],
        "style":       q["style"],
        "style_label": q["style_label"],
        "type":        q["type"],
        "question":    q["question"],
        "options":     q["options"],
        "answered":    exam["answers"].get(str(idx)),
    })


@app.route("/api/answer/<int:idx>", methods=["POST"])
def api_answer(idx):
    exam = get_current_exam()
    if not exam:
        return jsonify({"error": "No active session"}), 400
    questions = exam["questions"]
    if idx < 0 or idx >= len(questions):
        return jsonify({"error": "Out of range"}), 404

    data        = request.get_json()
    user_answer = data.get("answer", [])
    if isinstance(user_answer, str):
        user_answer = [user_answer]

    q               = questions[idx]
    correct_answers = q["answer"]

    def norm(a): return a.strip().upper()
    is_correct = set(norm(a) for a in user_answer) == set(norm(a) for a in correct_answers)

    exam["answers"][str(idx)] = {
        "user":       user_answer,
        "correct":    correct_answers,
        "is_correct": is_correct,
        "shown":      False,
    }
    update_current_exam(exam)

    return jsonify({
        "is_correct":      is_correct,
        "correct_answers": correct_answers,
        "answer_raw":      q["answer_raw"],
        "explanation":     q["explanation"],
    })


@app.route("/api/show_answer/<int:idx>")
def api_show_answer(idx):
    exam = get_current_exam()
    if not exam:
        return jsonify({"error": "No active session"}), 400
    questions = exam["questions"]
    if idx < 0 or idx >= len(questions):
        return jsonify({"error": "Out of range"}), 404

    q = questions[idx]
    # Mark as revealed in answers
    exam["answers"][str(idx)] = {
        "user":       [],
        "correct":    q["answer"],
        "is_correct": False,
        "shown":      True,
    }
    update_current_exam(exam)

    return jsonify({
        "correct_answers": q["answer"],
        "answer_raw":      q["answer_raw"],
        "explanation":     q["explanation"],
    })


@app.route("/api/results")
def api_results():
    exam = get_current_exam()
    if not exam:
        return jsonify({"error": "No active session"}), 400

    questions   = exam["questions"]
    answers     = exam["answers"]
    module_id   = exam["module_id"]
    start_time  = exam["start_time"]
    cfg         = MODULES.get(module_id, MODULES["mock"])

    total       = len(questions)
    total_marks = cfg["total_marks"] or total * 10
    mpq         = total_marks / total
    pass_mark   = cfg["pass_mark"] or (total_marks * 0.7)

    correct_count = sum(1 for a in answers.values() if a.get("is_correct"))
    answered_count = len(answers)
    score  = round(correct_count * mpq)
    passed = score >= pass_mark

    elapsed     = int(time.time() - start_time)
    elapsed_str = f"{elapsed // 60}m {elapsed % 60}s"

    pillar_stats = defaultdict(lambda: {"correct": 0, "total": 0, "label": ""})
    style_stats  = defaultdict(lambda: {"correct": 0, "total": 0, "label": ""})

    for i, q in enumerate(questions):
        p = q["pillar"]
        s = q["style"]
        pillar_stats[p]["label"] = q["pillar_label"]
        pillar_stats[p]["total"] += 1
        style_stats[s]["label"] = q["style_label"]
        style_stats[s]["total"] += 1
        if answers.get(str(i), {}).get("is_correct"):
            pillar_stats[p]["correct"] += 1
            style_stats[s]["correct"] += 1

    return jsonify({
        "module":          cfg,
        "total_questions": total,
        "answered":        answered_count,
        "correct":         correct_count,
        "score":           score,
        "total_marks":     total_marks,
        "pass_mark":       pass_mark,
        "passed":          passed,
        "percentage":      round(correct_count / total * 100, 1) if total else 0,
        "elapsed":         elapsed_str,
        "pillar_stats":    dict(pillar_stats),
        "style_stats":     dict(style_stats),
        "answers":         answers,
        "questions": [
            {
                "id":       q["id"],
                "question": q["question"][:120] + "…" if len(q["question"]) > 120 else q["question"],
            }
            for q in questions
        ],
    })


@app.route("/api/stats")
def api_stats():
    qs = load_questions()
    pillar_counts = defaultdict(int)
    style_counts  = defaultdict(int)
    for q in qs:
        pillar_counts[q["pillar_label"]] += 1
        style_counts[q["style_label"]]  += 1
    return jsonify({
        "total":   len(qs),
        "pillars": dict(pillar_counts),
        "styles":  dict(style_counts),
    })


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
