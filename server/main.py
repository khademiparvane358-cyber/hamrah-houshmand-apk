import json
import os
import sqlite3
import threading
import time
from collections import defaultdict, deque
from contextlib import contextmanager
from pathlib import Path
from typing import Literal

import httpx
from fastapi import FastAPI, Header, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parent
DB_PATH = Path(os.getenv("DATABASE_PATH", str(ROOT / "data" / "hamrah.db")))
DB_PATH.parent.mkdir(parents=True, exist_ok=True)
MAX_CHARS = max(100, min(int(os.getenv("MAX_REQUEST_CHARS", "12000")), 30000))
MODEL = os.getenv("OPENAI_MODEL", "gpt-4.1-mini")
MAX_OUTPUT_TOKENS = max(256, min(int(os.getenv("OPENAI_MAX_OUTPUT_TOKENS", "3000")), 8000))
RATE_LIMIT = max(1, int(os.getenv("TUTOR_RATE_LIMIT_PER_MINUTE", "20")))

app = FastAPI(title="Hamrah Houshmand API", version="0.2.0")
# Android WebView may send an opaque 'null' origin for its bundled file asset.
# No credentials are used by this API, so wildcard CORS is intentional.
origins = [x.strip() for x in os.getenv("CORS_ORIGINS", "*").split(",") if x.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins or ["*"],
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type", "Authorization"],
)

@contextmanager
def db():
    con = sqlite3.connect(DB_PATH, timeout=15)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA busy_timeout=15000")
    try:
        yield con
        con.commit()
    except Exception:
        con.rollback()
        raise
    finally:
        con.close()


def init_db():
    with db() as con:
        con.execute("""CREATE TABLE IF NOT EXISTS questions (
          id TEXT PRIMARY KEY, grade INTEGER NOT NULL, subject TEXT NOT NULL,
          chapter TEXT NOT NULL DEFAULT '', topic TEXT NOT NULL DEFAULT '',
          difficulty TEXT NOT NULL, kind TEXT NOT NULL, question TEXT NOT NULL,
          options_json TEXT NOT NULL DEFAULT '[]', answer TEXT NOT NULL,
          explanation TEXT NOT NULL DEFAULT '', source TEXT NOT NULL DEFAULT '',
          verified INTEGER NOT NULL DEFAULT 0)""")
        count = con.execute("SELECT COUNT(*) FROM questions").fetchone()[0]
        if count == 0:
            seed = json.loads((ROOT / "data" / "questions.json").read_text(encoding="utf-8"))
            for q in seed.get("questions", []):
                con.execute("""INSERT OR IGNORE INTO questions
                  (id,grade,subject,chapter,topic,difficulty,kind,question,options_json,answer,explanation,source,verified)
                  VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                  (q["id"], q["grade"], q["subject"], q.get("chapter", ""), q.get("topic", ""),
                   q["difficulty"], q["type"], q["question"], json.dumps(q.get("options", []), ensure_ascii=False),
                   q["answer"], q.get("explanation", ""), q.get("source", ""), int(q.get("verified", False))))


init_db()

# Per-process sliding-window guard. Put a shared gateway/rate limiter in front
# when deploying multiple workers or replicas.
_tutor_hits = defaultdict(deque)
_tutor_lock = threading.Lock()


def enforce_tutor_limit(client_key: str):
    now = time.monotonic()
    with _tutor_lock:
        hits = _tutor_hits[client_key]
        while hits and now - hits[0] >= 60:
            hits.popleft()
        if len(hits) >= RATE_LIMIT:
            raise HTTPException(429, "تعداد درخواست‌ها زیاد است؛ یک دقیقه دیگر دوباره تلاش کن.")
        hits.append(now)


class TutorRequest(BaseModel):
    grade: int = Field(ge=1, le=9)
    subject: str = Field(min_length=1, max_length=80)
    question: str = Field(min_length=1, max_length=MAX_CHARS)
    mode: Literal["solve", "teach", "analyze", "generate"] = "solve"
    difficulty: Literal["آسان", "متوسط", "سخت", "ترکیبی"] = "ترکیبی"


class QuestionIn(BaseModel):
    id: str = Field(min_length=1, max_length=100)
    grade: int = Field(ge=1, le=9)
    subject: str = Field(min_length=1, max_length=80)
    chapter: str = Field(default="", max_length=120)
    topic: str = Field(default="", max_length=120)
    difficulty: Literal["آسان", "متوسط", "سخت"]
    type: Literal["mcq", "short", "truefalse"]
    question: str = Field(min_length=5, max_length=3000)
    options: list[str] = Field(default_factory=list, max_length=8)
    answer: str = Field(min_length=1, max_length=1000)
    explanation: str = Field(default="", max_length=3000)
    source: str = Field(default="", max_length=300)
    verified: bool = False


@app.get("/")
def root():
    return {"name": "Hamrah Houshmand API", "version": app.version, "docs": "/docs", "health": "/health"}


@app.get("/health")
def health():
    with db() as con:
        total = con.execute("SELECT COUNT(*) FROM questions").fetchone()[0]
    return {
        "ok": True,
        "service": "hamrah-houshmand-api",
        "model_configured": bool(os.getenv("OPENAI_API_KEY")),
        "model": MODEL,
        "question_count": total,
    }


@app.get("/v1/questions")
def questions(
    grade: int = Query(ge=1, le=9),
    subject: str = Query(min_length=1, max_length=80),
    difficulty: Literal["آسان", "متوسط", "سخت"] | None = None,
    chapter: str | None = Query(default=None, max_length=120),
    limit: int = Query(100, ge=1, le=300),
):
    sql = "SELECT * FROM questions WHERE grade=? AND subject=?"
    args: list[object] = [grade, subject]
    if difficulty:
        sql += " AND difficulty=?"
        args.append(difficulty)
    if chapter:
        sql += " AND chapter=?"
        args.append(chapter)
    sql += " ORDER BY verified DESC, chapter, id LIMIT ?"
    args.append(limit)
    with db() as con:
        rows = con.execute(sql, args).fetchall()
    return {
        "items": [{
            "id": r["id"], "grade": r["grade"], "subject": r["subject"],
            "chapter": r["chapter"], "topic": r["topic"], "difficulty": r["difficulty"],
            "type": r["kind"], "question": r["question"], "options": json.loads(r["options_json"]),
            "answer": r["answer"], "explanation": r["explanation"], "source": r["source"],
            "verified": bool(r["verified"]),
        } for r in rows],
        "count": len(rows),
    }


@app.post("/v1/questions/import")
def import_questions(items: list[QuestionIn], authorization: str | None = Header(default=None)):
    token = os.getenv("BANK_ADMIN_TOKEN", "")
    if not token or authorization != f"Bearer {token}":
        raise HTTPException(401, "Unauthorized")
    if len(items) > 500:
        raise HTTPException(413, "At most 500 questions per import")
    for q in items:
        if q.type == "mcq" and len(q.options) < 2:
            raise HTTPException(422, f"Question {q.id} requires at least two options.")
        if q.type == "truefalse" and len(q.options) not in (0, 2):
            raise HTTPException(422, f"Question {q.id} must have zero or two true/false options.")
    with db() as con:
        for q in items:
            con.execute("""INSERT INTO questions VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)
              ON CONFLICT(id) DO UPDATE SET grade=excluded.grade,subject=excluded.subject,
              chapter=excluded.chapter,topic=excluded.topic,difficulty=excluded.difficulty,
              kind=excluded.kind,question=excluded.question,options_json=excluded.options_json,
              answer=excluded.answer,explanation=excluded.explanation,source=excluded.source,
              verified=excluded.verified""",
              (q.id, q.grade, q.subject, q.chapter, q.topic, q.difficulty, q.type, q.question,
               json.dumps(q.options, ensure_ascii=False), q.answer, q.explanation, q.source, int(q.verified)))
    return {"imported": len(items)}


@app.post("/v1/tutor")
async def tutor(body: TutorRequest, request: Request):
    client_key = request.client.host if request.client else "unknown"
    enforce_tutor_limit(client_key)
    key = os.getenv("OPENAI_API_KEY")
    if not key:
        raise HTTPException(503, "هوش مصنوعی روی سرور پیکربندی نشده است؛ OPENAI_API_KEY را در تنظیمات سرور قرار بده.")
    with db() as con:
        rows = con.execute("""SELECT chapter,topic,difficulty,question,explanation,source,verified
          FROM questions WHERE grade=? AND subject=? ORDER BY verified DESC LIMIT 8""",
          (body.grade, body.subject)).fetchall()
    bank_context = "\n".join(
        f"- [{r['chapter']} / {r['topic']} / {r['difficulty']}] {r['question']} | {r['explanation']} | منبع: {r['source']} | تأییدشده: {bool(r['verified'])}"
        for r in rows
    )
    system = f"""تو آموزگار دقیق فارسی برای دانش‌آموزان پایه‌های ۱ تا ۹ هستی.
پایه: {body.grade}، درس: {body.subject}، حالت: {body.mode}، دشواری: {body.difficulty}.
صورت سؤال را دقیق تحلیل کن؛ داده‌ها و خواسته را جدا کن؛ راه‌حل مرحله‌به‌مرحله و متناسب با پایه ارائه بده؛ محاسبات را دوباره بررسی کن.
اگر اطلاعات کافی نیست یا پاسخ قطعی نیست، صریح بگو و حدس را جای واقعیت نگذار. منبع رسمی یا فصل کتاب را جعل نکن.
سؤال‌های بانک زیر فقط زمینه کمکی‌اند و اگر verified=false هستند، منبع رسمی محسوب نمی‌شوند:
{bank_context or 'برای این پایه و درس هنوز سؤال بانکی ثبت نشده.'}"""
    payload = {
        "model": MODEL,
        "instructions": system,
        "input": body.question,
        "max_output_tokens": MAX_OUTPUT_TOKENS,
        "reasoning": {"effort": os.getenv("OPENAI_REASONING_EFFORT", "medium")},
        "store": False,
    }
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(60.0, connect=10.0)) as client:
            response = await client.post(
                "https://api.openai.com/v1/responses",
                headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
                json=payload,
            )
    except httpx.TimeoutException:
        raise HTTPException(504, "پاسخ‌گویی هوش مصنوعی بیش از حد طول کشید؛ دوباره تلاش کن.")
    except httpx.RequestError:
        raise HTTPException(502, "ارتباط سرور با ارائه‌دهنده هوش مصنوعی برقرار نشد.")
    if response.status_code >= 400:
        # Do not expose provider response bodies or secrets to the app client.
        raise HTTPException(502, f"خطای سرویس هوش مصنوعی ({response.status_code})؛ تنظیمات مدل و اعتبار API را بررسی کن.")
    try:
        data = response.json()
    except ValueError:
        raise HTTPException(502, "پاسخ سرویس هوش مصنوعی قابل‌خواندن نبود.")
    text_out = data.get("output_text")
    if not text_out:
        chunks = []
        for item in data.get("output", []):
            for part in item.get("content", []):
                if part.get("type") == "output_text":
                    chunks.append(part.get("text", ""))
        text_out = "\n".join(chunks)
    return {"answer": text_out or "پاسخی از مدل دریافت نشد.", "model": MODEL, "bank_context_count": len(rows)}
