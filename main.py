# main.py —— 预订系统 API
# 核心：时段冲突检测（重叠区间公式）+ 条件更新门闩防并发双订
# 重叠公式：两时段 [a1,a2) 与 [b1,b2) 重叠 ⟺ a1 < b2 AND b1 < a2（半开区间）
import datetime
import sqlite3

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from db import get_conn, init_db

app = FastAPI(title="预订系统")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
init_db()


class ServiceIn(BaseModel):
    name: str
    duration_min: int
    price: float = 0
    color: str = "#6366f1"


class BookingIn(BaseModel):
    service_id: int
    customer: str
    phone: str = ""
    date: str
    start_time: str
    note: str = ""


# ---------- 健康 ----------
@app.get("/healthz")
def healthz():
    return {"status": "ok"}


def validate_time(t: str) -> bool:
    try:
        datetime.time.fromisoformat(t)
        return True
    except ValueError:
        return False


# ---------- 服务 ----------
@app.get("/api/services")
def list_services():
    conn = get_conn()
    rows = conn.execute("SELECT * FROM services ORDER BY id").fetchall()
    conn.close()
    return {"services": [dict(r) for r in rows]}


@app.post("/api/services")
def create_service(body: ServiceIn):
    if not body.name.strip() or body.duration_min <= 0:
        raise HTTPException(400, "服务名和时长必填")
    conn = get_conn()
    cur = conn.execute("INSERT INTO services (name, duration_min, price, color) VALUES (?,?,?,?)",
                       (body.name, body.duration_min, body.price, body.color))
    conn.commit()
    conn.close()
    return {"ok": True, "id": cur.lastrowid}


# ---------- 预订 ----------
@app.get("/api/bookings")
def list_bookings(date: str = ""):
    """当天或指定日期的预订（时间排序）"""
    conn = get_conn()
    sql = """SELECT b.*, s.name service_name, s.duration_min, s.price, s.color
             FROM bookings b JOIN services s ON s.id=b.service_id"""
    params = []
    if date:
        sql += " WHERE b.date=?"
        params.append(date)
    sql += " ORDER BY b.date, b.start_time"
    rows = conn.execute(sql, params).fetchall()
    conn.close()
    return {"bookings": [dict(r) for r in rows]}


@app.post("/api/bookings")
def create_booking(body: BookingIn):
    """创建预订。核心：时段冲突检测。
    流程：校验服务/时间 → 检查重叠（门闩）→ 插入。
    并发防双订：BEGIN IMMEDIATE 写锁 + 事务内查重 + 插入。"""
    # 校验
    if not body.customer.strip():
        raise HTTPException(400, "客户名不能为空")
    if not body.date or not body.start_time:
        raise HTTPException(400, "日期和开始时间必填")
    try:
        datetime.date.fromisoformat(body.date)
    except ValueError:
        raise HTTPException(400, "日期格式须 YYYY-MM-DD")
    if not validate_time(body.start_time):
        raise HTTPException(400, "时间格式须 HH:MM")

    conn = get_conn()
    svc = conn.execute("SELECT * FROM services WHERE id=?", (body.service_id,)).fetchone()
    if not svc:
        conn.close()
        raise HTTPException(404, "服务不存在")

    # 算结束时间 = 开始 + 服务时长
    st = datetime.datetime.strptime(body.start_time, "%H:%M")
    et = (st + datetime.timedelta(minutes=svc["duration_min"])).strftime("%H:%M")

    # 冲突检测 + 插入放一个写锁事务，防并发双订
    conn.execute("BEGIN IMMEDIATE")
    try:
        overlap = conn.execute(
            "SELECT COUNT(*) FROM bookings WHERE date=? AND status!='cancelled' "
            "AND start_time < ? AND end_time > ?",
            (body.date, et, body.start_time)).fetchone()[0]
        if overlap:
            conn.rollback()
            conn.close()
            raise HTTPException(409, "该时段已被预订，请换时间")
        cur = conn.execute(
            "INSERT INTO bookings (service_id, customer, phone, date, start_time, end_time, status, note) "
            "VALUES (?,?,?,?,?,?, 'pending', ?)",
            (body.service_id, body.customer, body.phone, body.date, body.start_time, et, body.note))
        conn.commit()
        conn.close()
    except sqlite3.Error:
        conn.rollback()
        conn.close()
        raise HTTPException(500, "预订失败")
    return {"ok": True, "id": cur.lastrowid, "end_time": et}


@app.put("/api/bookings/{bid}/status")
def update_booking_status(bid: int, status: str = ""):
    """确认/取消。条件更新门闩：只允许 pending → confirmed/cancelled。
    并发双确认：第二次 rowcount=0 → 409。"""
    if status not in ("confirmed", "cancelled"):
        raise HTTPException(400, "状态须为 confirmed / cancelled")
    conn = get_conn()
    cur = conn.execute(
        "UPDATE bookings SET status=? WHERE id=? AND status='pending'", (status, bid))
    conn.commit()
    conn.close()
    if cur.rowcount == 0:
        # 可能不存在，或已被处理过（非 pending）
        conn = get_conn()
        b = conn.execute("SELECT status FROM bookings WHERE id=?", (bid,)).fetchone()
        conn.close()
        if not b:
            raise HTTPException(404, "预订不存在")
        raise HTTPException(409, f"该预订当前状态为 {b['status']}，无法操作")
    return {"ok": True, "status": status}


@app.delete("/api/bookings/{bid}")
def delete_booking(bid: int):
    conn = get_conn()
    cur = conn.execute("DELETE FROM bookings WHERE id=?", (bid,))
    conn.commit()
    conn.close()
    if cur.rowcount == 0:
        raise HTTPException(404, "预订不存在")
    return {"ok": True}


# ---------- 可约时段（按服务算推荐时段） ----------
@app.get("/api/slots")
def available_slots(date: str = "", service_id: int = 0):
    """生成当天可选时段（10:00-18:00 每 30 分钟一格），过滤已被占用的。
    返回含 已占用 标记的完整网格。"""
    conn = get_conn()
    # 当天已被订的时段（非取消）
    occupied = conn.execute(
        "SELECT start_time, end_time FROM bookings WHERE date=? AND status!='cancelled'",
        (date or datetime.date.today().isoformat(),)).fetchall()
    conn.close()
    occ = [(r["start_time"], r["end_time"]) for r in occupied]
    # 生成 10:00-18:00 每 30 分钟格子
    slots = []
    t = datetime.datetime.strptime("10:00", "%H:%M")
    end = datetime.datetime.strptime("18:00", "%H:%M")
    while t < end:
        s = t.strftime("%H:%M")
        e = (t + datetime.timedelta(minutes=30)).strftime("%H:%M")
        taken = any(s < oe and os_ < e for os_, oe in occ)  # 格子与已订时段重叠
        slots.append({"start": s, "end": e, "available": not taken})
        t += datetime.timedelta(minutes=30)
    return {"slots": slots}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8095)
