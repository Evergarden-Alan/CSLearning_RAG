import type { Source } from './types'

export interface SSEEvent {
  event: string
  data: string
}

/**
 * Parse a Server-Sent Events stream from a ReadableStream.
 * Yields parsed { event, data } objects.
 */
export async function* parseSSEStream(
  reader: ReadableStreamDefaultReader<Uint8Array>,
): AsyncGenerator<SSEEvent> {
  const decoder = new TextDecoder()
  let buffer = ''

  while (true) {
    const { done, value } = await reader.read()
    if (done) break

    buffer += decoder.decode(value, { stream: true })

    // SSE events are separated by double newlines
    const parts = buffer.split('\n\n')
    // Keep the last incomplete chunk in buffer
    buffer = parts.pop() || ''

    for (const part of parts) {
      if (!part.trim()) continue

      let eventName = 'message'
      let data = ''

      for (const line of part.split('\n')) {
        if (line.startsWith('event: ')) {
          eventName = line.slice(7).trim()
        } else if (line.startsWith('data: ')) {
          data += line.slice(6)
        }
      }

      if (data) {
        yield { event: eventName, data }
      }
    }
  }

  // Process remaining buffer
  if (buffer.trim()) {
    let eventName = 'message'
    let data = ''
    for (const line of buffer.split('\n')) {
      if (line.startsWith('event: ')) {
        eventName = line.slice(7).trim()
      } else if (line.startsWith('data: ')) {
        data += line.slice(6)
      }
    }
    if (data) {
      yield { event: eventName, data }
    }
  }
}

/**
 * Send a chat request via POST + SSE streaming.
 *
 * Calls onToken for each text chunk, onSources for retrieval results,
 * and returns the full answer text when the stream completes.
 */
export async function streamChat(
  question: string,
  useHistory: boolean,
  model: string,
  callbacks: {
    onToken: (token: string) => void
    onSources: (sources: Source[]) => void
    onError: (error: string) => void
  },
): Promise<string> {
  const response = await fetch('/api/chat/stream', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ question, use_history: useHistory, model }),
  })

  if (!response.ok) {
    throw new Error(`HTTP ${response.status}: ${response.statusText}`)
  }

  if (!response.body) {
    throw new Error('Response body is null — SSE not supported')
  }

  const reader = response.body.getReader()
  let fullText = ''

  try {
    for await (const sse of parseSSEStream(reader)) {
      switch (sse.event) {
        case 'sources':
          try {
            const sources: Source[] = JSON.parse(sse.data)
            callbacks.onSources(sources)
          } catch {
            // ignore malformed sources
          }
          break

        case 'token':
          fullText += sse.data
          callbacks.onToken(sse.data)
          break

        case 'error':
          try {
            const err = JSON.parse(sse.data)
            callbacks.onError(err.message || sse.data)
          } catch {
            callbacks.onError(sse.data)
          }
          break

        case 'done':
          // Stream complete
          break

        default:
          // ignore unknown events
          break
      }
    }
  } finally {
    reader.releaseLock()
  }

  return fullText
}
