/** 面试体验的纯工具：UTC 时间解析、时长格式化与草稿本地持久化。 */

export interface DraftSnapshot {
  content: string
  savedAt: number
}

/** 后端以 naive UTC 存储并序列化时间，无时区后缀时必须按 UTC 解析。 */
export function parseUtcTimestamp(value: string | null | undefined): number | null {
  if (!value) return null
  const normalized = /[zZ]$|[+-]\d{2}:\d{2}$/.test(value) ? value : `${value}Z`
  const parsed = Date.parse(normalized)
  return Number.isNaN(parsed) ? null : parsed
}

export function formatDuration(totalSeconds: number): string {
  const seconds = Math.max(0, Math.floor(totalSeconds))
  const hours = Math.floor(seconds / 3600)
  const minutes = Math.floor((seconds % 3600) / 60)
  const rest = seconds % 60
  const pad = (value: number) => String(value).padStart(2, '0')
  return hours > 0 ? `${pad(hours)}:${pad(minutes)}:${pad(rest)}` : `${pad(minutes)}:${pad(rest)}`
}

export function formatClockTime(timestamp: number): string {
  return new Date(timestamp).toLocaleTimeString('zh-CN', {
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
    hour12: false,
  })
}

export function draftStorageKey(userId: number, sessionId: number): string {
  return `il_draft:${userId}:${sessionId}`
}

export function readDraft(key: string): DraftSnapshot | null {
  try {
    const raw = localStorage.getItem(key)
    if (!raw) return null
    const parsed: unknown = JSON.parse(raw)
    if (
      typeof parsed === 'object' &&
      parsed !== null &&
      'content' in parsed &&
      'savedAt' in parsed &&
      typeof parsed.content === 'string' &&
      typeof parsed.savedAt === 'number'
    ) {
      return { content: parsed.content, savedAt: parsed.savedAt }
    }
    return null
  } catch {
    return null
  }
}

export function writeDraft(key: string, content: string): number {
  const savedAt = Date.now()
  try {
    if (content) {
      localStorage.setItem(key, JSON.stringify({ content, savedAt } satisfies DraftSnapshot))
    } else {
      localStorage.removeItem(key)
    }
  } catch {
    // 隐私模式或存储配额不足时降级为仅内存草稿，不阻断面试。
  }
  return savedAt
}

export function clearDraft(key: string): void {
  try {
    localStorage.removeItem(key)
  } catch {
    // 同上，清理失败不影响提交流程。
  }
}
