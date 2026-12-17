# AI Customer Service MVP

This repository contains the MVP scaffold for a real-time voice customer-service system.

## Expert Echo 文字访谈

使用 Python 3.11+、Node.js 22.12+，从仓库根目录启动。首次安装运行 `npm --prefix front ci`。

1. 终端一运行 `make dev-backend`，启动本机 API 网关（8080）。该命令固定使用 SQLite，忽略环境中的 REL_DB_DRIVER，不需要 MySQL。
2. 终端二运行 `make dev-frontend`，打开终端显示的 http://127.0.0.1:5173 。
3. 选择 VE-BO → 开始访谈 → 确认开始。提交回答后可刷新继续，结束后查看原文。再次进入可切换历史访谈。
4. 选择“预览访谈”可独立浏览示例，不写入访谈记录。

Vite 将 /v1 代理到本机网关。GET /v1/interviews/{project} 读取记录，POST 使用 start、answer、finish 操作。文字回答按原文写入 services/api-gateway/data/aics.sqlite3，使用文件型 SQLite，无需 Docker。浏览器本地存储持有访问凭据，请保持相同地址和浏览器。清除浏览器数据会失去访问入口，不会删除数据库记录。仅供本机开发，无账号认证。请勿提交敏感信息。

Word 仍在浏览器解析。文字访谈使用预设问题，不调用模型。首页统计、语音及摘要均为示例。运行 `cd front && npm test` 使用本机 Chrome 和独立测试数据库验证流程。

## Project Layout

```text
apps/       # frontend apps (widget-web, admin-web)
services/   # backend services (gateway, dialog, rtc, asr, tts, retrieval)
libs/       # shared contracts and common utilities
tests/      # integration/e2e tests
docs/       # design docs, ADRs, release checklists
ops/        # local runtime assets (docker compose, env templates)
```

## Quick Start

1. Copy environment template:
   - `cp .env.example .env`
2. Start local dependencies:
   - `make setup`
3. Run checks:
   - `make lint`
   - `make test`
   - `make test-contracts`
   - `make install-dialog`
   - `make test-dialog`
   - `make test-e2e`

## Make Targets

- `make setup`: start mysql/milvus/redis with docker compose.
- `make down`: stop local dependencies.
- `make lint`: scaffold-level checks.
- `make test`: scaffold smoke tests.
- `make test-contracts`: validate API and WS contract artifacts.
- `make install-dialog`: install LangChain/LangGraph dependencies for dialog manager.
- `make test-dialog`: run dialog-manager LangGraph unit tests.
- `make test-e2e`: run end-to-end MVP integration tests (API/RTC/ASR/Dialog/TTS/Retrieval).
- `make dev-backend`: start the local API gateway.
- `make dev-frontend`: start Expert Echo via Vite.

## Parallel Execution

- Worktree task templates (V2): `docs/mvp_parallel_worktree_templates.md`

## 本机语音输入（Apple Silicon）

在项目根目录使用 Python 3.12，系统需有 ffmpeg。已安装时直接使用上面的两个 make 命令，无需激活其他项目环境。新机器首次配置运行

```bash
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -r services/asr-service/requirements-local.txt
.venv/bin/hf download mlx-community/whisper-base-mlx config.json weights.npz --local-dir .models/whisper-base
```

打开本机页面，进入「开始访谈」并确认，点击声波球。录音中浏览器每隔约 2.2 秒尝试发送累计音频，停止时再次发送完整音频给本机 /v1/asr。网关直接调用项目 .venv 的解释器，离线识别普通话，不保存音频。单次最多 2 分钟、8 MB。检查转写文字再提交。请保持默认本机网关配置。
