# 测试与验证指南

本文档说明如何对 RAG Agent 各模块进行分层测试，以及完整的索引重建和端到端验证流程。

## 测试架构

整个 RAG 流水线分为 4 个独立模块，每个模块可单独验证：

```
ingestion  →  chunking  →  retriever  →  agent
  (解析)       (切块)       (检索)       (生成)
```

**测试原则：逐层验证，上层依赖下层保证正确。**

---

## 1. 模块级测试

### 1.1 文档解析（ingestion）

**目的：** 验证 Docling 能正确解析 PDF，Markdown 能正常读取。

```bash
python -c "
import sys; sys.path.insert(0, '.')
from src.ingestion import ingest_all
from config import RAW_DATA_DIR

# 先放一个测试 PDF 到 data/raw/
data = ingest_all()
print(f'PDF: {len(data[\"pdfs\"])} 个')
print(f'MD:  {len(data[\"markdowns\"])} 个')

# 检查第一个 PDF 的解析结果
if data['pdfs']:
    first = data['pdfs'][0]
    print(f'文件: {first[\"filename\"]}')
    print(f'长度: {len(first[\"markdown\"])} 字符')
    # 预览前 500 字符
    print(first['markdown'][:500])
"
```

**通过标准：**
- PDF 解析输出非空 Markdown 文本
- 代码块、表格、公式保留在输出中
- 无 "OCR failed" 或异常报错

### 1.2 切块与 Embedding（chunking）

**目的：** 验证防断裂切分逻辑和 Embedding 模型正常。

```bash
python -c "
import sys; sys.path.insert(0, '.')
from src.chunking_and_embed import chunk_documents, inspect_nodes

# 用一段含伪代码和公式的 Markdown 测试
doc = {
    'filename': 'test.md',
    'content': '''# 测试

## 伪代码
\`\`\`
INSERT-SORT(A)
    for j = 2 to A.length
        key = A[j]
        i = j - 1
\`\`\`

## 公式
$$
T(n) = 2T(n/2) + \\\\Theta(n)
$$
'''
}
nodes = chunk_documents([doc])
print(f'生成 {len(nodes)} 个节点')
inspect_nodes(nodes, max_nodes=5)
"
```

**通过标准：**
- 所有节点的代码块 fence 数均为偶数（无截断）
- 所有节点的 `$$` 数量均为偶数（无截断）
- Embedding 模型加载无报错

### 1.3 检索（retriever）

**目的：** 验证向量库读写和检索相关性。

```bash
python -c "
import sys; sys.path.insert(0, '.')
from src.retriever import search

# 前提：已运行过 rebuild.py 构建了索引
results = search('红黑树的插入伪代码')
for i, r in enumerate(results[:3]):
    print(f'{i+1}. [{r[\"score\"]:.4f}] {r[\"metadata\"].get(\"file_name\",\"?\")}')
    print(f'   {r[\"text\"][:150]}...')
    print()
"
```

**通过标准：**
- 返回 Top-K 个结果，score > 0
- 检索词"红黑树"命中的文档包含红黑树相关内容
- 向量库从磁盘加载正常

### 1.4 RAG Agent（agent）

**目的：** 验证完整 RAG 流水线（检索 + LLM 生成）。

```bash
python -c "
import sys; sys.path.insert(0, '.')
from src.agent import RAGAgent

agent = RAGAgent()
answer = agent.query('什么是红黑树？列出它的5条性质。')
print(answer)
"
```

**通过标准：**
- 回答基于检索到的上下文（非凭空生成）
- 包含资料来源引用
- DeepSeek API 无 401/500 错误

---

## 2. 端到端测试（完整流程）

### 2.1 全新索引重建

```bash
# 1. 清空旧数据
rm -rf data/vector_store/*

# 2. 重建
python rebuild.py
```

**时间预估：**
| 阶段 | 耗时 |
|------|------|
| PDF 解析 | 5~30 秒/个 × ~50 个 ≈ 10~25 分钟 |
| Markdown 读取 | <1 秒 |
| Embedding 生成 | 1~2 分钟 |
| ChromaDB 写入 | <30 秒 |

**通过标准：** `rebuild.py` 正常退出，打印 "✅ 完成！N 个节点已入库"。

### 2.2 CLI 交互验证

```bash
python main.py
```

在 REPL 中输入测试问题：
```
红黑树的5条性质是什么？
快速排序的伪代码？
BFS 和 DFS 有什么区别？
```

**通过标准：** 每次回答包含检索来源、基于上下文生成、回答专业准确。

### 2.3 Web API 验证（可选）

```bash
# 启动服务
python server.py &

# 健康检查
curl http://localhost:8000/api/health

# 问答测试
curl -X POST http://localhost:8000/api/chat \
  -H 'Content-Type: application/json' \
  -d '{"question":"红黑树的插入伪代码"}'
```

---

## 3. 常见问题排查

| 症状 | 可能原因 | 解决 |
|------|---------|------|
| `No vector index found` | 未重建索引 | `python rebuild.py` |
| `Authentication Fails` | API Key 无效 | 检查 `.env` 中的 `DEEPSEEK_API_KEY` |
| `libGL.so.1` 错误 | WSL 缺 OpenGL | `pip install opencv-python-headless` |
| OCR 识别质量差 | 扫描件模糊 | Docling 会自动降级处理，或用清晰版 PDF |
| 检索不相关 | 文档未涵盖问题领域 | 补充相关教材到 `data/raw/` |
| Embedding 加载慢 | 首次加载 bge-m3 | 模型约 2GB，首次加载 10~30 秒 |

---

## 4. 回归测试检查清单

每次修改 `src/` 后，按以下顺序验证：

- [ ] `python -c "from src.ingestion import convert_pdf_to_markdown; print('OK')"`
- [ ] `python -c "from src.chunking_and_embed import chunk_documents; print('OK')"`
- [ ] `python -c "from src.retriever import load_existing_index; idx=load_existing_index(); print('OK' if idx else 'No index')"`
- [ ] `python -c "from src.agent import RAGAgent; a=RAGAgent(); print(a.query('测试'))"`
- [ ] `python server.py` 启动无报错
- [ ] `python main.py` 启动无报错
