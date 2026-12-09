import sqlite3
from datetime import datetime
from typing import Optional, List, Dict, Any

DB_NAME = "agent_system.db"

def get_connection():
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_connection()
    cursor = conn.cursor()

    # ۱. جدول مخاطبین (Eligible list)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS contacts (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        phone_number TEXT UNIQUE NOT NULL,
        status TEXT CHECK(status IN ('eligible', 'answered', 'opt-out')) NOT NULL DEFAULT 'eligible',
        last_called_at TIMESTAMP
    )
    """)

    # ۲. جدول ترجیحات خودرویی (Car Preferences)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS car_preferences (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        call_id TEXT NOT NULL,
        phone_number TEXT NOT NULL,
        prompt_version TEXT NOT NULL,
        intent TEXT NOT NULL,
        make TEXT,
        body_type_or_model TEXT,
        budget TEXT,
        complete TEXT NOT NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """)

    # ۳. لاگ کامل تماس‌ها (برای ساخت Dashboard و Traces)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS call_logs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        call_id TEXT NOT NULL,
        phone_number TEXT NOT NULL,
        prompt_version TEXT NOT NULL,
        transcript TEXT NOT NULL,
        extracted_intent TEXT NOT NULL,
        safety_gate_passed BOOLEAN NOT NULL,
        safety_gate_reason TEXT,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """)

    conn.commit()
    conn.close()

def seed_sample_contacts():
    """تزریق شماره‌های تستی اولیه"""
    contacts = [
        ("09121111111", "eligible"),  # مورد تستی اول: موفق
        ("09122222222", "eligible"),  # مورد تستی دوم: نویزی
        ("09123333333", "eligible"),  # مورد تستی سوم: مبهم
        ("09124444444", "eligible"),  # مورد تستی چهارم: Out of scope
        ("09125555555", "opt-out"),   # نباید تماس گرفته شود
    ]
    conn = get_connection()
    cursor = conn.cursor()
    for phone, status in contacts:
        cursor.execute(
            "INSERT OR IGNORE INTO contacts (phone_number, status) VALUES (?, ?)",
            (phone, status)
        )
    conn.commit()
    conn.close()

def get_eligible_contacts() -> List[sqlite3.Row]:
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM contacts WHERE status = 'eligible'")
    rows = cursor.fetchall()
    conn.close()
    return rows

def update_contact_status(phone_number: str, status: str):
    conn = get_connection()
    cursor = conn.cursor()
    now = datetime.now().isoformat()
    cursor.execute(
        "UPDATE contacts SET status = ?, last_called_at = ? WHERE phone_number = ?",
        (status, now, phone_number)
    )
    conn.commit()
    conn.close()

def insert_car_preference(call_id: str, phone: str, prompt_version: str, intent_data: Dict[str, Any]):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO car_preferences (call_id, phone_number, prompt_version, intent, make, body_type_or_model, budget, complete)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        call_id,
        phone,
        prompt_version,
        intent_data.get("intent"),
        intent_data.get("make") or None,
        intent_data.get("body_type_or_model") or None,
        intent_data.get("budget") or None,
        intent_data.get("complete")
    ))
    conn.commit()
    conn.close()

def log_call(call_id: str, phone: str, prompt_ver: str, transcript: str, intent_json: str, passed: bool, reason: str):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO call_logs (call_id, phone_number, prompt_version, transcript, extracted_intent, safety_gate_passed, safety_gate_reason)
        VALUES (?, ?, ?, ?, ?, ?, ?)
    """, (call_id, phone, prompt_ver, transcript, intent_json, passed, reason))
    conn.commit()
    conn.close()

if __name__ == "__main__":
    init_db()
    seed_sample_contacts()
    print("Database initialized & seeded successfully.")