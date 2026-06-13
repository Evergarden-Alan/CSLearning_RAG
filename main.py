#!/usr/bin/env python3
"""
RAG Agent — Interactive CLI
Academic textbook and PPT Q&A system powered by local embeddings + DeepSeek LLM.

Usage:
    python main.py
    python main.py --model deepseek-reasoner
    python main.py --rebuild  # Re-index all documents before starting
"""

import argparse
import sys
from pathlib import Path

# Ensure project root is on the path
sys.path.insert(0, str(Path(__file__).parent))

from rich.console import Console
from rich.markdown import Markdown
from rich.panel import Panel
from rich.table import Table
from rich.prompt import Prompt
from rich import print as rprint

from src.core.config import (
    RAW_DATA_DIR,
    VECTOR_STORE_TYPE,
    DEEPSEEK_CHAT_MODEL,
    DEEPSEEK_REASONER_MODEL,
)


console = Console()


# ── Banner ──────────────────────────────────────────────────────────────────

BANNER = r"""
  ╔══════════════════════════════════════════╗
  ║   🎓 学术 RAG Agent                      ║
  ║   Academic Textbook & PPT Q&A System     ║
  ╚══════════════════════════════════════════╝
"""

COMMANDS_HELP = """
可用命令:
  /help      - 显示此帮助信息
  /sources   - 显示最近一次检索到的资料来源
  /rebuild   - 重新索引所有文档
  /model     - 切换模型 (chat/reasoner)
  /clear     - 清除对话历史
  /exit      - 退出程序
"""


# ── Main REPL ───────────────────────────────────────────────────────────────

def rebuild_index():
    """Full pipeline: ingest → chunk → embed → index."""
    import shutil
    from src.core.config import VECTOR_STORE_DIR
    from src.pipeline.ingestion import ingest_all_parallel
    from src.pipeline.chunking import chunk_documents

    console.print("\n[bold yellow]🔄 开始重建索引...[/]\n")

    # Clean old index
    if VECTOR_STORE_DIR.exists():
        shutil.rmtree(VECTOR_STORE_DIR)
        console.print("[dim]已清理旧索引[/]")

    # Ingest
    console.print("[dim]Step 1/3: 解析文档...[/]")
    ingested = ingest_all_parallel()

    # Chunk
    console.print("[dim]Step 2/3: 切分文档...[/]")
    all_nodes = []
    for pdf in ingested["pdfs"]:
        nodes = chunk_documents([pdf], is_ppt=False)
        all_nodes.extend(nodes)
    for md in ingested["markdowns"]:
        # Auto-detect PPT by checking for slide separators
        is_ppt = "---" in (md.get("content", ""))
        nodes = chunk_documents([md], is_ppt=is_ppt)
        all_nodes.extend(nodes)

    if not all_nodes:
        console.print(f"\n[bold red]⚠ 未在 {RAW_DATA_DIR} 中找到任何文档！[/]")
        console.print(f"请将 PDF 或 Markdown 文件放入 {RAW_DATA_DIR} 后重试。[/]")
        return False

    # Index
    console.print(f"[dim]Step 3/3: 构建向量索引 ({VECTOR_STORE_TYPE})...[/]")
    from src.engine.retriever import build_index
    build_index(all_nodes)

    console.print(f"\n[bold green]✅ 索引构建完成！{len(all_nodes)} 个节点已入库。[/]\n")
    return True


def show_sources(last_results: list):
    """Display the last retrieved sources in a table."""
    if not last_results:
        console.print("[dim]暂无检索结果。请先提问。[/]")
        return

    table = Table(title="🔍 最近检索结果", show_lines=True)
    table.add_column("#", style="dim", width=3)
    table.add_column("相关度", justify="right", style="cyan")
    table.add_column("来源", style="green")
    table.add_column("内容预览", style="white", max_width=80)

    for i, r in enumerate(last_results):
        table.add_row(
            str(i + 1),
            f"{r.get('score', 0):.4f}",
            r.get("metadata", {}).get("file_name", "?"),
            (r.get("text", "") or "")[:200] + "...",
        )

    console.print(table)


def run_cli(model: str, rebuild: bool = False):
    """Main interactive REPL loop."""

    # Imports inside function to avoid slow startup if deps missing
    from src.engine.agent import RAGAgent

    console.print(BANNER, style="bold blue")
    console.print(f"  模型: {model}", style="dim")
    console.print(f"  文档目录: {RAW_DATA_DIR}", style="dim")
    console.print()

    # Rebuild if requested
    if rebuild:
        success = rebuild_index()
        if not success:
            return

    # Initialize agent
    try:
        agent = RAGAgent(model=model)
    except ValueError as e:
        console.print(f"[bold red]配置错误: {e}[/]")
        return
    except RuntimeError as e:
        console.print(f"[bold yellow]注意: {e}[/]")
        console.print("请先使用 /rebuild 构建索引，或放入文档后重试。")
        # Continue — user might rebuild later

    last_results = []
    console.print(COMMANDS_HELP, style="dim")

    # REPL
    while True:
        try:
            user_input = Prompt.ask("\n[bold green]🧑 你[/]")
        except (KeyboardInterrupt, EOFError):
            console.print("\n[dim]再见！[/]")
            break

        user_input = user_input.strip()
        if not user_input:
            continue

        # ── Handle commands ─────────────────────────────────────────
        if user_input.startswith("/"):
            cmd = user_input.lower().split()[0]

            if cmd == "/exit":
                console.print("[dim]再见！[/]")
                break

            elif cmd == "/help":
                console.print(COMMANDS_HELP, style="dim")

            elif cmd == "/sources":
                show_sources(last_results)

            elif cmd == "/clear":
                agent.clear_history()
                console.print("[dim]对话历史已清除。[/]")

            elif cmd == "/model":
                parts = user_input.split()
                if len(parts) > 1 and parts[1] in ("chat", "reasoner"):
                    new_model = DEEPSEEK_CHAT_MODEL if parts[1] == "chat" else DEEPSEEK_REASONER_MODEL
                    agent.model = new_model
                    console.print(f"[dim]已切换至: {new_model}[/]")
                else:
                    current = "chat" if agent.model == DEEPSEEK_CHAT_MODEL else "reasoner"
                    console.print(f"[dim]当前模型: {agent.model}[/]")
                    console.print("[dim]用法: /model chat 或 /model reasoner[/]")

            elif cmd == "/rebuild":
                rebuild_index()
                # Re-init agent with fresh index
                agent._index = None
                agent._retriever = None

            else:
                console.print(f"[dim]未知命令: {cmd}。输入 /help 查看可用命令。[/]")

            continue

        # ── Normal query ────────────────────────────────────────────
        with console.status("[bold cyan]检索中...[/]"):
            try:
                # Retrieve context first (for /sources)
                last_results = agent.get_retrieval_context(user_input)
            except Exception as e:
                console.print(f"[bold red]检索失败: {e}[/]")
                continue

        # Show retrieval summary
        if last_results:
            sources_str = ", ".join([
                f"{r.get('metadata', {}).get('file_name', '?')} ({r.get('score', 0):.2f})"
                for r in last_results[:3]
            ])
            console.print(f"[dim]📚 检索到: {sources_str}[/]")

        # Generate answer
        try:
            with console.status("[bold cyan]DeepSeek 思考中...[/]"):
                answer = agent.query(user_input)
        except Exception as e:
            console.print(f"[bold red]生成回答失败: {e}[/]")
            continue

        # Display answer
        console.print()
        console.print(Panel.fit(
            Markdown(answer),
            title="🤖 助教回答",
            border_style="blue",
        ))


# ── Entry Point ─────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        description="学术 RAG Agent — 基于 RAG 的教材与 PPT 问答系统",
    )
    parser.add_argument(
        "--model", "-m",
        choices=["chat", "reasoner"],
        default="chat",
        help="选择 DeepSeek 模型 (default: chat = deepseek-chat/V3)",
    )
    parser.add_argument(
        "--rebuild", "-r",
        action="store_true",
        help="启动前重新索引所有文档",
    )
    args = parser.parse_args()

    model = DEEPSEEK_CHAT_MODEL if args.model == "chat" else DEEPSEEK_REASONER_MODEL
    run_cli(model=model, rebuild=args.rebuild)


if __name__ == "__main__":
    main()
