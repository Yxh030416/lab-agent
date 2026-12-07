# 智能实验室预约系统 · AI Agent 版

> 把「翻页找空闲 → 查规则 → 填表预约」的老流程，改造成「一句话下达任务 → AI 检索/查询 → 推荐 → 用户确认 → 自动落单」的人机协同流程。

![Python](https://img.shields.io/badge/Python-3.12+-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115-009688?logo=fastapi&logoColor=white)
![Vue](https://img.shields.io/badge/Vue-3-4FC08D?logo=vuedotjs&logoColor=white)
![MySQL](https://img.shields.io/badge/MySQL-8.0-4479A1?logo=mysql&logoColor=white)
![RAG](https://img.shields.io/badge/RAG-BM25+同义词-orange)
![SSE](https://img.shields.io/badge/Streaming-SSE-blueviolet)
![License](https://img.shields.io/badge/License-Portfolio-lightgrey)

这是一个**可以完整跑起来的真实业务系统**（实验室/设备预约），在业务系统之上接入了 AI 能力链路：RAG 知识库问答、Tool Calling 实时数据查询、工具调用守卫、SSE 流式过程可见。

> 我叫于昕卉，人工智能专业 2028 届。这个项目从需求梳理、业务流程与状态机设计、AI 链路实现到效果验证，都是我独立完成的。

---

## 📸 界面截图

### 1. 登录

<img src="screenshots/1-登录页.png" width="760" alt="登录页">

### 2. 实验室列表与预约（实时空闲时段 + 预约弹窗）

<img src="screenshots/2-实验室列表.png" width="760" alt="实验室列表与预约弹窗">

### 3. AI 助手：工具调用过程可见 + **写操作守卫**

这张图是核心设计最好的证明 —— 同一条指令发了两次：

- **第一次（未勾选确认）**：AI 查完空闲、校验冲突后，`create_booking` 被**拦截**，提示「这次我没有直接提交，需要你先确认」
- **第二次（勾选确认后）**：守卫放行，真正落单，返回预约编号

<img src="screenshots/3-AI对话.png" width="760" alt="AI 对话：工具调用过程 + 写操作确认守卫">

### 4. 我的预约（含来源标注：AI 助手 / 页面）

<img src="screenshots/4-我的预约.png" width="760" alt="我的预约列表">

### 5. 管理员审核

<img src="screenshots/5-预约审核.png" width="760" alt="管理员审核页">

---

## 🔑 核心设计（先看这四条）

| 设计 | 为什么这么设计 | 代码 |
|---|---|---|
| **规则查知识库、状态查数据库** | 把实时数据塞进知识库会导致「明天下午还有空位吗」答得离谱 —— 静态规则走检索，实时余量走工具 | [`ai/rag.py`](backend/app/ai/rag.py) · [`ai/tools.py`](backend/app/ai/tools.py) |
| **写操作必须用户确认** | 不加守卫时，模型会在信息不全时自己补参数直接写库（截图 3 就是这个拦截） | [`ai/graph.py`](backend/app/ai/graph.py) · [`ai/local_agent.py`](backend/app/ai/local_agent.py) |
| **执行过程对用户可见** | 长链路任务中「不知道 AI 卡在哪」是用户放弃的主因，所以每个工具都推送 `tool_start` / `tool_end` | [`api/ai.py`](backend/app/api/ai.py) · [`views/AiChat.vue`](frontend/src/views/AiChat.vue) |
| **AI 与页面共用同一套业务逻辑** | 否则会出现「AI 说约上了、页面显示没有」；两边都调 `booking_service` | [`service/booking_service.py`](backend/app/service/booking_service.py) |

---

## 一、为什么做这个（问题定义）

高校实验室预约有三个真实痛点：

| 痛点 | 具体表现 | 根因 |
|---|---|---|
| 预约难 | 要翻好几个页面才知道哪个时段空着 | 信息分散在列表里，没有「按需求聚合」 |
| 规则不清 | 不知道能约多久、要提前几天、超时怎么算 | 规则写在文档里，用户不会主动读 |
| 审核慢 | 提交后长时间没人处理，时段被占死 | 流程长，且过期申请不释放 |

**核心假设**：用户更愿意「用对话把事办完」，而不是「学会一个表单的每一栏怎么填」。

---

## 二、系统架构

```
┌──────────────────────────────────────────────────────────┐
│ 前端 Vue 3 + Element Plus                                  │
│  登录 / 实验室预约 / 我的预约 / 预约审核 / AI 助手           │
└───────────────────────┬──────────────────────────────────┘
                        │ HTTP + SSE（fetch + ReadableStream）
┌───────────────────────▼──────────────────────────────────┐
│ 后端 FastAPI + SQLAlchemy                                  │
│  api/  →  service/  →  models/                             │
│  ├─ 预约业务：状态机 + 时段冲突检测 + 超时自动释放           │
│  └─ AI 模块：RAG 检索 + Tool Calling + 工具调用守卫 + SSE    │
└───────────┬───────────────────────────────┬──────────────┘
       ┌────▼─────┐                  ┌──────▼────────┐
       │  MySQL   │                  │ docs/KNOWLEDGE.md │
       │ 4 张表    │                  │ 规则知识库         │
       └──────────┘                  └───────────────┘
```

---

## 三、AI 链路的实现

### 1. 双引擎设计（一个能演示的取舍）

| 引擎 | 触发条件 | 作用 |
|---|---|---|
| **大模型版** [`ai/graph.py`](backend/app/ai/graph.py) | 配置了有效的 `OPENAI_API_KEY` | 用 LLM 做意图理解与工具决策，原生 Function Calling 循环 |
| **本地规则版** [`ai/local_agent.py`](backend/app/ai/local_agent.py) | 未配置 key，或模型调用失败 | 规则解析意图 + 真实的 RAG 检索 + 真实的工具调用 |

两条链路**共用同一套 RAG、工具定义和业务服务**，产出的 SSE 事件流格式完全一致，前端无需区分。

> 为什么这么做：让项目**开箱即跑**（没有 key 也能完整演示流程），同时保留接入任意兼容 OpenAI 接口的大模型的能力（DeepSeek / 通义 / vLLM 都可以）。面试时可以讲：换掉的是「决策层」，工具与业务逻辑复用。

### 2. RAG 检索

- 知识库 [`docs/KNOWLEDGE.md`](docs/KNOWLEDGE.md)：开放时间、预约规则、审核流程、设备要求、行为规范
- 按 Markdown 标题切块，缓存 df 统计
- **BM25 风格打分** + **领域同义词扩展**（「关门」→「开放时间」，「爽约」→「违约」）
- 检索不到时明确返回「知识库中没有相关规定」，不编造

### 3. 工具定义与守卫 [`ai/tools.py`](backend/app/ai/tools.py)

| 工具 | 类型 | 说明 |
|---|---|---|
| `list_labs` | 只读 | 列出实验室 |
| `query_available_slots` | 只读 | 查询某天空闲时段（实时数据） |
| `check_booking_conflict` | 只读 | 校验具体时段是否可约 |
| `create_booking` | **写操作** | 必须 `confirmed=True` 才放行 |

### 4. SSE 过程可见 [`api/ai.py`](backend/app/api/ai.py)

```
event: status      → "正在检索知识库与业务数据…"
event: tool_start  → {"name": "query_available_slots", "args": {...}}
event: tool_end    → {"name": "query_available_slots", "result": {...}}
event: token       → {"text": "..."}
event: done        → {"ok": true}
```

前端用 `fetch + ReadableStream` 手动解析（`EventSource` 不支持带 JWT 的 POST），并把工具调用渲染成可展开的卡片。

---

## 四、业务规则与状态机

**规则**（与知识库文档一致，代码在 [`booking_service.py`](backend/app/service/booking_service.py)）

| 规则 | 值 |
|---|---|
| 单次时长 | 1–4 小时 |
| 提前量 | 至少提前 2 小时，最多提前 7 天 |
| 开放时间 | 周一至周五 08:00–22:00，周六 09:00–18:00，周日不开放 |
| 占用判定 | `PENDING` 与 `APPROVED` 都视为占用 |

**状态机**

```
PENDING(待审核) ──┬──> APPROVED(已通过)
                  ├──> REJECTED(已拒绝，带原因)
                  ├──> CANCELLED(用户取消)
                  └──> CANCELLED(超过 24 小时未审核，定时任务自动释放)
```

后台 `asyncio` 任务每 60 秒扫描一次，取消超时未审核的申请，避免时段被长期占死。

---

## 五、踩过的坑

**1. 把实时数据塞进知识库 → 答得很离谱**
最初所有信息都进检索库，结果规则类问题很准、状态类问题很差（「明天下午 3 点还有空位吗」检索到一条旧规则就说有）。
改成「规则查知识库、状态查数据库」的分流后正常。

**2. 模型很自信地把事情做错**
不加守卫时，模型会在信息不全的情况下补齐参数直接写库。
解决：写操作前强制确认（截图 3 的拦截就是这一条）+ 循环上限 + 项目里的回滚/取消机制。

**3. 前后端中文编码**
PowerShell 直接拼 JSON 传中文会丢字，导致出现「?????」这样的脏数据。
定位后改为显式 UTF-8 编码传参，并清理了脏数据。

**4. 前端点击被遮挡**
自动化截图时 `.el-button--primary` 选到了别的按钮，改成按文本精确查找并直接派发 click。

---

## 六、目录结构

```
backend/
  app/
    api/          auth.py  user.py  lab.py  booking.py  ai.py
    service/      booking_service.py     # 规则、冲突检测、状态流转（AI 与页面共用）
    models/       user.py  lab.py  device.py  booking.py
    ai/
      rag.py            # BM25 + 同义词的规则检索
      tools.py          # 工具定义与路由（含写操作守卫）
      graph.py          # LLM 版 Agent（Function Calling 循环）
      local_agent.py    # 无 key 时的本地规则引擎
    main.py
  seed.py               # 演示数据（实验室/设备/账号/预约）
  requirements.txt
frontend/
  src/
    api/index.js        # 请求封装 + SSE 解析
    views/              Login / Lab / MyBooking / Audit / AiChat
    layouts/Layout.vue
docs/
  KNOWLEDGE.md          # 知识库
screenshots/
```

---

## 七、运行方式

```bash
# 1) 后端
cd backend
python -m venv .venv
.venv\Scripts\activate            # Windows
pip install -r requirements.txt

copy .env.example .env            # 填入数据库配置；LLM 可不填
python seed.py                    # 灌入演示数据
uvicorn app.main:app --reload     # http://127.0.0.1:8000

# 2) 前端
cd frontend
npm install
npm run dev                       # http://localhost:5173
```

**演示账号**

| 账号 | 密码 | 角色 |
|---|---|---|
| `student` | `123456` | 学生 |
| `admin` | `123456` | 管理员（可审核） |

> 不配置 `OPENAI_API_KEY` 也能完整体验：系统会自动使用本地规则引擎，RAG 检索与工具调用都是真实执行的。
> 想接入大模型，在 `.env` 里填 `OPENAI_API_KEY` / `OPENAI_BASE_URL` / `LLM_MODEL` 即可（兼容 OpenAI 接口）。

---

## 八、我负责的部分

**全部**（独立完成）：

- 需求调研与痛点定义、核心假设
- 预约业务流程与状态机设计、冲突检测与超时释放
- 数据表设计（用户 / 实验室 / 设备 / 预约）
- 前后端实现（Vue3 + FastAPI + MySQL）
- AI 链路：知识库与检索、工具定义与守卫、双引擎决策、SSE 流式
- 联调、脏数据排查、UI 调整与截图验证

---

## License

个人学习与作品展示用途。
