# 道路审查会议管理系统

FastAPI + SQLAlchemy + SQLite 后端，React 19 + TypeScript + Vite + BoardUI 前端。

## 目录结构
- `meeting-system-server/` 后端源码、迁移与测试脚本、依赖清单
- `meeting-system-web/`   前端源码、静态资源、依赖清单
- `*.md`                  开发文档、测试报告、变更记录

## 运行
后端（在 meeting-system-server 目录）：
```bash
python -m venv .venv && .venv/Scripts/activate
pip install -r requirements.txt
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```
数据库路径为相对工作目录的 `./meeting_system.db`，必须从 `meeting-system-server` 启动。
前端：`npm install && npm run dev`；生产构建后把 dist 复制到 `meeting-system-server/web/`。

## 账号
管理员 `admin / 123456`；测试账号密码 `Test@123456`。

本仓库不含数据库、依赖与构建产物。详见 `2026-12-02开发与修改记录.md`。
