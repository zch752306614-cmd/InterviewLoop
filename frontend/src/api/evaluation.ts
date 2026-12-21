/** 第五阶段 M7a 接口：已完成会话的评估报告。 */
import request from './request'

export type Recommendation = 'strong_hire' | 'hire' | 'hold' | 'no_hire'

export interface EvaluationItemRead {
  id: number
  evaluation_id: number
  seq: number
  dimension: string
  score: number
  evidence: string
  comment: string
}

export interface EvaluationRead {
  id: number
  session_id: number
  resume_id: number
  catalog_id: number
  prompt_code: string
  provider: string
  model: string
  latency_ms: number
  overall_score: number
  recommendation: Recommendation
  summary: string
  strengths: string[]
  risks: string[]
  status: string
  created_at: string
  items: EvaluationItemRead[]
}

export const evaluationApi = {
  get: (sessionId: number) =>
    request
      .get<EvaluationRead>(`/v1/interview-sessions/${sessionId}/evaluation`)
      .then((res) => res.data),
  generate: (sessionId: number) =>
    request
      .post<EvaluationRead>(`/v1/interview-sessions/${sessionId}/evaluation`)
      .then((res) => res.data),
}
