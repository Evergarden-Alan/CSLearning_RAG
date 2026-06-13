export interface Source {
  text: string
  score: number
  metadata: Record<string, unknown>
}

export interface Message {
  id: string
  role: 'user' | 'assistant'
  content: string
  sources?: Source[]
  isStreaming?: boolean
}

export interface HealthStatus {
  status: string
  index_loaded: boolean
  model: string
}
