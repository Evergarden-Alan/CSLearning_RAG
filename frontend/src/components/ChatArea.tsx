import { useEffect, useRef } from 'react'
import { MessageSquare } from 'lucide-react'
import type { Message } from '../types'
import MessageBubble from './MessageBubble'

interface Props {
  messages: Message[]
}

export default function ChatArea({ messages }: Props) {
  const bottomRef = useRef<HTMLDivElement>(null)

  // Auto-scroll to bottom when messages change
  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages])

  return (
    <main className="flex-1 overflow-y-auto bg-gray-50 px-4 py-6">
      {messages.length === 0 ? (
        /* Empty state */
        <div className="flex h-full flex-col items-center justify-center text-gray-400">
          <MessageSquare className="mb-3 h-12 w-12" />
          <p className="text-lg font-medium">开始提问</p>
          <p className="text-sm">输入你的学术问题，AI 助教将基于教材资料为你解答</p>
        </div>
      ) : (
        /* Message list */
        <div className="mx-auto flex max-w-3xl flex-col gap-4">
          {messages.map((msg) => (
            <MessageBubble key={msg.id} message={msg} />
          ))}
          <div ref={bottomRef} />
        </div>
      )}
    </main>
  )
}
