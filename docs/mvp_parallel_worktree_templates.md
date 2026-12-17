# MVP 并行 Worktree 任务模板（V2）

更新时间：2026-02-15  
适用基线：关系库 `MySQL/SQLite`，向量库 `Milvus`

## 通用模板（每个线程先发）

```text
你在本线程只负责一个并行子任务。

固定约束：
- 工作目录：<替换为当前worktree绝对路径>
- 分支：<替换为当前分支名>
- 契约已冻结，默认只读：
  - /Users/liangjinshan/.codex/worktrees/5c6a/ai_yuying/libs/contracts/openapi/widget-api.yaml
  - /Users/liangjinshan/.codex/worktrees/5c6a/ai_yuying/libs/contracts/ws/events.schema.json
  - /Users/liangjinshan/.codex/worktrees/5c6a/ai_yuying/libs/contracts/error-codes.md
- 如必须改契约，先停止并说明原因，不要直接修改。
- 只改本任务目录，不改其他并行任务目录。
- 每次提交前至少执行：make lint && make test && make test-contracts

输出格式：
1) 改动文件（绝对路径）
2) 核心实现点
3) 验收结果（命令+结论）
4) 风险/待办
```

## P2 API Gateway 线程（已按 MySQL/SQLite + Milvus 更新）

```text
任务：实现 REST 接口骨架、错误码映射、关系库访问适配（MySQL/SQLite）

仅允许修改：
- /Users/liangjinshan/.codex/worktrees/5c6a/ai_yuying/services/api-gateway/**

验收标准：
- 提供 /v1/widget/config, /v1/calls, /v1/calls/{call_id}/end, /v1/calls/{call_id}/feedback
- 响应字段与 openapi 契约一致
- 错误响应使用 error-codes.md 定义结构
- end 接口幂等（重复调用不报错、不重复写状态）
- 支持关系库驱动切换：
  - REL_DB_DRIVER=mysql 时正常连接 MYSQL_DSN
  - REL_DB_DRIVER=sqlite 时正常连接 SQLITE_PATH
- 启动时打印当前 DB driver，不暴露敏感连接信息

测试命令：
- make lint
- make test
- make test-contracts
```

## P7 Retrieval 线程（已按 Milvus 更新）

```text
任务：实现 RAG MVP（线上 Embedding + Milvus 检索）

仅允许修改：
- /Users/liangjinshan/.codex/worktrees/5c6a/ai_yuying/services/retrieval-service/**
- /Users/liangjinshan/.codex/worktrees/5c6a/ai_yuying/libs/common/providers/embedding/**

验收标准：
- 向量化走线上 Embedding API
- 向量写入与检索统一使用 Milvus（读取 MILVUS_HOST/MILVUS_PORT/MILVUS_DB_NAME）
- 检索输出至少包含 doc_id/chunk_id/score
- 支持基础 ACL 过滤字段（tenant_id / permission_tags）
- Milvus 不可用时返回 RETRIEVAL_ERROR，并走主链路可降级策略（不阻塞回复）
- 保留最小索引初始化流程（collection 不存在时自动检查/创建）

测试命令：
- make lint
- make test
- make test-contracts
```
