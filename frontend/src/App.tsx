import { useState, useCallback } from 'react'
import Header from './components/Header'
import ChatArea from './components/ChatArea'
import InputArea from './components/InputArea'
import { streamChat } from './api'
import type { Message, Source } from './types'

let _msgId = 0
function nextId() {
  return `msg-${++_msgId}`
}

function App() {
  const [messages, setMessages] = useState<Message[]>([])
  const [sending, setSending] = useState(false)

  const handleSend = useCallback(async (text: string) => {
    // 1. Add user message
    const userMsg: Message = { id: nextId(), role: 'user', content: text }
    setMessages((prev) => [...prev, userMsg])

    // 2. Add placeholder AI message (will be filled by stream)
    const aiId = nextId()
    const aiMsg: Message = {
      id: aiId,
      role: 'assistant',
      content: '',
      isStreaming: true,
    }
    setMessages((prev) => [...prev, aiMsg])
    setSending(true)

    // 3. Stream the response
    let sources: Source[] = []

    try {
      await streamChat(text, true, 'chat', {
        onToken(token) {
          setMessages((prev) =>
            prev.map((m) =>
              m.id === aiId
                ? { ...m, content: m.content + token }
                : m,
            ),
          )
        },
        onSources(s) {
          sources = s
          setMessages((prev) =>
            prev.map((m) =>
              m.id === aiId ? { ...m, sources: s } : m,
            ),
          )
        },
        onError(err) {
          setMessages((prev) =>
            prev.map((m) =>
              m.id === aiId
                ? { ...m, content: m.content + `\n\n⚠️ ${err}`, isStreaming: false }
                : m,
            ),
          )
        },
      })
    } catch (err: unknown) {
      const message = err instanceof Error ? err.message : String(err)
      setMessages((prev) =>
        prev.map((m) =>
          m.id === aiId
            ? { ...m, content: `❌ 请求失败: ${message}`, isStreaming: false }
            : m,
        ),
      )
    } finally {
      setMessages((prev) =>
        prev.map((m) =>
          m.id === aiId ? { ...m, isStreaming: false } : m,
        ),
      )
      setSending(false)
    }
  }, [])

  return (
    <div className="flex h-screen flex-col bg-white">
      <Header />
      <ChatArea messages={messages} />
      <InputArea onSend={handleSend} disabled={sending} />
    </div>
  )
}

export default App
