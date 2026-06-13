"""
RAG Agent module: combines the retriever with DeepSeek LLM via OpenAI-compatible API.

Supports:
- deepseek-v4-flash — fast, cost-effective (default)
- deepseek-v4-pro   — more capable, supports reasoning_effort + thinking
- deepseek-chat     — deprecated after 2026/07/24
- deepseek-reasoner — deprecated after 2026/07/24
"""

from typing import List, Optional, Generator

from openai import OpenAI

from src.core.config import (
    DEEPSEEK_API_KEY,
    DEEPSEEK_BASE_URL,
    DEEPSEEK_CHAT_MODEL,
    DEEPSEEK_PRO_MODEL,
    DEEPSEEK_REASONER_MODEL,
    REASONING_EFFORT,
    THINKING_ENABLED,
    LLM_TEMPERATURE,
    LLM_MAX_TOKENS,
    LLM_TIMEOUT,
    SYSTEM_PROMPT,
    RETRIEVAL_TOP_K,
)

from src.engine.retriever import (
    load_existing_index,
    create_retriever,
    retrieve,
    VectorIndexRetriever,
    VectorStoreIndex,
)


# ── LLM Client ──────────────────────────────────────────────────────────────

def create_llm_client() -> OpenAI:
    """
    Create an OpenAI-compatible client pointed at DeepSeek API.
    """
    if not DEEPSEEK_API_KEY:
        raise ValueError(
            "DEEPSEEK_API_KEY is not set. "
            "Copy .env.template to .env and fill in your API key."
        )

    return OpenAI(
        api_key=DEEPSEEK_API_KEY,
        base_url=DEEPSEEK_BASE_URL,
        timeout=LLM_TIMEOUT,
    )


# ── Context Builder ─────────────────────────────────────────────────────────

def build_context_from_results(results: List[dict]) -> str:
    """
    Format retrieval results into a structured context block for the LLM.
    """
    if not results:
        return "（未找到相关上下文资料）"

    parts: List[str] = []
    for i, r in enumerate(results):
        source = r.get("metadata", {}).get("file_name", "未知来源")
        score = r.get("score", 0.0)
        text = r.get("text", "")

        parts.append(
            f"【资料 {i+1}】来源: {source} | 相关度: {score:.2f}\n"
            f"{text}\n"
        )

    return "\n".join(parts)


def build_messages(
    query: str,
    context: str,
    chat_history: Optional[List[dict]] = None,
) -> List[dict]:
    """
    Build the message list for the chat completion API.

    Args:
        query: User's question.
        context: Retrieved context text.
        chat_history: Previous conversation turns (OpenAI format).

    Returns:
        List of message dicts ready for the API.
    """
    messages: List[dict] = [
        {"role": "system", "content": SYSTEM_PROMPT},
    ]

    if chat_history:
        messages.extend(chat_history)

    user_message = f"""## 检索到的参考资料

{context}

## 用户问题

{query}

请基于上述参考资料回答用户问题。如果参考资料不足以回答，请明确说明。"""

    messages.append({"role": "user", "content": user_message})
    return messages


# ── RAG Agent ───────────────────────────────────────────────────────────────

class RAGAgent:
    """
    RAG Agent that wraps retriever + DeepSeek LLM into a single pipeline.

    Usage:
        agent = RAGAgent()
        answer = agent.query("红黑树的插入伪代码是什么？")
        print(answer)

        # For v4-pro with thinking enabled:
        agent = RAGAgent(model="deepseek-v4-pro", reasoning_effort="high", thinking=True)
    """

    def __init__(
        self,
        model: str = DEEPSEEK_CHAT_MODEL,
        top_k: int = RETRIEVAL_TOP_K,
        temperature: float = LLM_TEMPERATURE,
        max_tokens: int = LLM_MAX_TOKENS,
        reasoning_effort: str = REASONING_EFFORT,
        thinking: bool = THINKING_ENABLED,
    ):
        """
        Initialize the RAG agent.

        Args:
            model: DeepSeek model name (deepseek-v4-flash, deepseek-v4-pro, etc.).
            top_k: Number of retrieval results.
            temperature: LLM generation temperature.
            max_tokens: Maximum tokens in the response.
            reasoning_effort: "low" | "medium" | "high" (v4-pro only).
            thinking: Enable chain-of-thought thinking (v4-pro only).
        """
        self.model = model
        self.top_k = top_k
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.reasoning_effort = reasoning_effort
        self.thinking = thinking

        # Lazy initialization
        self._client: Optional[OpenAI] = None
        self._index: Optional[VectorStoreIndex] = None
        self._retriever: Optional[VectorIndexRetriever] = None
        self._chat_history: List[dict] = []

    @property
    def client(self) -> OpenAI:
        if self._client is None:
            self._client = create_llm_client()
        return self._client

    def _ensure_index_loaded(self):
        """Load the vector index if not already loaded."""
        if self._index is None:
            self._index = load_existing_index()
            if self._index is None:
                raise RuntimeError(
                    "No vector index found. Please build the index first "
                    "by running the ingestion + chunking + indexing pipeline."
                )
            self._retriever = create_retriever(self._index, top_k=self.top_k)

    def _build_completion_kwargs(self, messages: List[dict], stream: bool = False) -> dict:
        """Build kwargs for the chat completion API, including DeepSeek extended params."""
        kwargs: dict = {
            "model": self.model,
            "messages": messages,
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
            "stream": stream,
        }

        # DeepSeek v4-pro extended parameters
        if self.model == DEEPSEEK_PRO_MODEL:
            kwargs["reasoning_effort"] = self.reasoning_effort
            if self.thinking:
                kwargs["extra_body"] = {"thinking": {"type": "enabled"}}

        return kwargs

    def query(self, question: str, use_history: bool = True) -> str:
        """
        Execute the full RAG pipeline for a single question.

        Args:
            question: The user's question.
            use_history: Whether to include chat history (multi-turn).

        Returns:
            The LLM's answer as a string.
        """
        self._ensure_index_loaded()

        # Step 1: Retrieve relevant context
        results = retrieve(self._retriever, question)  # type: ignore[arg-type]

        # Step 2: Build prompt with context
        context = build_context_from_results(results)
        history = self._chat_history if use_history else None
        messages = build_messages(question, context, chat_history=history)

        # Step 3: Call DeepSeek
        kwargs = self._build_completion_kwargs(messages, stream=False)
        response = self.client.chat.completions.create(**kwargs)

        answer = response.choices[0].message.content or ""

        # Step 4: Update chat history
        if use_history:
            self._chat_history.append({"role": "user", "content": question})
            self._chat_history.append({"role": "assistant", "content": answer})

        return answer

    def query_stream(self, question: str, use_history: bool = True) -> Generator[str, None, None]:
        """
        Stream the RAG response token by token.

        Args:
            question: The user's question.
            use_history: Whether to include chat history.

        Yields:
            Token strings as they arrive from the LLM.
        """
        self._ensure_index_loaded()

        results = retrieve(self._retriever, question)  # type: ignore[arg-type]
        context = build_context_from_results(results)
        history = self._chat_history if use_history else None
        messages = build_messages(question, context, chat_history=history)

        kwargs = self._build_completion_kwargs(messages, stream=True)
        stream = self.client.chat.completions.create(**kwargs)

        full_answer: List[str] = []
        for chunk in stream:
            delta = chunk.choices[0].delta
            if delta.content:
                full_answer.append(delta.content)
                yield delta.content

        # Update chat history after streaming completes
        if use_history:
            answer = "".join(full_answer)
            self._chat_history.append({"role": "user", "content": question})
            self._chat_history.append({"role": "assistant", "content": answer})

    def clear_history(self):
        """Reset the conversation history (for multi-turn)."""
        self._chat_history = []

    def get_retrieval_context(self, question: str) -> List[dict]:
        """
        Retrieve context for a question WITHOUT calling the LLM.
        Useful for debugging retrieval quality.
        """
        self._ensure_index_loaded()
        return retrieve(self._retriever, question)  # type: ignore[arg-type]

    @classmethod
    def with_reasoner(cls, **kwargs) -> "RAGAgent":
        """Factory method: create an agent using the DeepSeek R1 reasoner model."""
        return cls(model=DEEPSEEK_REASONER_MODEL, **kwargs)
