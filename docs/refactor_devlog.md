# RAG 项目深度重构开发文档

> **日期：** 2026-06-13  
> **重构目标：** 彻底解决 OOM 崩溃、实现增量构建、架构解耦（Pipeline/Engine/Core 三层分离）

---

## 📐 重构前架构

```
src/
├── __init__.py
├── agent.py              # RAGAgent（检索 + DeepSeek LLM）
├── chunking_and_embed.py # 切分 + Embedding 模型（耦合）
├── ingestion.py          # Docling PDF 解析（ThreadPoolExecutor）
└── retriever.py          # FAISS/ChromaDB 向量库与检索（独立 _create_embed_model）
config.py                 # 全局配置（根目录）
```

**主要问题：**
1. `std::bad_alloc` C++ 级别崩溃 → 整个进程终止，丢失进度
2. 每次重建都全量解析所有 PDF → 冗余耗时
3. Embedding 模型在多个模块中重复加载 → 显存浪费
4. 数据处理与在线服务耦合在同一层级 → 职责不清

---

## 🏗️ 重构后架构

```
src/
├── __init__.py
├── core/                 # 🔧 核心层：配置、模型
│   ├── __init__.py
│   ├── config.py         # 集中配置 + INTERIM_DATA_DIR
│   └── embedding.py      # BGE-M3 Singleton（防重复加载）
├── pipeline/             # 📦 管道层：ETL 数据处理
│   ├── __init__.py
│   ├── ingestion.py      # MD5 增量缓存 + ProcessPoolExecutor + Fallback
│   └── chunking.py       # 防断裂切分 + PPT 元数据级联
└── engine/               # 🚀 引擎层：在线检索 + Agent
    ├── __init__.py
    ├── retriever.py      # FAISS/ChromaDB 向量库（使用共享 embedding）
    └── agent.py          # RAGAgent（检索 + DeepSeek LLM）
```

**数据目录：**
```
data/
├── raw/          # 原始 PDF 和 Markdown 文件
├── interim/      # {md5_hash}.md — 解析后的中间 Markdown 缓存
└── vector_store/ # FAISS/ChromaDB 向量索引持久化
```

---

## 🔄 Phase 1: 目录结构调整与配置优化

### 变更内容
| 操作 | 详情 |
|------|------|
| 新建目录 | `data/interim/`, `data/vector_store/`（统一命名） |
| 新建子包 | `src/pipeline/`, `src/engine/`, `src/core/`（各含 `__init__.py`） |
| 移动文件 | `config.py` → `src/core/config.py` |
| 新增配置 | `INTERIM_DATA_DIR = DATA_DIR / "interim"` |
| 修正路径 | `PROJECT_ROOT = Path(__file__).parent.parent.parent`（适配新目录深度） |

### 影响范围
- `main.py`, `rebuild.py`, `server.py`
- `src/ingestion.py`, `src/chunking_and_embed.py`, `src/retriever.py`, `src/agent.py`
- 所有 `from config import ...` → `from src.core.config import ...`

---

## 🔒 Phase 2: 增量解析与进程隔离

### 2.1 MD5 增量缓存

**核心函数：**
```python
def compute_file_md5(file_path: Path) -> str
    # 分块读取，O(1) 内存，支持任意大小文件

def load_cached_markdown(file_path: Path) -> Optional[str]
    # 计算 MD5 → 检查 data/interim/{md5}.md → 命中则返回

def save_interim_markdown(file_path: Path, markdown: str) -> Path
    # 保存解析结果到 data/interim/{md5}.md
```

**设计决策：**
- 使用内容 MD5 而非文件名 — 文件重命名/移动也能命中缓存
- 缓存键独立于时间戳 — 内容相同时总是命中

### 2.2 ProcessPoolExecutor 进程隔离

```python
with ProcessPoolExecutor(max_workers=...) as executor:
    # 每个子进程独立运行 Docling
    # C++ std::bad_alloc → 子进程崩溃 → 主进程捕获 ProcessBroken
```

**关键设计：**
- `_convert_pdf_worker()` 是顶层函数（可被 pickle 序列化）
- 子进程内完成：缓存检查 → Docling 解析 → 缓存保存（全流程闭环）
- Windows 使用 `spawn` 模式，子进程需重新导入模块

### 2.3 三级安全降级

```
Docling 解析
  ↓ 失败
PyMuPDF (fitz) 提取
  ↓ 失败
pypdf 提取 → 保存到 interim
```

即使 Docling 因 C++ OOM 崩溃，主进程也能捕获异常并降级提取纯文本。

### 2.4 文件迁移
- `src/ingestion.py` → `src/pipeline/ingestion.py`
- 更新 `rebuild.py`、`main.py` 的 import 路径

---

## ✂️ Phase 3: 切分与 Embedding 解耦

### 3.1 拆分方案

| 原文件 | 新位置 | 职责 |
|--------|--------|------|
| `chunking_and_embed.py` → | `src/pipeline/chunking.py` | `AcademicNodeParser`、防断裂切分、PPT 元数据级联、`chunk_documents()`、`inspect_nodes()` |
| | `src/core/embedding.py` | `create_embedding_model()`（Singleton）、`reset_embedding_model()` |

### 3.2 Embedding Singleton

```python
_embed_model: HuggingFaceEmbedding = None

def create_embedding_model() -> HuggingFaceEmbedding:
    global _embed_model
    if _embed_model is None:
        _embed_model = HuggingFaceEmbedding(...)
    return _embed_model
```

**效果：** 无论多少个模块调用，内存中始终只有一个 BGE-M3 实例（~2.2GB）。

### 3.3 保留的核心逻辑

✅ **防断裂切分：**
- `find_protected_spans()` — 检测受保护块（代码围栏 `\`\`\`` + 数学公式 `$$`）
- `is_inside_protected()` — 位置判断
- `find_safe_boundary()` — 安全切分边界搜索
- `_is_valid_chunk()` — 验证未闭合标记

✅ **PPT 元数据级联：**
- `extract_slide_metadata()` — 解析 `---` 分隔符 + 层级标题
- `apply_ppt_metadata()` — 将最高级标题注入节点 `metadata["slide_heading"]`

---

## 🔗 Phase 4: 检索引擎与 Agent 归位

### 4.1 文件迁移

| 源文件 | 目标文件 | 关键变更 |
|--------|----------|----------|
| `src/retriever.py` | `src/engine/retriever.py` | 移除局部 `_create_embed_model()`，改用 `src.core.embedding.create_embedding_model()` |
| `src/agent.py` | `src/engine/agent.py` | import 路径更新为 `src.engine.retriever` |

### 4.2 Embedding 统一

**重构前：** `retriever.py` 有自己的 `_create_embed_model()`，与 `chunking_and_embed.py` 中的 `create_embedding_model()` 是独立的两个函数 → 可能加载两个模型副本。

**重构后：** 所有模块通过 `src.core.embedding.create_embedding_model()` 获取同一个 singleton 实例。

### 4.3 rebuild.py 流程

```
ingest_all_parallel()           # src.pipeline.ingestion
  → MD5 检查 / ProcessPoolExecutor + Docling
  → 保存 interim 缓存
    ↓
chunk_documents()               # src.pipeline.chunking
  → AcademicNodeParser
  → 防断裂验证 + PPT 元数据
    ↓
build_index()                   # src.engine.retriever
  → FAISS/ChromaDB embedding + 持久化
```

### 4.4 Windows multiprocessing 修复

`rebuild.py` 添加 `if __name__ == "__main__"` 包装 — **Windows `spawn` 模式必要**，防止子进程重复执行迭代脚本。

---

## ✅ Phase 5: 测试与验证

### 测试结果（9/9 通过）

| 测试 | 验证内容 | 结果 |
|------|----------|------|
| A | `src.core`, `src.pipeline`, `src.engine` 包可导入 | ✅ |
| B | `config.py` 所有路径存在，配置值正确 | ✅ |
| C | `embedding.py` Singleton 模式（两次调用返回同一实例） | ✅ |
| D | `ingestion.py` MD5 缓存 + ProcessPoolExecutor 确认 | ✅ |
| E | `chunking.py` 防断裂（2 个受保护块）+ PPT 元数据（2 页检测）+ 切分 | ✅ |
| F | `retriever.py` 无重复 `_create_embed_model`，使用共享模型 | ✅ |
| G | `agent.py` RAGAgent + 辅助函数可导入 | ✅ |
| H | 无残留旧文件 | ✅ |
| I | `rebuild.py`/`main.py`/`server.py` import 路径正确 | ✅ |

### 项目树状结构

```
C:\Users\VE111\Documents\project\RAG_AGENT\
├── CLAUDE.md
├── main.py                    # 交互式 CLI
├── rebuild.py                 # 全量重建脚本
├── server.py                  # FastAPI Web 服务
├── requirements.txt
├── refactor_plan.md           # 重构计划
├── .env / .env.template
├── bge-m3/                    # 本地嵌入模型
├── src/
│   ├── __init__.py
│   ├── core/
│   │   ├── __init__.py
│   │   ├── config.py          # 集中配置
│   │   └── embedding.py       # BGE-M3 Singleton
│   ├── pipeline/
│   │   ├── __init__.py
│   │   ├── ingestion.py       # MD5增量 + ProcessPool + Fallback
│   │   └── chunking.py        # 防断裂切分 + PPT元数据级联
│   └── engine/
│       ├── __init__.py
│       ├── retriever.py       # FAISS/ChromaDB 向量库
│       └── agent.py           # RAGAgent（检索+LLM）
├── data/
│   ├── raw/                   # 原始文档（PDF + MD）
│   ├── interim/               # 解析缓存（{md5}.md）
│   └── vector_store/          # 向量索引
└── docs/
    └── refactor_devlog.md     # 本文档
```

---

## 🎯 重构成果总结

| 目标 | 实现方式 | 状态 |
|------|----------|------|
| 解决 OOM 崩溃丢失进度 | ProcessPoolExecutor 进程隔离 + 三级 Fallback | ✅ |
| 增量构建 | MD5 内容哈希 → `data/interim/{md5}.md` 缓存 | ✅ |
| 架构解耦 | Pipeline（ETL）/ Engine（在线）/ Core（配置+模型）三层分离 | ✅ |
| 防重复加载 | Embedding Singleton 模式 | ✅ |
| 保护核心逻辑 | 防断裂切分 + PPT 元数据级联 完整保留 | ✅ |

### 向后兼容

- `main.py` CLI 接口不变
- `server.py` API 端点不变
- 环境变量 `.env` 格式不变

### 已知注意事项

1. **Windows ProcessPoolExecutor：** 使用 `spawn` 启动方式，子进程导入时间较长（需重新导入 llama_index 等），首次并行解析会有额外开销。MD5 缓存命中后此开销消失。
2. **Fallback 质量：** pypdf/PyMuPDF 降级提取的是纯文本，丢失了 Docling 的表格/布局分析，但保证了鲁棒性。
3. **Interim 缓存清理：** `data/interim/` 中的文件可安全删除，下次解析时会重建。

---

## 🌐 React 前端开发

> **日期：** 2026-06-13  
> **技术栈：** Vite + React + TypeScript + Tailwind CSS v4  
> **蓝图：** `docs/frontend_blueprint.md`

### 架构总览

```
frontend/
├── vite.config.ts              # @tailwindcss/vite + /api proxy
├── index.html
├── package.json
└── src/
    ├── main.tsx                # React 挂载点
    ├── index.css               # Tailwind v4 + KaTeX CSS
    ├── types.ts                # Message, Source, HealthStatus
    ├── api.ts                  # SSE 流解析 + streamChat()
    ├── App.tsx                 # 根组件：状态管理 + 流式编排
    └── components/
        ├── Header.tsx          # 品牌 + 向量库状态 + 模型名称
        ├── ChatArea.tsx        # 消息列表 + 空状态 + 自动滚底
        ├── MessageBubble.tsx   # Markdown + LaTeX + 代码高亮 + 来源面板
        └── InputArea.tsx       # 多行输入 + Enter发送/Shift+Enter换行
```

### Phase 1: Vite 项目初始化

| 操作 | 详情 |
|------|------|
| 脚手架 | `npm create vite@latest frontend -- --template react-ts` |
| Tailwind CSS | v4.3，使用 `@tailwindcss/vite` 插件（无需 postcss.config.js） |
| API 代理 | Vite proxy：`/api` → `http://localhost:8000` |
| 核心依赖 | `lucide-react`, `react-markdown`, `remark-math`, `rehype-katex`, `katex`, `react-syntax-highlighter` |

### Phase 2: UI 骨架

| 组件 | 职责 | 关键细节 |
|------|------|----------|
| `Header` | 顶部导航 | `fetch /api/health` → Database/Cpu 双色图标 + 模型名 |
| `ChatArea` | 聊天列表 | 空状态引导、`max-w-3xl` 居中、`scrollIntoView` 自动滚底 |
| `MessageBubble` | 消息气泡 | 用户蓝底右对齐 / AI 灰底左对齐、Bot/User 头像 |
| `InputArea` | 输入区域 | `textarea` 自适应高度（max 200px）、Enter/Shift+Enter 区分 |

### Phase 3: SSE 流式对话

**`api.ts` — SSE 解析引擎：**

```
fetch POST /api/chat/stream
  → ReadableStream
    → parseSSEStream()       按 \n\n 分帧，解析 event:/data: 行
      → onToken()             逐个 token 追加到消息（打字机效果）
      → onSources()           保存检索来源元数据
      → onError()             追加 ⚠️ 错误提示
      → onDone()              标记 isStreaming = false
```

不使用 `EventSource`（不支持 POST body），手写 `fetch` + `ReadableStream` 解析器。

### Phase 4: Markdown + LaTeX 渲染

| 内容类型 | 渲染引擎 | 配置 |
|------|------|------|
| Markdown 基础语法 | `react-markdown` v10 | 标题、列表、粗斜体、链接 |
| LaTeX 行内公式 `$...$` | `remark-math` → `rehype-katex` | KaTeX CSS 在 `index.css` 全局导入 |
| LaTeX 块级公式 `$$...$$` | 同上 | 居中渲染，自动处理 |
| 代码块 ` ```lang ` | `react-syntax-highlighter` v16 (Prism) | `oneDark` 主题 + 语言标签栏 |
| 表格 | 自定义 `th/td` 组件 | 边框 + 灰色表头 + `overflow-x-auto` |
| 资料来源 | 折叠面板 (Accordion) | 文件名 + 相似度% + 200 字预览 |

### Phase 5: 联调验证

| 测试项 | 结果 |
|--------|------|
| 后端 SSE `/api/chat/stream` | `sources`(5条) → `token`(逐字) → `done` ✅ |
| 前端 `npm run build` | 生成 `dist/`，含 JS + CSS + 58 个 KaTeX 字体 ✅ |
| 后端托管前端 | `GET /` → 200 `text/html`，`server.py` 自动 serve `frontend/dist/` ✅ |

### 启动命令

```bash
# 开发模式（前后端分离）
cd frontend && npm run dev       # :5173 → proxy /api → :8000
python server.py                 # :8000

# 生产模式
cd frontend && npm run build     # 输出到 dist/
python server.py                 # :8000，自动托管 dist/
```

### 已知注意事项

1. **JS Bundle 大小：** ~1.2MB（含 Prism 语言高亮 + KaTeX 字体），首次加载略慢，后续浏览器缓存命中。
2. **KaTeX 全局 CSS：** 必须在 `index.css` 中 `@import "katex/dist/katex.min.css"`，否则公式排版错乱。
3. **依赖版本兼容：** `react-syntax-highlighter` v16 使用 ESM import（`dist/esm/styles/prism`），`react-markdown` v10 插件需分别导入 `remark-math` 和 `rehype-katex`。

---

## 📊 完整项目树（最终）

```
RAG_AGENT/
├── main.py                    # 交互式 CLI
├── rebuild.py                 # 全量重建脚本
├── server.py                  # FastAPI Web 服务 + 前端托管
├── requirements.txt
├── CLAUDE.md
│
├── src/
│   ├── core/
│   │   ├── config.py              # 集中配置
│   │   └── embedding.py           # BGE-M3 Singleton
│   ├── pipeline/
│   │   ├── ingestion.py           # MD5增量 + ProcessPoolExecutor + Fallback
│   │   └── chunking.py            # 防断裂切分 + PPT元数据级联
│   └── engine/
│       ├── retriever.py           # FAISS/ChromaDB 向量库
│       └── agent.py               # RAGAgent
│
├── frontend/
│   ├── vite.config.ts             # Tailwind + /api proxy
│   └── src/
│       ├── api.ts                 # SSE 流式解析
│       ├── App.tsx                # 根组件
│       └── components/
│           ├── Header.tsx
│           ├── ChatArea.tsx
│           ├── MessageBubble.tsx   # Markdown + LaTeX + 代码高亮
│           └── InputArea.tsx
│
├── data/
│   ├── raw/                       # 原始文档
│   ├── interim/                   # MD5 解析缓存
│   └── vector_store/              # FAISS 向量索引
│
└── docs/
    ├── refactor_devlog.md         # 本文档
    └── frontend_blueprint.md      # 前端蓝图
```
