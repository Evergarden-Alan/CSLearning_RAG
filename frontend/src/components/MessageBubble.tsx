import { useState } from 'react'
import { User, Bot, ChevronDown, ChevronUp, FileText } from 'lucide-react'
import ReactMarkdown from 'react-markdown'
import remarkMath from 'remark-math'
import rehypeKatex from 'rehype-katex'
import { Prism as SyntaxHighlighter } from 'react-syntax-highlighter'
import { oneDark } from 'react-syntax-highlighter/dist/esm/styles/prism'
import type { Message } from '../types'

interface Props {
  message: Message
}

export default function MessageBubble({ message }: Props) {
  const isUser = message.role === 'user'
  const [sourcesOpen, setSourcesOpen] = useState(false)

  return (
    <div className={`flex gap-3 ${isUser ? 'flex-row-reverse' : ''}`}>
      {/* Avatar */}
      <div
        className={`flex h-8 w-8 shrink-0 items-center justify-center rounded-full ${
          isUser ? 'bg-blue-600' : 'bg-gray-700'
        }`}
      >
        {isUser ? (
          <User className="h-4 w-4 text-white" />
        ) : (
          <Bot className="h-4 w-4 text-white" />
        )}
      </div>

      {/* Bubble */}
      <div
        className={`max-w-[80%] rounded-2xl px-4 py-3 ${
          isUser
            ? 'bg-blue-600 text-white'
            : 'bg-gray-100 text-gray-900'
        }`}
      >
        {isUser ? (
          /* User message: plain text */
          <p className="whitespace-pre-wrap text-sm leading-relaxed">
            {message.content}
          </p>
        ) : (
          /* AI message: rendered Markdown */
          <div className="prose prose-sm max-w-none prose-headings:text-gray-900 prose-p:text-gray-800 prose-code:bg-gray-200 prose-code:px-1 prose-code:rounded prose-pre:bg-transparent prose-pre:p-0">
            {message.content ? (
              <ReactMarkdown
                remarkPlugins={[remarkMath]}
                rehypePlugins={[rehypeKatex]}
                components={{
                  code({ className, children, ...props }) {
                    const match = /language-(\w+)/.exec(className || '')
                    const codeString = String(children).replace(/\n$/, '')
                    const node = props as { style?: Record<string, unknown> }

                    if (match) {
                      // Code block with language → syntax highlight
                      return (
                        <div className="my-3 overflow-hidden rounded-lg border border-gray-300">
                          <div className="flex items-center justify-between bg-gray-700 px-3 py-1.5">
                            <span className="text-xs font-medium text-gray-300 uppercase">
                              {match[1]}
                            </span>
                          </div>
                          <SyntaxHighlighter
                            style={oneDark}
                            language={match[1]}
                            PreTag="div"
                            customStyle={{
                              margin: 0,
                              borderRadius: 0,
                              fontSize: '0.8rem',
                              ...node.style,
                            }}
                          >
                            {codeString}
                          </SyntaxHighlighter>
                        </div>
                      )
                    }

                    // Inline code
                    return (
                      <code className={className} {...props}>
                        {children}
                      </code>
                    )
                  },
                  // Ensure tables render properly
                  table({ children }) {
                    return (
                      <div className="my-3 overflow-x-auto">
                        <table className="min-w-full border-collapse border border-gray-300 text-sm">
                          {children}
                        </table>
                      </div>
                    )
                  },
                  th({ children }) {
                    return (
                      <th className="border border-gray-300 bg-gray-200 px-3 py-1.5 text-left font-semibold">
                        {children}
                      </th>
                    )
                  },
                  td({ children }) {
                    return (
                      <td className="border border-gray-300 px-3 py-1.5">
                        {children}
                      </td>
                    )
                  },
                }}
              >
                {message.content}
              </ReactMarkdown>
            ) : message.isStreaming ? (
              <span className="inline-block h-4 w-1.5 animate-pulse rounded bg-gray-400" />
            ) : null}
          </div>
        )}

        {/* Sources accordion (AI messages only) */}
        {!isUser && message.sources && message.sources.length > 0 && (
          <div className="mt-3 border-t border-gray-200 pt-2">
            <button
              onClick={() => setSourcesOpen(!sourcesOpen)}
              className="flex w-full items-center gap-1.5 text-xs text-gray-500 hover:text-gray-700 transition"
            >
              <FileText className="h-3.5 w-3.5" />
              <span>参考 {message.sources.length} 条资料</span>
              {sourcesOpen ? (
                <ChevronUp className="ml-auto h-3.5 w-3.5" />
              ) : (
                <ChevronDown className="ml-auto h-3.5 w-3.5" />
              )}
            </button>

            {sourcesOpen && (
              <div className="mt-2 space-y-1.5">
                {message.sources.map((s, i) => {
                  const fileName =
                    (s.metadata?.file_name as string) || '未知来源'
                  return (
                    <div
                      key={i}
                      className="rounded-lg bg-white/60 px-3 py-2 text-xs"
                    >
                      <div className="flex items-center justify-between">
                        <span className="font-medium text-gray-700 truncate max-w-[70%]">
                          {fileName}
                        </span>
                        <span className="text-gray-400 tabular-nums">
                          相似度: {(s.score * 100).toFixed(1)}%
                        </span>
                      </div>
                      <p className="mt-1 text-gray-500 line-clamp-2">
                        {s.text.slice(0, 200)}
                      </p>
                    </div>
                  )
                })}
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  )
}
