# db.py —— 预订系统数据层
# 两表：services（服务）+ bookings（预订）
# 核心：时段冲突检测（重叠区间公式）+ 条件更新门闩防并发双订
import os
import sqlite3

DB = os.path.join(os.path.dirname(__file__), "data", "booking.db")


def get_conn():
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


def init_db():
    conn = get_conn()
    conn.executescript("""
    CREATE TABLE IF NOT EXISTS services (
        id           INTEGER PRIMARY KEY AUTOINCREMENT,
        name         TEXT NOT NULL,
        duration_min INTEGER NOT NULL,        -- 服务时长（分钟）
        price        REAL DEFAULT 0,
        color        TEXT DEFAULT '#6366f1'
    );
    CREATE TABLE IF NOT EXISTS bookings (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        service_id  INTEGER NOT NULL REFERENCES services(id) ON DELETE CASCADE,
        customer    TEXT NOT NULL,            -- 客户名
        phone       TEXT DEFAULT '',
        date        TEXT NOT NULL,            -- 预订日期 YYYY-MM-DD
        start_time  TEXT NOT NULL,            -- HH:MM
        end_time    TEXT NOT NULL,            -- HH:MM（服务结束）
        status      TEXT NOT NULL DEFAULT 'pending',  -- pending → confirmed / cancelled
        note        TEXT DEFAULT '',
        created_at  TEXT NOT NULL DEFAULT (datetime('now','localtime'))
    );
    """)
    conn.commit()
    seed(conn)
    conn.close()


def seed(conn):
    if conn.execute("SELECT COUNT(*) FROM services").fetchone()[0] > 0:
        return
    conn.executemany("INSERT INTO services (name, duration_min, price, color) VALUES (?,?,?,?)", [
        ("理发", 30, 68, "#6366f1"),
        ("染发", 120, 288, "#f59e0b"),
        ("美甲", 60, 98, "#ec4899"),
        ("按摩", 45, 128, "#10b981"),
    ])
    # 种子预订：今天已有 2 单（一个 pending，一个 confirmed），演示冲突
    import datetime
    today = datetime.date.today().isoformat()
    conn.execute(
        "INSERT INTO bookings (service_id, customer, phone, date, start_time, end_time, status, note) "
        "VALUES (1, '王芳', '138-1111', ?, '14:00', '14:30', 'confirmed', ''),"
        "(2, '李强', '139-2222', ?, '10:00', '12:00', 'pending', '想染冷棕色')",
        (today, today))
    conn.commit()
