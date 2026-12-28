/** 第五阶段 M6 接口：动态提问、智能追问与上下文观测。 */
import request from './request'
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
