# AI实时语音对话智能客服 MVP开发文档（本地可运行 + 在线API版）

版本：V0.2  
日期：2026-02-15  
适用范围：MVP阶段（单机本地开发 + 线上模型/语音API）  
关联文档：`README.md`（CTO架构版）、`../frontend_spec/README.md`（前端对接版）

---

## 1. 文档目标

本文件用于在不改变项目核心能力的前提下，将原方案调整为可快速落地的MVP实施版本，满足以下要求：

1. 本地可运行（开发机可独立启动、联调、验收）。
2. 本地不依赖GPU推理服务。
3. 原本“本地GPU模型推理/回复”的能力全部切换为线上API调用。
4. 保留核心产品功能，不做功能阉割，仅做实现路径简化。

---

## 2. MVP功能边界（保留项与调整项）

### 2.1 必须保留的核心功能

1. Web端语音客服通话（创建会话、连接、对话、结束）。
2. 实时字幕（ASR partial/final）。
3. 智能体对话管理（含多轮上下文、工具调用、RAG检索）。
4. 语音播报（TTS流式返回与播放）。
5. 打断能力（barge-in，支持取消当前生成与播报）。
6. 异常降级（语音失败切文本、服务故障转人工/兜底话术）。
7. 基础可观测（trace_id/call_id/session_id贯穿日志）。

### 2.2 MVP阶段实现调整

1. `llm-inference` 本地GPU推理服务替换为线上LLM API。
2. `embedding-svc` 本地模型向量化替换为线上Embedding API。
3. ASR/TTS统一通过适配层调用线上语音API（火山引擎优先）。
4. 关系数据库采用 MySQL 或 SQLite（默认 MySQL，轻量开发可选 SQLite）。
5. 向量检索数据库统一采用 Milvus，避免后续向量能力迁移成本。
6. 消息队列从主链路剥离，MVP可先以内存队列/数据库异步表替代，保证主链路低复杂度。

---

## 3. MVP目标架构（本地运行形态）

## 3.1 本地运行组件（必须）

1. `api-gateway/bff`：统一入口、鉴权、路由。
2. `rtc-gateway`：WebRTC会话与媒体信令处理。
3. `dialog-manager`：会话状态机、LangGraph编排、工具路由。
4. `retrieval-service`：RAG检索与重排（可先简化重排）。
5. `prompt-mgr`（简化版）：Prompt配置管理（文件或DB版本化）。
6. `mysql`（默认）或 `sqlite`（可选）：业务数据、会话摘要、配置版本。
7. `milvus`：向量数据存储与ANN检索。
8. `redis`：短期会话状态、幂等键、限流计数。

## 3.2 线上API组件（替代本地GPU）

1. 线上LLM API（文本生成、函数调用）。
2. 线上Embedding API（向量化）。
3. 线上ASR API（流式识别，建议火山引擎）。
4. 线上TTS API（流式合成，建议火山引擎）。

## 3.3 主链路说明（MVP）

1. 前端发起 `POST /v1/calls` 创建会话。
2. 前端建立WSS/WebRTC到 `rtc-gateway`。
3. `rtc-gateway` 将音频流转给 `asr-service`（线上API适配）。
4. `asr-service` 输出 partial/final 给 `dialog-manager`。
5. `dialog-manager` 执行安全检查、RAG检索、工具调用、LLM API生成。
6. `tts-service` 调用线上TTS API流式合成，返回音频给前端播放。
7. 用户打断时触发 `cancel_token`，同时取消LLM和TTS请求。

---

## 4. 服务拆分与代码模块（MVP建议）

建议仓库按如下结构实施（可在后续工程化中逐步完善）：

```text
apps/
  widget-web/              # 前端通话组件
services/
  api-gateway/             # REST入口
  rtc-gateway/             # WebRTC/WS信令
  dialog-manager/          # Agent编排
  retrieval-service/       # 检索服务
  asr-service/             # ASR线上适配层
  tts-service/             # TTS线上适配层
libs/
  contracts/               # OpenAPI/WS/Proto契约
  common/                  # trace、错误码、配置
ops/
  docker-compose.dev.yaml  # 本地依赖
```

`dialog-manager` 在MVP中已按 LangChain/LangGraph 结构拆分为：

- `agent_graph/state.py`：`AgentState`（Pydantic）  
- `agent_graph/graph.py`：StateGraph 编排主图  
- `agent_graph/nodes.py`：`normalize/safety_pre/route/tools/rag/llm/handoff/safety_post/output` 节点  
- `agent_graph/tools.py`：LangChain Tool 封装（`order_query/handoff_request/faq_lookup`）  
- `agent_graph/manager.py`：事件入口、barge-in 取消链路、WS 事件映射

---

## 5. 在线API替换规范（关键要求）

## 5.1 LLM替换规范

1. 禁止本地GPU推理进程（如 vLLM、Triton）作为MVP依赖。
2. 使用 `LLMProvider` 抽象接口，屏蔽具体供应商差异。
3. 保留流式输出能力（delta/final），与前端事件协议兼容。
4. 统一超时、重试、熔断策略，错误码映射为平台标准码。

示例配置：

```env
LLM_PROVIDER=openai_compatible
LLM_API_BASE_URL=https://api.xxx.com/v1
LLM_API_KEY=***
LLM_MODEL=gpt-4o-mini
LLM_TIMEOUT_MS=12000
```

## 5.2 Embedding替换规范

1. 向量化统一走线上Embedding API。
2. 检索侧只接收标准向量数组，不感知供应商。
3. 批量向量化必须可重试并支持幂等去重。

## 5.3 ASR/TTS替换规范

1. ASR/TTS通过本地适配层对接火山引擎（或同类API）。
2. 适配层必须返回统一结构：
   - ASR：`partial/final/seq/stability/logid`
   - TTS：`chunk_id/is_first/is_last/cancelable`
3. 统一记录外部请求ID（如 `X-Tt-Logid`）以便排障。

---

## 6. 本地最小可运行环境（MVP）

## 6.1 环境依赖

1. Node.js 20+
2. Python 3.11+
3. Docker Desktop（或等价容器运行时）
4. MySQL 8+（默认）或 SQLite 3（可选）
5. Milvus 2.4+（本地容器）
6. Redis 7+

## 6.2 初始化步骤（最小可行）

1. 复制环境变量：
   - `cp .env.example .env`
2. 填写线上API密钥：
   - `LLM_API_KEY`
   - `EMBEDDING_API_KEY`
   - `VOLCENGINE_ASR_TOKEN`
   - `VOLCENGINE_TTS_TOKEN`
   - 关系库选择：
     - 默认 MySQL：`REL_DB_DRIVER=mysql`
     - 轻量本地 SQLite：`REL_DB_DRIVER=sqlite` 并设置 `SQLITE_PATH`
3. 启动基础依赖：
   - `docker compose -f ops/docker-compose.dev.yaml up -d`
4. 启动后端服务：
   - `make dev-backend`
5. 启动前端：
   - `make dev-frontend`
6. 打开本地地址进行联调：
   - `http://localhost:5173`（示例）

---

## 7. 配置清单（MVP必须）

```env
APP_ENV=dev
LOG_LEVEL=info
JWT_SECRET=change_me

API_BASE_URL=http://localhost:8080
WS_BASE_URL=ws://localhost:8080/ws

REL_DB_DRIVER=mysql
MYSQL_DSN=mysql://app:app@localhost:3306/aics
SQLITE_PATH=./data/aics.sqlite3
REDIS_URL=redis://localhost:6379/0

VECTOR_DB_PROVIDER=milvus
MILVUS_HOST=localhost
MILVUS_PORT=19530
MILVUS_DB_NAME=default

LLM_PROVIDER=openai_compatible
LLM_API_BASE_URL=
LLM_API_KEY=
LLM_MODEL=

EMBEDDING_API_BASE_URL=
EMBEDDING_API_KEY=
EMBEDDING_MODEL=

ASR_PROVIDER=volcengine
VOLCENGINE_ASR_APPID=
VOLCENGINE_ASR_TOKEN=

TTS_PROVIDER=volcengine
VOLCENGINE_TTS_APPID=
VOLCENGINE_TTS_TOKEN=
VOLCENGINE_TTS_VOICE_TYPE=
```

---

## 8. 接口与协议约束（与现有文档对齐）

MVP必须保持以下接口语义不变：

1. `GET /v1/widget/config`
2. `POST /v1/calls`
3. `POST /v1/calls/{call_id}/end`
4. `POST /v1/calls/{call_id}/feedback`
5. WSS事件：`asr.partial`、`asr.final`、`agent.text.delta`、`agent.text.final`、`tts.start`、`tts.end`、`handoff.request`、`error`

说明：字段可增量扩展，但不得破坏已约定的事件含义与状态机流转。

---

## 9. MVP验收标准（上线前门槛）

## 9.1 功能验收

1. 语音主链路可跑通（创建会话->说话->回复->结束）。
2. 打断生效（200ms内停止本地播放并发起后端取消）。
3. 语音异常可降级到文本模式。
4. 转人工入口可触发并显示状态。

## 9.2 稳定性验收

1. 关键接口错误有明确 `code/retryable`。
2. 同一 `call_id` 重复结束请求幂等。
3. 外部API超时不阻塞整个会话，触发兜底策略。

## 9.3 可观测验收

1. 日志可按 `trace_id/call_id/session_id` 检索。
2. 外部API请求可关联供应商请求ID。
3. 能区分：本地服务错误、上游API错误、用户侧网络错误。

---

## 10. 测试与联调命令（MVP建议）

```bash
# 依赖启动
docker compose -f ops/docker-compose.dev.yaml up -d

# 基础检查
make lint
make test

# 契约测试
make test-contracts

# Dialog LangGraph 单测
make install-dialog
make test-dialog

# 本地端到端联调测试
make test-e2e
```

建议最少覆盖以下用例：

1. 正常对话（语音输入->语音输出）。
2. 用户中途打断。
3. ASR失败降级文本。
4. TTS失败降级文本。
5. LLM API超时触发兜底短答。

---

## 11. 风险与应对（MVP阶段）

1. 风险：线上API配额或限流导致失败。  
   应对：并发配额监控 + 熔断 + 文本兜底 + 转人工。

2. 风险：网络抖动导致首响延迟升高。  
   应对：句级回复、短答优先、超时后补充。

3. 风险：供应商接口差异造成协议不一致。  
   应对：统一适配层 + 契约测试 + 错误码映射表。

---

## 12. 里程碑（MVP建议节奏）

1. M1（第1周）：完成项目骨架、配置、线上API适配层接口定义。
2. M2（第2周）：打通语音主链路与文本降级链路。
3. M3（第3周）：补齐RAG、工具调用、打断与基础监控。
4. M4（第4周）：完成E2E验收、风险演练、发布准备。

---

## 13. 结论

该MVP方案在保持原项目核心功能完整的情况下，移除本地GPU部署复杂度，改为线上API推理与语音服务，显著降低本地落地门槛并加快开发联调速度。后续可在不改变业务接口的前提下，再逐步回切为自建GPU推理架构。
