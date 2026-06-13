# 🎓 学术 RAG Agent

基于 RAG（检索增强生成）的学术教材与 PPT 智能问答系统。面向考研 826 计算机专业课，支持伪代码、LaTeX 公式、表格等学术内容的精准检索与解答。

## 技术栈

| 组件 | 选型 |
|------|------|
| 文档解析 | Docling（PDF → Markdown，保留公式/表格）+ RapidOCR |
| 文本框架 | LlamaIndex（切块、索引、检索） |
| Embedding | BAAI/bge-m3（本地运行，1024 维） |
| 向量库 | ChromaDB（本地持久化） |
| LLM | DeepSeek V4（OpenAI 兼容 API） |

## 项目结构

```
RAG_AGENT/
├── config.py              # 集中配置
├── server.py              # FastAPI 后端（Web 接口）
├── main.py                # CLI 交互界面
├── rebuild.py             # 索引重建脚本
├── src/
│   ├── ingestion.py       # 文档解析（PDF/Markdown → 文本）
│   ├── chunking_and_embed.py  # 特化切块 + Embedding
│   ├── retriever.py       # ChromaDB 向量库 + 检索
│   └── agent.py           # RAG Agent（检索 + LLM 生成）
├── data/
│   ├── raw/               # 📚 原始文档（PDF/Markdown）
│   └── vector_store/      # ChromaDB 持久化数据
├── bge-m3/                # 本地 Embedding 模型
├── .env                   # API Key（不入 git）
└── requirements.txt       # Python 依赖
```

## 快速开始

### 1. 环境准备

```bash
conda activate rag-agent
pip install -r requirements.txt
```

### 2. 配置 API Key

```bash
cp .env.template .env
# 编辑 .env，填入 DeepSeek API Key
```

### 3. 下载 Embedding 模型（如未下载）

```bash
hf download BAAI/bge-m3 --local-dir ./bge-m3
```

### 4. 放入文档

将 PDF/Markdown 教材、PPT 等放入 `data/raw/`，支持子目录递归扫描。

### 5. 重建索引

```bash
python rebuild.py
```

### 6. 启动

**CLI 模式：**
```bash
python main.py
```

**Web 模式：**
```bash
python server.py          # 后端 API (localhost:8000)
# 前端待 React 项目部署后可用
```

## 核心特性

### 防断裂切分
Markdown 代码块（\`\`\`）和 LaTeX 公式块（$$）在切块时不会被截断，保证伪代码和数学公式的完整性。

### 大区块策略
`chunk_size=3000` tokens，利用 DeepSeek 低成本长上下文缓存，每个块包含更多上下文。

### PPT 元数据级联
检测 Markdown 中的 `---` 分页符，自动将所属幻灯片标题作为元数据附加到每个块中。

## 配置说明

编辑 `config.py` 可调整：

- `CHUNK_SIZE` / `CHUNK_OVERLAP` — 切块参数
- `RETRIEVAL_TOP_K` — 检索返回数量
- `LLM_TEMPERATURE` / `LLM_MAX_TOKENS` — 生成参数
- `SYSTEM_PROMPT` — AI 助教行为指令
