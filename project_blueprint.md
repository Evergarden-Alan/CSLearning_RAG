# 项目目标：学术教材与PPT专属 Agentic RAG 系统

你现在的角色是一个资深的 Python AI 工程师。你需要帮我从零开始构建一个本地的 RAG Agent，核心目标是处理《算法导论》等含有伪代码/数学公式的教材，以及老师授课的 PPT 导出件（Markdown/PDF 格式）。

## 🛠️ 技术栈要求
- **编程语言：** Python 3.10+
- **环境管理：** 必须生成 `requirements.txt` 或 `pyproject.toml`
- **文档解析：** `docling` (用于精准解析 PDF，保留版面、公式和表格为 Markdown)
- **文本切分与编排：** `llama-index` (核心框架)
- **Embedding 模型：** `llama-index-embeddings-huggingface` 配合智源 `BAAI/bge-m3` 模型（本地运行）
- **向量数据库：** `chromadb` 或 `qdrant-client` (轻量级本地化)
- **LLM 接口：** `openai` 官方库（因为 DeepSeek API 完全兼容 OpenAI 格式）

## 🧠 核心业务规则（必须遵守）
在编写数据预处理和切分逻辑时，必须实现以下特化策略：
1. **防断裂切分（Block-Level Preserving）：** 识别 Markdown 中的代码块（```）和 LaTeX 公式块，在切块（Chunking）时，绝对不能将一个完整的代码块或公式从中间截断。
2. **大区块缓存策略（Large Chunking）：** 因为 DeepSeek 支持极低成本的长上下文缓存，文档切块的 `chunk_size` 请设置得比较大（如 2000-4000 tokens），`chunk_overlap` 设为 200。
3. **PPT 元数据级联：** 针对 PPT 解析出的 Markdown 文件，如果检测到分页符（例如 `---`），需将当前页之前的“最高层级标题”作为 Metadata 附加到该块中。

---

## 🚀 执行计划（Phases）

请严格按照以下阶段逐步执行，每完成一个阶段，运行并验证无误后，再向我汇报并进入下一阶段。

### Phase 1: 基础环境与配置初始化
1. 创建项目目录结构（如 `src/`, `data/raw/`, `data/vector_store/`, `config.py`）。
2. 创建 `.env` 文件模板，包含 `DEEPSEEK_API_KEY` 和 `DEEPSEEK_BASE_URL="[https://api.deepseek.com/v1](https://api.deepseek.com/v1)"`。
3. 编写 `config.py`，集中管理各类参数（如 Chunk size、模型路径、API key 读取等）。
4. 创建依赖文件并提醒我安装。

### Phase 2: 文档预处理与解析模块 (Docling)
1. 在 `src/` 下创建 `ingestion.py`。
2. 编写逻辑：使用 `docling` 读取 `data/raw/` 下的 PDF 文件，将其完美转换为带有完整 Markdown 标记（特别是代码块和表格）的文本格式。
3. 编写针对 Markdown 文件的本地读取逻辑。
4. 编写一个简单的测试脚本，验证一个测试 PDF 是否能成功输出标准的 Markdown 文本。

### Phase 3: 特化切块与本地 Embedding
1. 在 `src/` 下创建 `chunking_and_embed.py`。
2. 引入 LlamaIndex 的 `MarkdownNodeParser` 或自定义 NodeParser，实现**“核心业务规则”**中的“防断裂切分”和“大区块设置”。
3. 配置本地 HuggingFace Embedding 模型 (`BAAI/bge-m3`)。
4. 打印出几个切分后的 Node（节点）内容，让我检查伪代码和公式是否保持了完整。

### Phase 4: 向量库构建与检索测试
1. 在 `src/` 下创建 `retriever.py`。
2. 将 Phase 3 中生成的 Nodes 存入 ChromaDB 或 Qdrant 本地持久化目录中 (`data/vector_store/`)。
3. 实现一个基于 LlamaIndex 的 Retriever，能够接收一个 Query 并返回 Top-K 个相关的 Nodes。
4. 编写一个测试函数，输入类似 "红黑树的插入伪代码" 的问题，打印出检索到的文档内容和相似度分数。

### Phase 5: DeepSeek API 接入与 Agent 组装
1. 在 `src/` 下创建 `agent.py`。
2. 使用 OpenAI SDK 接入 DeepSeek 模型（默认使用 `deepseek-chat` 即 V3，预留 `deepseek-reasoner` 即 R1 的接口）。
3. 编写 System Prompt：告知大模型它是一个严谨的计算机科学助教，回答必须基于提供的 Context，针对代码和公式要给出详细的解释。
4. 将 Retriever (Phase 4) 和 DeepSeek LLM 结合，实现完整的 RAG 对话流水线。
5. （可选）如果可能，使用 LlamaIndex 的 Function Calling 封装 Retriever 作为 Agent 的 Tool。

### Phase 6: 终端交互界面（CLI）
1. 在根目录创建 `main.py`。
2. 实现一个简洁的交互式命令行循环（REPL），允许我输入问题，系统返回检索结果和 DeepSeek 的回答。

---
开始工作吧！请先阅读以上所有要求，然后从 **Phase 1** 开始执行你的第一个操作。