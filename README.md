# 预订系统 #19

服务预约 + 时段冲突检测（事务高级）+ 状态门闩。

## 功能

- 服务 CRUD（时长/价格/颜色）
- 选服务→日期→时段网格
- 当日时间轴 + 确认/取消

## 核心设计

- 重叠区间公式：两时段 [a1,a2) 与 [b1,b2) 重叠 ⟺ a1<b2 AND b1<a2（半开区间）
- 冲突检测放 BEGIN IMMEDIATE 写锁事务（查重+插入原子，防并发双订同一时段）
- 状态门闩 UPDATE...WHERE status='pending' + rowcount 判重，二次确认 409
- 可约时段网格 10:00-18:00 每 30 分钟，过滤与已订重叠的

## 技术栈

- 后端：Python FastAPI + SQLite
- 前端：React 19 + Vite + Tailwind v4
- 部署：Docker Compose（web + nginx 双容器）

## 演示

- 线上（VM）：http://192.168.169.133:8095/

## 本地运行

```bash
.venv/bin/python -m uvicorn main:app --app-dir projects/booking-v1 --port 8095
cd projects/booking-v1/frontend && npm install && npm run dev   # http://localhost:5188
```

## 验收

- 本地 12/12 ALL GREEN → 线上 12/12 ALL GREEN
