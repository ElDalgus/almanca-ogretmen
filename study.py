from datetime import datetime, timezone
import json

import auth

VALID_NOTE_TYPES = ("kural", "kelime", "ipucu", "ozel")
NOTE_TYPE_LABELS = {
    "kural": "Kural / Tahta Özeti",
    "kelime": "Kelime Listesi",
    "ipucu": "İpucu",
    "ozel": "Özel Not",
}
VALID_KINDS = ("mcq", "vocab")


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def init_study_db(db_path: str | None = None) -> None:
    auth.init_db(db_path)
    with auth._connect(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS notes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                lesson_title TEXT NOT NULL DEFAULT '',
                exam TEXT NOT NULL DEFAULT '',
                level TEXT NOT NULL DEFAULT '',
                note_type TEXT NOT NULL DEFAULT 'kural',
                title TEXT NOT NULL,
                content TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS practice_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                lesson_title TEXT NOT NULL DEFAULT '',
                exam TEXT NOT NULL DEFAULT '',
                level TEXT NOT NULL DEFAULT '',
                kind TEXT NOT NULL DEFAULT 'mcq',
                question TEXT NOT NULL,
                options_json TEXT NOT NULL DEFAULT '[]',
                answer_index INTEGER NOT NULL DEFAULT 0,
                answer_text TEXT NOT NULL DEFAULT '',
                explanation TEXT NOT NULL DEFAULT '',
                attempts INTEGER NOT NULL DEFAULT 0,
                correct_count INTEGER NOT NULL DEFAULT 0,
                last_result TEXT,
                created_at TEXT NOT NULL,
                FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
            )
            """
        )


def add_note(
    user_id: int,
    title: str,
    content: str,
    note_type: str = "kural",
    lesson_title: str = "",
    exam: str = "",
    level: str = "",
    db_path: str | None = None,
) -> tuple[bool, str]:
    clean_title = (title or "").strip()[:140]
    clean_content = (content or "").strip()
    if not clean_title or not clean_content:
        return False, "Not başlığı ve içeriği boş olamaz."
    if note_type not in VALID_NOTE_TYPES:
        note_type = "ozel"

    init_study_db(db_path)
    with auth._connect(db_path) as conn:
        existing = conn.execute(
            """
            SELECT id FROM notes
            WHERE user_id = ? AND lower(title) = lower(?) AND content = ?
            LIMIT 1
            """,
            (user_id, clean_title, clean_content),
        ).fetchone()
        if existing is not None:
            return False, "Bu not zaten ders notlarında kayıtlı."

        conn.execute(
            """
            INSERT INTO notes (
                user_id, lesson_title, exam, level, note_type, title, content, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                user_id,
                (lesson_title or "").strip()[:140],
                (exam or "").strip()[:60],
                (level or "").strip()[:10],
                note_type,
                clean_title,
                clean_content,
                _now_iso(),
            ),
        )
    return True, "Ders notlarına kaydedildi."


def list_notes(
    user_id: int,
    search: str = "",
    note_type: str | None = None,
    level: str | None = None,
    db_path: str | None = None,
) -> list[dict]:
    init_study_db(db_path)
    query = "SELECT * FROM notes WHERE user_id = ?"
    params: list = [user_id]
    if note_type and note_type in VALID_NOTE_TYPES:
        query += " AND note_type = ?"
        params.append(note_type)
    if level and level != "Tümü":
        query += " AND level = ?"
        params.append(level)
    if (search or "").strip():
        like = f"%{search.strip()}%"
        query += " AND (title LIKE ? OR content LIKE ? OR lesson_title LIKE ?)"
        params.extend([like, like, like])
    query += " ORDER BY id DESC"

    with auth._connect(db_path) as conn:
        rows = conn.execute(query, params).fetchall()
        return [dict(r) for r in rows]


def update_note(
    user_id: int,
    note_id: int,
    title: str,
    content: str,
    note_type: str,
    db_path: str | None = None,
) -> tuple[bool, str]:
    clean_title = (title or "").strip()[:140]
    clean_content = (content or "").strip()
    if not clean_title or not clean_content:
        return False, "Not başlığı ve içeriği boş olamaz."
    if note_type not in VALID_NOTE_TYPES:
        note_type = "ozel"

    init_study_db(db_path)
    with auth._connect(db_path) as conn:
        cur = conn.execute(
            """
            UPDATE notes
            SET title = ?, content = ?, note_type = ?
            WHERE id = ? AND user_id = ?
            """,
            (clean_title, clean_content, note_type, note_id, user_id),
        )
        if cur.rowcount == 0:
            return False, "Not bulunamadı."
    return True, "Not güncellendi."


def delete_note(user_id: int, note_id: int, db_path: str | None = None) -> tuple[bool, str]:
    init_study_db(db_path)
    with auth._connect(db_path) as conn:
        cur = conn.execute(
            "DELETE FROM notes WHERE id = ? AND user_id = ?",
            (note_id, user_id),
        )
        if cur.rowcount == 0:
            return False, "Not bulunamadı."
    return True, "Not silindi."


def export_notes_markdown(notes: list[dict]) -> str:
    if not notes:
        return "# Almanca Ders Notlarım\n\nHenüz kayıtlı not yok.\n"
    lines = ["# Almanca Ders Notlarım", ""]
    for n in notes:
        tur = NOTE_TYPE_LABELS.get(n.get("note_type", "ozel"), n.get("note_type", ""))
        meta_parts = [p for p in [tur, n.get("level"), n.get("exam"), n.get("lesson_title")] if p]
        meta = " · ".join(meta_parts)
        lines.append(f"## {n.get('title', 'Not')}")
        if meta:
            lines.append(f"*{meta}* ({n.get('created_at', '')})")
        lines.append("")
        lines.append(n.get("content", ""))
        lines.append("")
        lines.append("---")
        lines.append("")
    return "\n".join(lines)


def format_slide_note(adim: dict) -> tuple[str, str]:
    title = (adim.get("baslik") or "Tahta Notu").strip()
    parts = []
    if adim.get("tahta_ozeti"):
        parts.append(f"**Özet / Kural:** {adim['tahta_ozeti'].strip()}")
    if adim.get("ogretmen_anlatimi"):
        parts.append(adim["ogretmen_anlatimi"].strip())
    ornekler = adim.get("ornekler") or []
    if ornekler:
        parts.append("**Örnekler:**")
        for ex in ornekler:
            pron = f" (/{ex['okunus']}/)" if ex.get("okunus") else ""
            parts.append(f"- **{ex.get('de', '')}**{pron} — {ex.get('tr', '')}")
    if adim.get("ipucu"):
        parts.append(f"**İpucu:** {adim['ipucu'].strip()}")
    return title, "\n\n".join(parts)


def format_vocab_note(ders_basligi: str, kelimeler: list[dict]) -> tuple[str, str]:
    title = f"{ders_basligi or 'Ders'} — Kelime Listesi"
    lines = []
    for k in kelimeler:
        art = f"[{k.get('artikel', '')}] " if k.get("artikel") else ""
        pron = f" (/{k['okunus']}/)" if k.get("okunus") else ""
        line = f"- {art}**{k.get('almanca', '')}**{pron} — {k.get('turkce', '')}"
        if k.get("ornek_de"):
            line += f"  \n  *Örnek:* {k['ornek_de']}"
            if k.get("ornek_tr"):
                line += f" — {k['ornek_tr']}"
        lines.append(line)
    return title, "\n".join(lines)


def add_practice_item(
    user_id: int,
    question: str,
    options: list[str] | None = None,
    answer_index: int = 0,
    answer_text: str = "",
    explanation: str = "",
    kind: str = "mcq",
    lesson_title: str = "",
    exam: str = "",
    level: str = "",
    db_path: str | None = None,
) -> tuple[bool, str]:
    clean_q = (question or "").strip()
    if not clean_q:
        return False, "Soru boş olamaz."
    if kind not in VALID_KINDS:
        kind = "mcq"

    clean_opts = [str(o).strip() for o in (options or []) if str(o).strip()]
    if kind == "mcq":
        if len(clean_opts) < 2:
            return False, "Çoktan seçmeli soruda en az 2 seçenek olmalıdır."
        answer_index = max(0, min(int(answer_index), len(clean_opts) - 1))
        final_answer_text = answer_text.strip() or clean_opts[answer_index]
    else:
        final_answer_text = (answer_text or "").strip()
        if not final_answer_text:
            return False, "Kelime cevabı boş olamaz."
        answer_index = 0

    init_study_db(db_path)
    with auth._connect(db_path) as conn:
        existing = conn.execute(
            """
            SELECT id FROM practice_items
            WHERE user_id = ? AND kind = ? AND lower(question) = lower(?)
            LIMIT 1
            """,
            (user_id, kind, clean_q),
        ).fetchone()
        if existing is not None:
            return False, "Bu alıştırma zaten kayıtlı."

        conn.execute(
            """
            INSERT INTO practice_items (
                user_id, lesson_title, exam, level, kind, question,
                options_json, answer_index, answer_text, explanation, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                user_id,
                (lesson_title or "").strip()[:140],
                (exam or "").strip()[:60],
                (level or "").strip()[:10],
                kind,
                clean_q,
                json.dumps(clean_opts, ensure_ascii=False),
                answer_index,
                final_answer_text,
                (explanation or "").strip(),
                _now_iso(),
            ),
        )
    return True, "Alıştırma eklendi."


def save_quiz_items(
    user_id: int,
    quiz: list[dict],
    lesson_title: str = "",
    exam: str = "",
    level: str = "",
    db_path: str | None = None,
) -> int:
    added = 0
    for q in quiz or []:
        ok, _ = add_practice_item(
            user_id=user_id,
            question=q.get("soru", ""),
            options=q.get("secenekler", []),
            answer_index=q.get("dogru_index", 0),
            explanation=q.get("aciklama", ""),
            kind="mcq",
            lesson_title=lesson_title,
            exam=exam,
            level=level,
            db_path=db_path,
        )
        if ok:
            added += 1
    return added


def save_vocab_practice_items(
    user_id: int,
    kelimeler: list[dict],
    lesson_title: str = "",
    exam: str = "",
    level: str = "",
    db_path: str | None = None,
) -> int:
    added = 0
    for k in kelimeler or []:
        alm = (k.get("almanca") or "").strip()
        tr = (k.get("turkce") or "").strip()
        if not alm or not tr:
            continue
        explanation_parts = []
        if k.get("artikel") and k.get("artikel") != "diğer":
            explanation_parts.append(f"Tür/Artikel: {k['artikel']}")
        if k.get("okunus"):
            explanation_parts.append(f"Okunuş: /{k['okunus']}/")
        if k.get("ornek_de"):
            ornek = k["ornek_de"]
            if k.get("ornek_tr"):
                ornek += f" — {k['ornek_tr']}"
            explanation_parts.append(f"Örnek: {ornek}")

        ok, _ = add_practice_item(
            user_id=user_id,
            question=alm,
            answer_text=tr,
            explanation="\n".join(explanation_parts),
            kind="vocab",
            lesson_title=lesson_title,
            exam=exam,
            level=level,
            db_path=db_path,
        )
        if ok:
            added += 1
    return added


def list_practice_items(
    user_id: int,
    mode: str = "Tümü",
    level: str | None = None,
    kind: str | None = None,
    db_path: str | None = None,
) -> list[dict]:
    init_study_db(db_path)
    query = "SELECT * FROM practice_items WHERE user_id = ?"
    params: list = [user_id]
    if mode == "Sadece Yanlışlarım":
        query += " AND last_result = 'wrong'"
    elif mode == "Henüz Çözülmemişler":
        query += " AND attempts = 0"
    if level and level != "Tümü":
        query += " AND level = ?"
        params.append(level)
    if kind and kind in VALID_KINDS:
        query += " AND kind = ?"
        params.append(kind)
    query += " ORDER BY CASE WHEN last_result = 'wrong' THEN 0 WHEN attempts = 0 THEN 1 ELSE 2 END, id DESC"

    with auth._connect(db_path) as conn:
        rows = conn.execute(query, params).fetchall()

    items = []
    for r in rows:
        item = dict(r)
        try:
            item["options"] = json.loads(item.get("options_json") or "[]")
        except ValueError:
            item["options"] = []
        items.append(item)
    return items


def record_practice_result(
    user_id: int,
    item_id: int,
    is_correct: bool,
    db_path: str | None = None,
) -> None:
    init_study_db(db_path)
    with auth._connect(db_path) as conn:
        conn.execute(
            """
            UPDATE practice_items
            SET attempts = attempts + 1,
                correct_count = correct_count + ?,
                last_result = ?
            WHERE id = ? AND user_id = ?
            """,
            (1 if is_correct else 0, "correct" if is_correct else "wrong", item_id, user_id),
        )


def delete_practice_item(
    user_id: int,
    item_id: int,
    db_path: str | None = None,
) -> tuple[bool, str]:
    init_study_db(db_path)
    with auth._connect(db_path) as conn:
        cur = conn.execute(
            "DELETE FROM practice_items WHERE id = ? AND user_id = ?",
            (item_id, user_id),
        )
        if cur.rowcount == 0:
            return False, "Alıştırma bulunamadı."
    return True, "Alıştırma silindi."


def get_study_stats(user_id: int, db_path: str | None = None) -> dict:
    init_study_db(db_path)
    with auth._connect(db_path) as conn:
        n_rows = conn.execute(
            "SELECT note_type, COUNT(*) AS cnt FROM notes WHERE user_id = ? GROUP BY note_type",
            (user_id,),
        ).fetchall()
        p_row = conn.execute(
            """
            SELECT
                COUNT(*) AS total,
                COALESCE(SUM(attempts), 0) AS attempts,
                COALESCE(SUM(correct_count), 0) AS correct,
                COALESCE(SUM(CASE WHEN last_result = 'wrong' THEN 1 ELSE 0 END), 0) AS wrong
            FROM practice_items
            WHERE user_id = ?
            """,
            (user_id,),
        ).fetchone()

    by_type = {r["note_type"]: int(r["cnt"]) for r in n_rows}
    total_notes = sum(by_type.values())
    attempts = int(p_row["attempts"])
    correct = int(p_row["correct"])
    accuracy = round((correct / attempts) * 100) if attempts > 0 else 0
    return {
        "total_notes": total_notes,
        "notes_by_type": by_type,
        "total_practice": int(p_row["total"]),
        "attempts": attempts,
        "correct": correct,
        "wrong": int(p_row["wrong"]),
        "accuracy": accuracy,
    }


def get_global_study_counts(db_path: str | None = None) -> dict:
    init_study_db(db_path)
    with auth._connect(db_path) as conn:
        n = conn.execute("SELECT COUNT(*) AS cnt FROM notes").fetchone()["cnt"]
        p = conn.execute("SELECT COUNT(*) AS cnt FROM practice_items").fetchone()["cnt"]
    return {"notes": int(n), "practice_items": int(p)}
