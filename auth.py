from datetime import datetime, timezone
import hashlib
import hmac
import os
import re
import secrets
import sqlite3
import sys

DEFAULT_DB_PATH = os.environ.get(
    "APP_DB_PATH",
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "users.db"),
)

PBKDF2_ITERATIONS = 260_000
USERNAME_RE = re.compile(r"^[a-z0-9_.-]{3,32}$")
VALID_ROLES = ("admin", "user")

PUBLIC_COLUMNS = (
    "id, username, display_name, role, is_active, "
    "preferred_exam, preferred_level, lesson_count, message_count, "
    "created_at, last_login_at"
)


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def _connect(db_path: str | None = None) -> sqlite3.Connection:
    path = db_path or DEFAULT_DB_PATH
    parent = os.path.dirname(os.path.abspath(path))
    if parent:
        os.makedirs(parent, exist_ok=True)
    conn = sqlite3.connect(path, timeout=10)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA journal_mode=WAL")
    except sqlite3.Error:
        pass
    return conn


def init_db(db_path: str | None = None) -> None:
    with _connect(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL UNIQUE COLLATE NOCASE,
                password_hash TEXT NOT NULL,
                display_name TEXT NOT NULL DEFAULT '',
                role TEXT NOT NULL DEFAULT 'user' CHECK(role IN ('admin', 'user')),
                is_active INTEGER NOT NULL DEFAULT 1,
                preferred_exam TEXT NOT NULL DEFAULT 'Goethe-Zertifikat',
                preferred_level TEXT NOT NULL DEFAULT 'A1',
                lesson_count INTEGER NOT NULL DEFAULT 0,
                message_count INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                last_login_at TEXT
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS meta (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            )
            """
        )


def normalize_username(username: str) -> str:
    return (username or "").strip().lower()


def validate_username(username: str) -> tuple[bool, str]:
    normalized = normalize_username(username)
    if not USERNAME_RE.match(normalized):
        return (
            False,
            "Kullanıcı adı 3-32 karakter olmalı ve sadece harf, rakam, '.', '_' veya '-' içermelidir.",
        )
    return True, normalized


def validate_password(password: str) -> tuple[bool, str]:
    if not password or len(password) < 6:
        return False, "Şifre en az 6 karakter olmalıdır."
    return True, ""


def is_valid_password_hash(stored_hash: str) -> bool:
    try:
        scheme, iter_str, salt_hex, expected_hex = (stored_hash or "").strip().split("$", 3)
        if scheme != "pbkdf2_sha256":
            return False
        int(iter_str)
        bytes.fromhex(salt_hex)
        bytes.fromhex(expected_hex)
        return True
    except (ValueError, AttributeError):
        return False


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt,
        PBKDF2_ITERATIONS,
    )
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        scheme, iter_str, salt_hex, expected_hex = stored_hash.split("$", 3)
        if scheme != "pbkdf2_sha256":
            return False
        iterations = int(iter_str)
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(expected_hex)
    except (ValueError, AttributeError):
        return False

    actual = hashlib.pbkdf2_hmac(
        "sha256",
        (password or "").encode("utf-8"),
        salt,
        iterations,
    )
    return hmac.compare_digest(actual, expected)


def _get_meta(conn: sqlite3.Connection, key: str) -> str | None:
    row = conn.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
    return row["value"] if row is not None else None


def _set_meta(conn: sqlite3.Connection, key: str, value: str) -> None:
    conn.execute(
        """
        INSERT INTO meta (key, value) VALUES (?, ?)
        ON CONFLICT(key) DO UPDATE SET value = excluded.value
        """,
        (key, value),
    )


def _secret_fingerprint(conn: sqlite3.Connection, normalized_username: str, secret_value: str) -> str:
    key_hex = _get_meta(conn, "admin_sig_key")
    if not key_hex:
        key_hex = secrets.token_bytes(32).hex()
        _set_meta(conn, "admin_sig_key", key_hex)
    payload = f"{normalized_username}\x00{secret_value}".encode("utf-8")
    return hmac.new(bytes.fromhex(key_hex), payload, hashlib.sha256).hexdigest()


def ensure_admin(
    username: str,
    password: str | None = None,
    password_hash: str | None = None,
    db_path: str | None = None,
) -> bool:
    ok, normalized = validate_username(username)
    if not ok:
        return False

    clean_hash = (password_hash or "").strip()
    if clean_hash and not is_valid_password_hash(clean_hash):
        return False
    secret_source = clean_hash if clean_hash else (password or "")
    if not secret_source:
        return False

    init_db(db_path)
    with _connect(db_path) as conn:
        current_sig = _secret_fingerprint(conn, normalized, secret_source)
        saved_sig = _get_meta(conn, "admin_secret_sig")

        row = conn.execute(
            "SELECT id, role, is_active FROM users WHERE username = ?",
            (normalized,),
        ).fetchone()
        if row is not None and row["role"] == "admin" and saved_sig == current_sig:
            if not row["is_active"] and _active_admin_count(conn) == 0:
                conn.execute("UPDATE users SET is_active = 1 WHERE id = ?", (row["id"],))
            return False

        final_hash = clean_hash if clean_hash else hash_password(secret_source)

        if row is not None:
            conn.execute(
                "UPDATE users SET role = 'admin', is_active = 1, password_hash = ? WHERE id = ?",
                (final_hash, row["id"]),
            )
            _set_meta(conn, "admin_secret_sig", current_sig)
            return False

        conn.execute(
            """
            INSERT INTO users (username, password_hash, display_name, role, is_active, created_at)
            VALUES (?, ?, ?, 'admin', 1, ?)
            """,
            (normalized, final_hash, normalized, _now_iso()),
        )
        _set_meta(conn, "admin_secret_sig", current_sig)
        return True


def has_admin(db_path: str | None = None) -> bool:
    init_db(db_path)
    with _connect(db_path) as conn:
        row = conn.execute(
            "SELECT 1 FROM users WHERE role = 'admin' AND is_active = 1 LIMIT 1"
        ).fetchone()
        return row is not None


def create_user(
    username: str,
    password: str,
    display_name: str = "",
    role: str = "user",
    db_path: str | None = None,
) -> tuple[bool, str]:
    ok_user, result = validate_username(username)
    if not ok_user:
        return False, result
    normalized = result

    ok_pw, pw_error = validate_password(password)
    if not ok_pw:
        return False, pw_error

    if role not in VALID_ROLES:
        return False, "Geçersiz rol."

    clean_display = (display_name or "").strip()[:60] or normalized

    init_db(db_path)
    try:
        with _connect(db_path) as conn:
            conn.execute(
                """
                INSERT INTO users (username, password_hash, display_name, role, is_active, created_at)
                VALUES (?, ?, ?, ?, 1, ?)
                """,
                (normalized, hash_password(password), clean_display, role, _now_iso()),
            )
    except sqlite3.IntegrityError:
        return False, "Bu kullanıcı adı zaten alınmış."
    return True, "Hesap oluşturuldu."


def authenticate(
    username: str,
    password: str,
    db_path: str | None = None,
) -> tuple[dict | None, str]:
    normalized = normalize_username(username)
    if not normalized or not password:
        return None, "Kullanıcı adı ve şifre girin."

    init_db(db_path)
    with _connect(db_path) as conn:
        row = conn.execute(
            f"SELECT {PUBLIC_COLUMNS}, password_hash FROM users WHERE username = ?",
            (normalized,),
        ).fetchone()
        if row is None or not verify_password(password, row["password_hash"]):
            return None, "Kullanıcı adı veya şifre hatalı."
        if not row["is_active"]:
            return None, "Bu hesap pasif durumda. Yöneticiyle iletişime geçin."

        now = _now_iso()
        conn.execute(
            "UPDATE users SET last_login_at = ? WHERE id = ?",
            (now, row["id"]),
        )
        user = {k: row[k] for k in row.keys() if k != "password_hash"}
        user["last_login_at"] = now
        return user, ""


def get_user_by_id(user_id: int, db_path: str | None = None) -> dict | None:
    init_db(db_path)
    with _connect(db_path) as conn:
        row = conn.execute(
            f"SELECT {PUBLIC_COLUMNS} FROM users WHERE id = ?",
            (user_id,),
        ).fetchone()
        return dict(row) if row is not None else None


def list_users(db_path: str | None = None) -> list[dict]:
    init_db(db_path)
    with _connect(db_path) as conn:
        rows = conn.execute(
            f"SELECT {PUBLIC_COLUMNS} FROM users ORDER BY id ASC"
        ).fetchall()
        return [dict(r) for r in rows]


def update_preferences(
    user_id: int,
    exam: str,
    level: str,
    db_path: str | None = None,
) -> None:
    init_db(db_path)
    with _connect(db_path) as conn:
        conn.execute(
            "UPDATE users SET preferred_exam = ?, preferred_level = ? WHERE id = ?",
            (exam, level, user_id),
        )


def increment_usage(
    user_id: int,
    lessons: int = 0,
    messages: int = 0,
    db_path: str | None = None,
) -> None:
    init_db(db_path)
    with _connect(db_path) as conn:
        conn.execute(
            """
            UPDATE users
            SET lesson_count = lesson_count + ?,
                message_count = message_count + ?
            WHERE id = ?
            """,
            (lessons, messages, user_id),
        )


def change_own_password(
    user_id: int,
    current_password: str,
    new_password: str,
    db_path: str | None = None,
) -> tuple[bool, str]:
    ok_pw, pw_error = validate_password(new_password)
    if not ok_pw:
        return False, pw_error

    init_db(db_path)
    with _connect(db_path) as conn:
        row = conn.execute(
            "SELECT password_hash FROM users WHERE id = ?",
            (user_id,),
        ).fetchone()
        if row is None or not verify_password(current_password, row["password_hash"]):
            return False, "Mevcut şifre hatalı."

        conn.execute(
            "UPDATE users SET password_hash = ? WHERE id = ?",
            (hash_password(new_password), user_id),
        )
    return True, "Şifren güncellendi."


def _active_admin_count(conn: sqlite3.Connection) -> int:
    row = conn.execute(
        "SELECT COUNT(*) AS cnt FROM users WHERE role = 'admin' AND is_active = 1"
    ).fetchone()
    return int(row["cnt"])


def admin_set_password(
    target_user_id: int,
    new_password: str,
    db_path: str | None = None,
) -> tuple[bool, str]:
    ok_pw, pw_error = validate_password(new_password)
    if not ok_pw:
        return False, pw_error

    init_db(db_path)
    with _connect(db_path) as conn:
        cur = conn.execute(
            "UPDATE users SET password_hash = ? WHERE id = ?",
            (hash_password(new_password), target_user_id),
        )
        if cur.rowcount == 0:
            return False, "Kullanıcı bulunamadı."
    return True, "Kullanıcı şifresi sıfırlandı."


def admin_set_role(
    actor_id: int,
    target_user_id: int,
    new_role: str,
    db_path: str | None = None,
) -> tuple[bool, str]:
    if new_role not in VALID_ROLES:
        return False, "Geçersiz rol."
    if actor_id == target_user_id and new_role != "admin":
        return False, "Kendi admin yetkini kaldıramazsın."

    init_db(db_path)
    with _connect(db_path) as conn:
        row = conn.execute(
            "SELECT role, is_active FROM users WHERE id = ?",
            (target_user_id,),
        ).fetchone()
        if row is None:
            return False, "Kullanıcı bulunamadı."
        if (
            row["role"] == "admin"
            and row["is_active"]
            and new_role != "admin"
            and _active_admin_count(conn) <= 1
        ):
            return False, "Sistemde en az bir aktif admin kalmalıdır."

        conn.execute(
            "UPDATE users SET role = ? WHERE id = ?",
            (new_role, target_user_id),
        )
    return True, "Kullanıcı rolü güncellendi."


def admin_set_active(
    actor_id: int,
    target_user_id: int,
    is_active: bool,
    db_path: str | None = None,
) -> tuple[bool, str]:
    if actor_id == target_user_id and not is_active:
        return False, "Kendi hesabını pasif yapamazsın."

    init_db(db_path)
    with _connect(db_path) as conn:
        row = conn.execute(
            "SELECT role, is_active FROM users WHERE id = ?",
            (target_user_id,),
        ).fetchone()
        if row is None:
            return False, "Kullanıcı bulunamadı."
        if (
            row["role"] == "admin"
            and row["is_active"]
            and not is_active
            and _active_admin_count(conn) <= 1
        ):
            return False, "Son aktif admin pasif yapılamaz."

        conn.execute(
            "UPDATE users SET is_active = ? WHERE id = ?",
            (1 if is_active else 0, target_user_id),
        )
    return True, "Kullanıcı durumu güncellendi."


def admin_delete_user(
    actor_id: int,
    target_user_id: int,
    db_path: str | None = None,
) -> tuple[bool, str]:
    if actor_id == target_user_id:
        return False, "Kendi hesabını silemezsin."

    init_db(db_path)
    with _connect(db_path) as conn:
        row = conn.execute(
            "SELECT role, is_active FROM users WHERE id = ?",
            (target_user_id,),
        ).fetchone()
        if row is None:
            return False, "Kullanıcı bulunamadı."
        if (
            row["role"] == "admin"
            and row["is_active"]
            and _active_admin_count(conn) <= 1
        ):
            return False, "Son aktif admin silinemez."

        conn.execute("DELETE FROM users WHERE id = ?", (target_user_id,))
    return True, "Kullanıcı silindi."


if __name__ == "__main__":
    if len(sys.argv) >= 2 and sys.argv[1] == "--hash":
        import getpass

        pw = getpass.getpass("Hashlenecek şifre: ")
        print(hash_password(pw))
    else:
        print("Kullanım: python3 auth.py --hash")
