# MVP E2E 联调与整体验收报告

日期：2026-02-15  
分支：`codex/integration/mvp-all`  
执行人：Tech Lead 集成线程

## 1. 验收范围

本次验收覆盖以下 MVP 关键链路：

1. API Gateway：`/v1/widget/config`、`/v1/calls`、`/v1/calls/{call_id}/end`、`/v1/calls/{call_id}/feedback`
2. RTC Gateway：`client.join`、`webrtc.offer`、`webrtc.ice`、`client.barge_in`、`client.end`
3. ASR 适配层：上游结果归一化为 `asr.partial/asr.final`
4. Dialog Manager：`asr.final -> agent.state/agent.text.delta/agent.text.final`，支持 barge-in cancel
5. TTS 适配层：`tts.start/tts.end`，上游失败时降级文本
6. Retrieval：在线 embedding + Milvus 检索路径，Milvus 不可用降级路径
7. 前端 Widget：状态机与关键事件处理

## 2. 新增联调资产

1. 端到端测试：`tests/e2e/test_mvp_end_to_end.py`
2. Make 入口：`make test-e2e`

E2E 测试场景：

1. 语音主链路 happy path（API -> RTC -> ASR -> Dialog -> TTS -> end -> feedback）
2. barge-in 取消生成（`BARGE_IN_CANCELED`）
3. TTS 上游失败降级文本
4. Retrieval 成功路径 + Milvus 不可用降级路径（`RETRIEVAL_ERROR`）

## 3. 执行命令与结果

执行命令：

```bash
make lint
make test
make test-contracts

cd services/api-gateway && PYTHONPATH=. python3 -m unittest discover -s tests -p 'test_*.py'
cd services/rtc-gateway && PYTHONPATH=. python3 -m unittest discover -s tests -p 'test_*.py'
cd services/asr-service && PYTHONPATH=. python3 -m unittest discover -s tests -p 'test_*.py'
cd services/tts-service && python3 -m unittest -v test_tts_adapter.py
cd services/retrieval-service && PYTHONPATH=src:../../libs/common/providers/embedding/src python3 -m unittest discover -s tests -p 'test_*.py'
cd apps/widget-web && node --test test/*.test.js

make test-e2e
```

结果：全部通过。

## 4. 验收结论

结论：`PASS`（MVP 集成基线可进入下一阶段联调/灰度准备）

已验证：

1. 各模块 skeleton 已集成并可协同执行关键流程。
2. 核心降级策略可触发（TTS/Milvus/LLM cancel）。
3. 契约文件未被破坏（`make test-contracts` 通过）。

## 5. 残余风险与后续动作

1. 当前 E2E 使用 stub upstream（LLM/ASR/TTS/Milvus 适配器），未覆盖真实线上 API 凭据与网络抖动。
2. 尚未接入真实 WebRTC 媒体面（当前验证的是事件面与状态机面）。
3. 需补充 staging 环境的真实依赖联调（MySQL + Milvus + 火山 ASR/TTS + 线上 LLM）。
4. 需增加性能与并发验收（P95 延迟、错误率、重试/熔断压力验证）。
