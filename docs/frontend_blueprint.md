# 任务目标：构建学术 RAG Agent 的 React 前端页面

你现在是一位资深的前端架构师。后端的 FastAPI 服务（`server.py`）已经就绪，包含了流式对话、上下文引用返回等功能。你的任务是在当前项目根目录下创建一个现代化的 React 前端应用。

## 🛠️ 技术栈要求
- **构建工具：** Vite
- **框架：** React + TypeScript (或 JavaScript)
- **CSS 框架：** Tailwind CSS
- **图标库：** `lucide-react`
- **Markdown 渲染：** `react-markdown` + `remark-math` + `rehype-katex` (因为是学术 RAG，必须支持 LaTeX 数学公式渲染) + `react-syntax-highlighter` (代码高亮)

## 🔌 API 契约 (后端已实现)
后端运行在 `http://localhost:8000`。
1. **健康检查：** `GET /api/health` 
   - 返回: `{"status": "ok", "index_loaded": true, "model": "..."}`
2. **流式对话：** `POST /api/chat/stream`
   - Body: `{"question": "...", "use_history": true, "model": "chat"}`
   - SSE 事件:
     - `event: sources` -> data 为 JSON 数组，包含检索到的来源。
     - `event: token` -> data 为大模型流式输出的文本片段。
     - `event: error` -> data 包含错误信息。
     - `event: done` -> 结束。
3. **清空历史：** `POST /api/clear`

---

## 🚀 执行计划（Phases）

请严格按照以下步骤执行。每完成一个 Phase 都要向我确认，不要一次性全部写完。

### Phase 1: Vite 项目初始化与 Tailwind 配置
1. 在项目根目录下，使用 Vite 创建一个名为 `frontend` 的 React 项目。
2. 进入 `frontend` 目录，配置 `package.json`，安装 Tailwind CSS 及其相关依赖（PostCSS, Autoprefixer）。
3. 初始化 `tailwind.config.js` 和 `index.css`。
4. 安装核心依赖：`lucide-react`, `react-markdown`, `remark-math`, `rehype-katex`, `react-syntax-highlighter`。
5. 在 `vite.config.ts` (或 js) 中配置 proxy：将 `/api` 代理到 `http://localhost:8000`，解决开发环境跨域问题。

### Phase 2: 基础 UI 骨架与组件划分
1. 在 `frontend/src` 下清空自带的臃肿样式，创建干净的 `App.tsx`。
2. 页面布局需包含：
   - **顶部导航栏 (Header)：** 显示项目名称，以及后端当前加载的模型和向量库状态（调用 `/api/health`）。
   - **主聊天区域 (ChatArea)：** 占据屏幕主要空间，支持滚动。
   - **底部输入区 (InputArea)：** 包含一个多行输入框和一个发送按钮。支持 Enter 发送，Shift+Enter 换行。
3. 实现这些 UI 的纯静态版本（暂时不连 API），使用 Tailwind 写出类似 ChatGPT 的清爽灰色/白色主题。

### Phase 3: 核心逻辑 - SSE 流式请求
1. 在前端实现发送逻辑：用户点击发送后，将用户的消息加入本地状态。
2. 使用原生的 `fetch` 配合处理 Server-Sent Events (SSE)，或者使用原生的 `EventSource` 请求 `/api/chat/stream`。
   *(注意：如果用 `fetch` 读取流，需处理 `ReadableStream` 并解析 `data: ` 和 `event: ` 前缀；这比普通 REST API 复杂，请仔细编写解析逻辑)*。
3. 接收到 `sources` 事件时，将其保存为当前 AI 消息的“参考资料”状态。
4. 接收到 `token` 事件时，实时拼接到当前 AI 消息的文本中，实现打字机效果。

### Phase 4: Markdown 与数学公式渲染
1. 编写一个 `MessageBubble` 组件，用于渲染单条消息。
2. 引入 `react-markdown`，配置好 `remark-math` 和 `rehype-katex` 插件，确保包含 `$$` 或 `$` 的公式能被正确渲染为数学公式（记得在 `index.html` 或顶层引入 KaTeX 的 CSS 文件，否则公式排版会乱）。
3. 配置代码高亮组件，确保教材里的伪代码能够高亮显示。
4. 在 AI 消息的底部或内部，优雅地展示 `sources`（检索来源），可以通过一个折叠面板（Accordion）或小气泡展示匹配到的文档名和相似度。

### Phase 5: 联调与 Build 测试
1. 提醒我启动后端的 `server.py`。
2. 运行 `npm run dev` 让我查看页面效果并进行测试。
3. 测试无误后，运行 `npm run build`，确保 `dist` 文件夹成功生成，以便后端的 `server.py` 能够作为静态文件进行托管。

---
准备好后，请从 **Phase 1** 开始执行。