import { useEffect, useState } from 'react'
import { BookOpen, Database, Cpu } from 'lucide-react'
import type { HealthStatus } from '../types'

export default function Header() {
  const [health, setHealth] = useState<HealthStatus | null>(null)
  const [error, setError] = useState(false)

  useEffect(() => {
    fetch('/api/health')
      .then((res) => res.json())
      .then((data) => {
        setHealth(data)
        setError(false)
      })
      .catch(() => setError(true))
  }, [])

  return (
    <header className="flex items-center justify-between border-b border-gray-200 bg-white px-6 py-3 shadow-sm">
      {/* Left: brand */}
      <div className="flex items-center gap-3">
        <BookOpen className="h-6 w-6 text-blue-600" />
        <div>
          <h1 className="text-lg font-semibold text-gray-900">学术 RAG Agent</h1>
          <p className="text-xs text-gray-500">Academic Textbook & PPT Q&A</p>
        </div>
      </div>

      {/* Right: status indicators */}
      <div className="flex items-center gap-4 text-sm">
        {/* Index status */}
        <div className="flex items-center gap-1.5">
          <Database className={`h-4 w-4 ${health?.index_loaded ? 'text-green-500' : error ? 'text-red-400' : 'text-gray-300'}`} />
          <span className="text-gray-600">
            {health
              ? health.index_loaded
                ? '向量库已加载'
                : '向量库未构建'
              : '检测中...'}
          </span>
        </div>

        {/* Model */}
        <div className="flex items-center gap-1.5">
          <Cpu className={`h-4 w-4 ${health ? 'text-blue-500' : 'text-gray-300'}`} />
          <span className="text-gray-600">
            {health ? health.model : '...'}
          </span>
        </div>
      </div>
    </header>
  )
}
