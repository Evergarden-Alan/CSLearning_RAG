# RAG 项目深度重构与性能优化计划

你现在的角色是一位资深的 Python 架构师。当前这个 RAG 项目存在严重的 OOM 崩溃（`std::bad_alloc`）、全量重建极慢以及职责耦合的问题。你需要帮我按照以下 Phase 逐步进行重构。

## 🎯 重构目标
1. **彻底解决崩溃丢失进度问题：** 引入文件 MD5 校验和中间态 Markdown 持久化，实现**增量构建**。
2. **进程隔离防 OOM：** 使用 `ProcessPoolExecutor` 隔离 Docling 的解析，遇到 C++ 级别崩溃时能自动降级为安全模式。
3. **架构解耦：** 将 ETL 数据管道（Pipeline）与在线检索服务（Engine）物理分离。

---

## 🚀 执行计划（Phases）

请严格按照以下步骤执行。**每完成一个 Phase，必须运行相关脚本验证无误后，再进入下一个 Phase。**

### Phase 1: 目录结构调整与配置优化
1. 在 `data/` 下创建新的目录结构：
   - `data/raw/` (原始文档)
   - `data/interim/` (存放解析好的 `.md` 中间文件)
   - `data/vector_store/` (向量库)
2. 在 `src/` 下创建三个子包：`pipeline/`, `engine/`, `core/`，并添加 `__init__.py`。
3. 将 `config.py` 移动到 `src/core/config.py`（并调整外部引用的路径）。在配置中新增 `INTERIM_DATA_DIR` 的路径定义。

### Phase 2: 增量解析与进程隔离 (重构 Ingestion)
1. 将 `src/ingestion.py` 移动到 `src/pipeline/ingestion.py`。
2. **引入增量逻辑：** 编写一个基于文件内容的 MD5 计算函数。在处理任意 PDF/MD 文件前，检查 `data/interim/{md5_hash}.md` 是否存在。如果存在，直接读取该 MD 文件返回，跳过解析流程。
3. **引入防崩溃进程隔离：** 将 Docling 的解析调用封装在一个独立的函数中。在 `ingest_all_parallel` 中，将 `ThreadPoolExecutor` 替换为 `ProcessPoolExecutor`。
4. **安全降级 (Fallback)：** 如果子进程抛出异常（包括 `ProcessBroken` 等应对 `std::bad_alloc` 的错误），捕获它，并自动调用 `pypdf` 或 `PyMuPDF` 进行纯文本后备提取，将结果保存到 interim 中。

### Phase 3: 切分与 Embedding 解耦
1. 将 `src/chunking_and_embed.py` 拆分为两个文件：
   - `src/pipeline/chunking.py`：只保留 `AcademicNodeParser` 和文本相关的正则处理、PPT metadata 级联逻辑。
   - `src/core/embedding.py`：专职提供 `create_embedding_model()`，做成单例模式（Singleton），防止显存中加载多个 bge-m3 模型。
2. 修复所有旧的 import 引用。

### Phase 4: 检索引擎与 Agent 归位
1. 将 `src/retriever.py` 移动到 `src/engine/retriever.py`，并确保它调用新的 `src/core/embedding.py`。
2. 将 `src/agent.py` 移动到 `src/engine/agent.py`。
3. 修改 `rebuild.py`：它现在应该调用 `src/pipeline/ingestion.py` -> 保存 interim -> 调用 `src/pipeline/chunking.py` -> 调用 `src/engine/retriever.py` 中的建库逻辑。

### Phase 5: 测试与清理
1. 检查根目录下的 `main.py` 和 `server.py`，更新它们对 `src.engine...` 和 `src.core...` 的 import 路径。
2. 编写一个测试函数在终端运行，确保重构后的模块加载无误。
3. 告诉我重构完成，并提供一份新的项目树状结构图（Tree）。

---
**⚠️ 严格限制：**
- 修改代码时，绝对不能删除原有的“防断裂切分（代码块和数学公式保护）”和“PPT元数据级联”逻辑。
- 只有在收到我的明确确认后，才能进入下一个 Phase。现在请从 Phase 1 开始。