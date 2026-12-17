# AI智能客服 Web前端开发对接与交互规范（Markdown版）V1.1（重新提供）

AI 实时语音对话智能客服

Web 前端开发对接与交互规范（用于开发推进）

| 字段 | 内容 |
| --- | --- |
| 文档版本 | V1.1 |
| 编制日期 | 2026-02-14 |
| 适用范围 | Web 前端（PC/H5）嵌入式客服组件 + 管理端（可选） |
| 对接对象 | API Gateway / rtc-gateway / dialog-manager（LangChain/LangGraph） |
| 语音服务 | 火山引擎 ASR/TTS（由后端适配层接入） |

# 版本记录

| 版本 | 日期 | 变更说明 | 负责人 |
| --- | --- | --- | --- |
| V1.0 | 2026-02-14 | 首次创建：用于前端网页开发推进的对接与交互规范 | CTO/架构组 |
| V1.1 | 2026-02-14 | 补充：Widget嵌入与初始化参数、UI布局与交互清单；完善联调口径 | CTO/架构组 |

目录（在 Word 中：引用 → 目录 → 自动目录）

# 1. 文档目的与读者

本文档用于推动 Web 前端（PC/H5）开发与后端服务联调上线，提供可直接落地的交互流程、接口契约、消息协议、状态机、异常与降级策略，确保前后端对接“对得上、测得准、上线稳”。

目标：

- 前端可以在不反复问接口细节的情况下独立推进开发；
- 后端可以据此提供稳定的接口与事件协议，并以此作为联调与验收口径；
- 用户侧获得低延迟、可打断、可感知状态、可恢复的语音交互体验；
- 安全与隐私提示到位（麦克风权限、录音告知、敏感信息保护）。
适用读者：前端开发、后端开发（rtc-gateway / dialog-manager / 网关）、测试、产品、运维。

# 2. 范围与交付物（前端侧）

本规范覆盖两类前端产物：

- 用户侧嵌入式客服组件（Call Widget）：网页内一键呼出语音客服，支持字幕、打断、转人工、评价；
- 管理端（可选）：用于运营/质检查看会话记录、回放与质检（若一期不做，可跳过相关章节）。
前端一期交付物清单（建议）：

| 交付物 | 说明 | 验收点 |
| --- | --- | --- |
| Call Widget UI | 可嵌入任意业务网页，支持 PC/H5 自适应 | 视觉与交互一致；权限提示清晰；异常可恢复 |
| WebRTC Media Engine | 负责采集麦克风、播放 TTS 音频、网络质量检测 | 连接成功率、弱网降级、回声/啸叫控制 |
| WS Client（信令/事件） | 与 rtc-gateway 建立 WSS 通道进行信令交换与事件订阅 | 消息乱序/重连/幂等处理正确 |
| REST API Client | 创建/结束会话、获取配置、提交评价等 | 鉴权、超时、错误处理一致 |
| 埋点与错误上报 | trace_id 贯穿、关键交互埋点、前端错误采集 | 能定位问题；不泄露隐私 |

# 3. 用户与核心场景

用户角色（前端视角）：

- 访客/用户：在业务网页中点击“语音客服”发起通话；
- （可选）人工客服：当触发转人工时进入人工系统（前端仅展示转人工状态与入口）。
核心业务场景（一期必须覆盖）：

- S1：正常语音咨询（问答/流程咨询）；
- S2：用户插话打断（barge-in）：机器人播报时用户再次开口；
- S3：弱网/断线重连：提示用户并提供恢复与改为文本输入；
- S4：转人工：智能体判断或用户主动点击转人工；
- S5：结束与评价：结束通话后展示摘要/满意度评价入口（可选）。
# 4. 信息架构、嵌入方式与组件拆分

## 4.1 集成方式（宿主页面 + Widget 包）

建议采用“宿主页面 + 可独立发布的 Widget 包”的方式集成：

- 宿主页面负责：注入 init_token、传入用户标识（如已登录）、承接埋点与路由；
- Widget 包负责：完整通话体验（UI + 状态机 + WebRTC + WS/REST 对接），对宿主侵入最小。
两种集成形态（二选一）：

- 形态A（推荐）：NPM 包方式，宿主以 React/Vue 组件方式引入；
- 形态B：Script 标签方式，宿主插入 <script> 并在 window 上调用 init。
## 4.2 Widget 初始化参数与回调契约（前端对宿主）

Widget 对外暴露的最小初始化接口（示例）：

```
// Script 方式（示例）
window.AICallWidget.init({
  container: "#ai-call-widget",
  app_id: "your_app_id",
  init_token: "<short_lived_token>",
  user: { user_id: "u_12345", device_id: "d_xxx", locale: "zh-CN" },
  theme: "light",
  callbacks: {
    onReady: () => {},
    onCallStateChange: (state) => {},
    onError: (err) => {},
    onHandoff: (payload) => {},
    onFeedbackSubmitted: () => {}
  }
})
```

初始化参数字段说明：

| 字段 | 必填 | 说明 |
| --- | --- | --- |
| container | 是 | 挂载 DOM 节点或 selector |
| app_id | 是 | 应用ID，用于后端路由与配置拉取 |
| init_token | 是 | 短期有效 token（由宿主服务端生成并注入，浏览器侧不持有 API Key） |
| user.user_id | 否 | 登录用户ID；匿名可不传 |
| user.device_id | 是 | 设备标识，用于风控/限流/去重 |
| user.locale | 否 | 语言偏好，默认 zh-CN |
| theme | 否 | light/dark，或自定义token |
| callbacks.* | 否 | 宿主侧监听生命周期与埋点回调 |

## 4.3 Call Widget 组件拆分（实现建议）

Call Widget 组件分层（建议）：

- UI Shell：展示与布局（弹窗/侧边栏/底部浮层），只负责渲染与用户输入；
- Call Widget Controller：状态机（Idle/Connecting/Listening/Thinking/Speaking/Ended）、对接 API/WS；
- Media Engine：WebRTC + WebAudio（采集、播放、音量可视化、回声消除、网络检测）；
- Event Store：维护消息流（ASR partial/final、assistant delta/final），用于字幕与对话列表渲染。
前端模块数据流建议如下：

![image_001.png](assets/image_001.png)

图2 前端模块数据流（实现拆分建议）

## 4.4 Call Widget 参考布局与交互控件清单

说明：该布局用于联调与开发对齐，不等同于最终视觉稿。

![image_002.png](assets/image_002.png)

图4 Call Widget 参考布局（非视觉稿，联调用）

控件与状态对应关系（建议）：

| 状态 | 主要按钮可用性 | 提示文案（示例） | 备注 |
| --- | --- | --- | --- |
| Idle | 开始=可用；结束=不可用 | 点击开始，与智能客服通话 | 首次需展示隐私/权限说明 |
| Connecting | 结束=可用；开始=不可用 | 正在连接… | 超过30s进入失败/重试 |
| Listening | 静音/结束/转人工=可用 | 正在听，请说话 | 显示实时字幕（ASR partial） |
| Thinking | 结束=可用；打断=可选 | 正在思考… | 可展示 tool_name |
| Speaking | 打断/结束=可用 | 正在播报… | 支持 barge-in |
| Ended | 开始=可用；结束=不可用 | 通话已结束 | 可展示评价/摘要入口 |

# 5. 端到端交互流程（前端主链路）

本章节定义前端与后端联调的“标准口径流程”，所有异常与降级也以此为基准。

## 5.1 初始化与配置拉取

1. 宿主页面获取 init_token（短期有效，建议 5-10 分钟），注入到 Widget 初始化参数；
1. Widget 调用 GET /v1/widget/config 获取：语音语言、音色、品牌文案、隐私提示文案、转人工开关、RTC 相关配置等；
1. Widget 预热：建立 WS 连接（可选，取决于后端是否支持），或在点击“开始”时再连接。
## 5.2 语音通话主流程（创建-连接-对话-结束）

主流程时序图：

![image_003.png](assets/image_003.png)

图1 端到端语音对话主流程（前端视角）

关键交互要点（决定体验的‘硬要求’）：

- 必须有明确的状态反馈：连接中/正在听/正在思考/正在播报；
- ASR partial 仅用于实时字幕与打断预判，不得触发工具动作；ASR final 才进入智能体决策；
- 支持 barge-in：用户开口或点击“打断”时，全链路取消（停止播放 + 通知后端 cancel_token）；
- 结束通话必须做到幂等：重复点击结束不会造成前端报错或资源泄露。
## 5.3 转人工与文本回退（降级路径）

转人工（handoff）与文本回退属于稳定性兜底，必须提前在交互上设计清楚：

- 转人工触发来源：智能体判断（server push）或用户主动点击；
- 前端收到 handoff.request 后：显示“正在为你转接人工…”状态，并根据配置跳转到工单/IM/电话外呼等入口；
- 当麦克风权限被拒绝、WebRTC 建链失败、TTS 不可用时：自动切换到“文本输入模式”（同一会话 call_id），确保用户仍可得到回复。
## 5.4 通话组件状态机（验收口径）

状态机用于保证交互一致性，也是测试验收的标准依据：

![image_004.png](assets/image_004.png)

图3 通话组件状态机（联调/验收口径）

状态机实现建议：

- 将状态机作为唯一真相（single source of truth），UI 只订阅状态；
- 所有异步回调（WS消息、WebRTC事件、定时器）必须先进入 reducer/transition 层，再更新UI；
- 对每次状态迁移记录 reason_code 与关键字段（call_id、trace_id、network_score），便于排障。
# 6. 后端对接规范（REST + WebSocket + WebRTC）

说明：系统架构采用 API Gateway（Kong）统一入口、WebRTC 作为实时语音承载、服务层包含 rtc-gateway / dialog-manager 等微服务。本章节给出“前端可直接实现”的接口契约建议。若后端已有既定接口，请保持字段与语义一致，路径可做等价映射。

## 6.1 通用约束

- 协议：REST 使用 HTTPS；信令/事件使用 WSS；媒体使用 WebRTC（DTLS-SRTP）。
- 鉴权：前端只使用短期 JWT（Authorization: Bearer <token>）；API Key 不得暴露在浏览器侧。
- 请求链路标识：前端每次会话生成 trace_id（UUID），所有 REST/WS 都携带；后端回传 trace_id 并在日志中贯穿。
- 超时：REST 建议 3s（创建会话可放宽到 5s）；WS 心跳间隔 15s；连接 30s 无响应视为断开并进入重连策略。
- 幂等：创建会话支持 Idempotency-Key（可选）；结束会话/提交评价必须幂等。
## 6.2 REST API 清单（建议）

REST API 以 API Gateway 为统一入口。建议基础路径：/v1。

| 方法 | 路径 | 用途 |
| --- | --- | --- |
| GET | /v1/widget/config | 获取Widget配置（品牌文案/语言/音色/开关/隐私提示/RTC参数） |
| POST | /v1/calls | 创建通话会话（返回call_id、ws_url、rtc_token、ice_servers等） |
| POST | /v1/calls/{call_id}/end | 结束通话（幂等） |
| POST | /v1/calls/{call_id}/feedback | 提交满意度/标签/问题是否解决 |
| GET | /v1/calls/{call_id}/summary | （可选）获取会话摘要与关键标签 |

关键接口定义示例：

### 6.2.1 创建通话会话：POST /v1/calls

请求头：

```
Authorization: Bearer <jwt>
X-Trace-Id: <uuid>
Content-Type: application/json
Idempotency-Key: <uuid>   # 可选
```

请求体（示例）：

```
{
  "app_id": "your_app_id",
  "user": {
    "user_id": "u_12345",        // 可选，匿名则为空
    "device_id": "d_xxx",        // 必填，用于风控/限流/去重
    "locale": "zh-CN"
  },
  "channel": "web",
  "mode": "voice",              // voice | text_fallback
  "client_capabilities": {
    "webrtc": true,
    "vad_local": false,
    "captions": true
  }
}
```

响应体（示例）：

```
{
  "call_id": "c_8f5d...",
  "trace_id": "4b6f...",
  "ws": {
    "url": "wss://rtc.example.com/ws",
    "protocol": "call.v1",
    "token": "<jwt_or_call_token>"
  },
  "rtc": {
    "room_id": "room_xxx",
    "ice_servers": [
      {"urls": ["stun:stun.example.com:3478"]},
      {"urls": ["turn:turn.example.com:3478"], "username": "u", "credential": "p"}
    ],
    "sdp_semantics": "unified-plan"
  },
  "ui": {
    "privacy_notice_required": true,
    "handoff_enabled": true
  }
}
```

错误码建议：

| HTTP | code | 含义 | 前端处理建议 |
| --- | --- | --- | --- |
| 400 | INVALID_ARGUMENT | 参数错误/缺字段 | 展示通用错误；禁止重试 |
| 401 | UNAUTHENTICATED | token无效/过期 | 尝试刷新token；失败则提示重新打开 |
| 403 | FORBIDDEN | 无权限/风控拦截 | 提示不可使用；提供文本客服入口 |
| 429 | RATE_LIMITED | 限流 | 提示稍后再试；退化为文本 |
| 503 | UPSTREAM_UNAVAILABLE | RTC/语音/推理不可用 | 降级为文本；允许重试 |

## 6.3 WebSocket 协议（信令 + 事件）

建议使用单条 WSS 连接承载两类消息：（1）WebRTC信令（SDP/ICE）；（2）会话事件（ASR/Agent/TTS/错误）。若后端拆分为两条WS，需保持消息体一致，前端只在连接地址上区分。

消息信封（Envelope）规范：

```
{
  "type": "asr.partial | asr.final | agent.text.delta | webrtc.offer | ...",
  "call_id": "c_...",
  "event_id": "e_...",          // 服务端生成，单调递增或可排序
  "trace_id": "4b6f...",
  "ts_ms": 1730000000000,
  "payload": { }
}
```

客户端 → 服务端消息类型（最小集合）：

| type | payload字段 | 说明 |
| --- | --- | --- |
| client.join | room_id, token | 加入会话通道，服务端返回 server.joined |
| webrtc.offer | sdp | 客户端 SDP offer |
| webrtc.answer | sdp | 客户端 answer（少见，通常由服务端返回answer） |
| webrtc.ice | candidate | ICE candidate 交换 |
| client.mute | muted:boolean | 用户静音/取消静音 |
| client.barge_in | cancel_token | 用户插话：触发后端全链路取消当前生成/播报 |
| client.end | reason | 结束会话（也可走 REST end 接口，二选一即可） |
| client.text | text | 文本回退模式：发送用户输入 |
| client.action | action_id, label, value, meta | 用户点击 UIAction（按钮/表单）后的回流事件 |

服务端 → 客户端消息类型（最小集合）：

| type | payload字段 | 说明 |
| --- | --- | --- |
| server.joined | server_ts_ms, session | 加入成功，返回会话参数 |
| webrtc.answer | sdp | 服务端 SDP answer |
| webrtc.ice | candidate | 服务端 ICE candidate |
| asr.partial | text, stability, seq | 实时字幕（灰色显示），不进入长期上下文 |
| asr.final | text, utterance_id, seq | 最终识别结果：触发智能体决策 |
| agent.state | state:thinking\|speaking\|handoff | 用于UI状态同步 |
| agent.text.delta | delta, msg_id | LLM流式文本（用于字幕/文本回退） |
| agent.text.final | text, msg_id | LLM最终文本 |
| tts.start | msg_id | TTS开始（用于UI提示/计时） |
| tts.end | msg_id | TTS结束 |
| handoff.request | reason, channel_url | 转人工请求 |
| ui.action | actions[], message | 服务端下发可执行 UIAction（按钮/表单） |
| error | code, message, retryable, detail | 统一错误事件 |

## 6.4 WebRTC 音频约束（前端必须遵守）

音频采集建议：

- getUserMedia 约束：echoCancellation=true、noiseSuppression=true、autoGainControl=true（默认即可）；
- 编码：优先 Opus；若业务要求可支持 G.711 作为降级；
- 前端不直接做ASR/TTS：音频全部通过 WebRTC 送到后端 rtc-gateway，由后端适配层调用火山引擎 ASR/TTS。
WebRTC 失败与降级：

- ICE 失败或 DTLS 失败：提示用户“网络限制/权限问题”，提供切换到文本客服；
- 自动重连：允许在 10 秒内进行 1-2 次重连尝试，超过则进入 Ended 并提示；
- 自动播放限制：首次播放需用户手势触发（点击开始），避免浏览器阻止音频输出。
# 7. 交互体验规范（前端产品要求）

## 7.1 字幕体验（ASR partial/final）

- 字幕区展示两条轨道：用户（ASR）与机器人（Agent）；
- ASR partial：灰色、可被覆盖更新；ASR final：转为黑色并固定；
- 机器人回复：支持流式“逐字出现”，但要限制刷新频率（建议 50-100ms 合并一次），避免频繁重排造成卡顿；
- 当 TTS 播放与文本不一致时，以服务端 agent.text.final 为准，并在下一轮对话中保持一致。
## 7.2 打断与全链路取消（barge-in）

打断触发条件（任一满足即可）：

- 用户点击“打断”按钮；
- （可选）本地VAD检测到用户开始说话且当前处于 Speaking 状态；
- 服务端推送 asr.partial 且判定为新轮次（seq变化），前端也可主动触发打断。
打断动作（必须同时完成）：

- 立即停止本地音频播放（stop audio element / stop track / reset buffer）；
- 通过 WS 发送 client.barge_in（携带 cancel_token），后端取消 LLM 流式生成与火山TTS WS；
- UI 状态从 Speaking → Listening，提示“已打断，请继续说”。
## 7.3 弱网与异常反馈

- 提供网络质量指示（良好/一般/较差），数据来源：RTCPeerConnection.getStats（rtt、jitter、packetLoss）。
- 丢包/延迟显著时提示用户：建议切换网络；必要时自动切换到文本模式。
- 所有错误统一用 error 事件或 REST 错误码映射到用户友好的提示语，避免直接暴露后端信息。
## 7.4 隐私与权限提示

- 首次打开必须展示麦克风权限说明；未授权时给出浏览器设置指引；
- 若业务要求录音存证：在通话开始前展示“可能被录音用于质检/合规”的告知（文案由 /widget/config 下发）；
- 前端日志与埋点不得上报用户原始语音或完整身份证/银行卡等敏感字段；如需上报文本，必须脱敏。
# 8. 智能体输出与前端呈现（LangChain/LangGraph 适配）

后端 dialog-manager 基于 LangChain/LangGraph 构建可控智能体。为保障前端可呈现可交互，建议后端输出“结构化 UI 指令”，前端按白名单渲染。

## 8.1 结构化 UI 指令（建议协议）

当智能体需要引导用户完成流程（例如：选择订单、确认地址、选择原因）时，建议使用 UIAction：

```
{
  "type": "ui.action",
  "payload": {
    "msg_id": "m_...",
    "actions": [
      {"kind": "button", "text": "查询订单", "value": "intent:order_query"},
      {"kind": "button", "text": "申请退款", "value": "intent:refund"},
      {"kind": "link",   "text": "查看帮助中心", "url": "https://..."},
      {"kind": "form",   "schema": { "fields": [ {"name":"order_no","label":"订单号","type":"text"} ] } }
    ]
  }
}
```

前端渲染规则：

- 只能渲染白名单组件（button/link/form），禁止渲染任意HTML；
- 按钮点击回传 client.action 事件给后端，由 LangGraph 进入下一节点；
- 表单提交前做前端校验（必填/格式），提交后进入“Thinking”。
## 8.2 工具调用的前端配合点

- 对于可能耗时的工具调用（>1s），后端应推送 agent.state=thinking 并可附带 tool_name；前端展示“正在查询…”；
- 对于需要用户确认的动作（退款/取消订单），后端必须先推送 ui.action 进行二次确认；
- 任何涉及支付/隐私的跳转链接必须来自后端白名单域名，并在前端二次校验域名。
## 8.3 转人工（handoff）

- handoff.request 事件到达：前端进入 Speaking/Thinking 之外的 Handoff UI（可作为 Ended 的子状态）；
- 提供“继续等待/改为文字/结束”三个操作，避免用户无反馈；
- 若提供 channel_url（如IM/工单），前端应在新窗口打开并保留 call_id 以便关联。
# 9. 前端技术栈与工程落地建议

## 9.1 推荐技术栈

| 领域 | 推荐 | 说明 |
| --- | --- | --- |
| 框架 | React + TypeScript + Vite | 生态成熟、工程化与组件化能力强 |
| 状态管理 | Zustand / Redux Toolkit（二选一） | 状态机与消息流建议集中管理 |
| 网络 | fetch/axios + WebSocket | REST + WSS；支持超时/重试/取消 |
| WebRTC | 原生 RTCPeerConnection | 避免引入过重SDK，便于问题定位 |
| 音频处理 | Web Audio API（可选 AudioWorklet） | 用于音量可视化、回声/噪声控制（谨慎） |
| 监控 | Sentry + 自研埋点 | 错误栈、性能指标、关键交互路径 |

## 9.2 工程约束（必须）

- 禁止在浏览器侧保存长期 token（尤其 localStorage）；建议内存保存或 httpOnly cookie；
- 所有接口必须支持取消（AbortController），避免页面切换后请求回调污染状态；
- WebRTC 资源必须在 Ended 时释放：stop tracks、close peerConnection、关闭 WS；
- 严格控制渲染频率：ASR partial 与 agent delta 做节流合并，避免频繁 setState。
## 9.3 兼容性建议

- 建议支持：Chrome/Edge 最新两个大版本；Safari（如必须）需专项验证自动播放与 WebRTC 差异；
- 移动端：iOS Safari 对后台播放、权限弹窗行为不同，需按产品策略决定是否一期支持。
# 10. 测试计划与验收标准（前端维度）

前端验收不只看功能是否可用，还要看交互延迟、稳定性与可恢复性。建议验收项：

| 类别 | 指标/用例 | 目标/门槛 | 备注 |
| --- | --- | --- | --- |
| 性能 | 首次点击开始到进入 Listening | P95 < 2.5s | 含 token/会话创建/WS/建链 |
| 性能 | Speaking 时字幕刷新不卡顿 | 主线程无持续长任务 | delta 合并节流 |
| 稳定性 | 断网 5s 后恢复网络 | 可提示并自动重连或切文本 | 最多2次重连 |
| 交互 | barge-in 打断 | 用户打断后 200ms 内停止播报 | 停止播放 + cancel_token |
| 安全 | 浏览器侧无 API Key 泄露 | 检查打包产物 | CI 中做扫描 |
| 兼容 | Chrome/Edge | 通过 | 如支持Safari则增加 |

## 10.1 关键用例清单（建议）

- 麦克风未授权 → 引导授权/切文本；
- ICE 失败 → 提示网络限制/切文本；
- 服务端返回 429 限流 → 提示稍后/切文本；
- TTS 不可用（error:UPSTREAM_UNAVAILABLE）→ 显示文字并不播放；
- 用户快速连续点击开始/结束 → 状态机不乱、资源不泄露；
# 11. 联调 Checklist（前后端一次对齐）

- 后端是否提供：/widget/config、/calls、/calls/{id}/end、WSS（信令+事件）、ice_servers；
- 是否明确 token 生成方式与有效期（init_token vs call_token）；
- WS 是否保证 event_id 可排序（或保证同连接内顺序）；
- asr.partial/asr.final 的 seq 与 utterance_id 规则是否明确；
- barge-in 的 cancel_token 是否真的能取消 LLM/TTS（火山 TTS WS）并回收资源；
- 是否提供 trace_id 回传与排障字段（包括火山 X-Tt-Logid 透传或映射）。
# 附录A：前端埋点事件建议

| 事件 | 触发时机 | 关键字段 |
| --- | --- | --- |
| widget_open | 用户打开组件 | app_id,user_id,device_id |
| call_start_click | 点击开始 | trace_id |
| call_created | 创建会话成功 | call_id,trace_id |
| webrtc_connected | WebRTC connected | rtt,jitter,packet_loss |
| asr_final_received | 收到ASR final | utterance_id,len |
| agent_first_delta | 机器人首个delta | latency_ms |
| tts_start | 播报开始 | msg_id |
| barge_in | 用户打断 | cancel_token |
| call_end | 结束通话 | reason,duration_ms |
| error | 任意错误 | code,where,retryable |

# 附录B：WS 消息示例（节选）

1) webrtc.offer（client → server）

```
{
  "type": "webrtc.offer",
  "call_id": "c_8f5d...",
  "trace_id": "4b6f...",
  "ts_ms": 1730000000123,
  "payload": { "sdp": "v=0..." }
}
```

2) asr.partial（server → client）

```
{
  "type": "asr.partial",
  "call_id": "c_8f5d...",
  "event_id": "e_000123",
  "trace_id": "4b6f...",
  "ts_ms": 1730000000456,
  "payload": { "seq": 7, "text": "我想查", "stability": 0.62 }
}
```

3) agent.text.delta（server → client）

```
{
  "type": "agent.text.delta",
  "call_id": "c_8f5d...",
  "event_id": "e_000200",
  "trace_id": "4b6f...",
  "ts_ms": 1730000000789,
  "payload": { "msg_id": "m_01", "delta": "好的，我来帮你" }
}
```
