/** 第五阶段 M6 接口：动态提问、智能追问与上下文观测。 */
import request, { TOKEN_KEY } from './request'
import type { MessageRead } from './session'

export type TurnType = 'main' | 'followup' | 'finish'

export interface TurnResponse {
  session_id: number
  round_no: number
  question_type: TurnType
  decision: TurnType
  question: string
  reason: string
  answer_assessment: string
  current_item_id: number | null
  current_dimension: string
  followup_depth: number
  done_count: number
  question_count: number
  finished: boolean
  prompt_code: string
  provider: string
  model: string
  latency_ms: number
  message: MessageRead | null
}

export interface ContextRead {
  session_id: number
  position_name: string
  current_item_id: number | null
  current_dimension: string
  question_count: number
  done_count: number
  history_count: number
  history_total: number
  followup_depth: number
  max_followup_depth: number
  plan_progress: string
}

export interface InterviewTurnRead {
  id: number
  session_id: number
  message_id: number | null
  plan_item_id: number | null
  round_no: number
  question_type: TurnType
  decision: TurnType
  followup_depth: number
  reason: string
  answer_assessment: string
  prompt_code: string
  provider: string
  model: string
  latency_ms: number
  created_at: string
}

/** 出题与追问会经过 RAG + LLM 决策链，独立于默认 10s 超时避免误判断线。 */
export const AGENT_REQUEST_TIMEOUT_MS = 90000

export const agentApi = {
  start: (sessionId: number) =>
    request
      .post<TurnResponse>(
        `/v1/interview-sessions/${sessionId}/turns/start`,
        undefined,
        { timeout: AGENT_REQUEST_TIMEOUT_MS },
      )
      .then((res) => res.data),
  answer: (sessionId: number, content: string) =>
    request
      .post<TurnResponse>(`/v1/interview-sessions/${sessionId}/turns/answer`, { content }, {
        timeout: AGENT_REQUEST_TIMEOUT_MS,
      })
      .then((res) => res.data),
  context: (sessionId: number) =>
    request.get<ContextRead>(`/v1/interview-sessions/${sessionId}/context`).then((res) => res.data),
  cachedContext: (sessionId: number) =>
    request
      .get<{ session_id: number; db_context: ContextRead; cached_context: ContextRead | null }>(
        `/v1/interview-sessions/${sessionId}/cached-context`,
      )
      .then((res) => res.data),
  turns: (sessionId: number) =>
    request
      .get<InterviewTurnRead[]>(`/v1/interview-sessions/${sessionId}/turns`)
      .then((res) => res.data),
}

export interface TurnStreamPayload {
  action: 'start' | 'answer'
  content?: string
}

function parseSseBlock(block: string, onDelta: (text: string) => void): TurnResponse | undefined {
  let event = ''
  let data = ''
  for (const line of block.split('\n')) {
    if (line.startsWith('event: ')) event = line.slice(7)
    else if (line.startsWith('data: ')) data = line.slice(6)
  }
  if (!event || !data) return undefined
  const parsed: unknown = JSON.parse(data)
  if (event === 'delta') {
    const payload = parsed as { text?: unknown }
    if (typeof payload.text === 'string') onDelta(payload.text)
    return undefined
  }
  if (event === 'done') return parsed as TurnResponse
  if (event === 'error') {
    const payload = parsed as { message?: unknown }
    throw new Error(typeof payload.message === 'string' ? payload.message : '流式出题失败')
  }
  return undefined
}

/** SSE 出题：JWT Bearer 与回答体需走 POST + fetch 流解析，原生 EventSource 不支持。 */
export async function streamTurn(
  sessionId: number,
  payload: TurnStreamPayload,
  onDelta: (text: string) => void,
): Promise<TurnResponse> {
  const baseURL = request.defaults.baseURL ?? '/api'
  const token = localStorage.getItem(TOKEN_KEY)
  const response = await fetch(`${baseURL}/v1/interview-sessions/${sessionId}/turns/stream`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: JSON.stringify(payload),
  })
  if (!response.ok || !response.body) {
    const detail = await response.json().catch(() => null)
    if (response.status === 401) localStorage.removeItem(TOKEN_KEY)
    throw new Error(detail?.detail ?? `请求失败 ${response.status}`)
  }

  const reader = response.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  while (true) {
    const { done, value } = await reader.read()
    if (done) break
    buffer += decoder.decode(value, { stream: true })
    const blocks = buffer.split('\n\n')
    buffer = blocks.pop() ?? ''
    for (const block of blocks) {
      const result = parseSseBlock(block, onDelta)
      if (result) {
        await reader.cancel()
        return result
      }
    }
  }
  const tail = parseSseBlock(buffer, onDelta)
  if (tail) return tail
  throw new Error('流式响应意外中断，请重新同步或重试')
}
