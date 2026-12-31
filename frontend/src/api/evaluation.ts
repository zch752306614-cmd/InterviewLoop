/** 第五阶段 M7a 评估接口 + 第六阶段 M9a 完整报告与导出。 */
import request from './request'

export type Recommendation = 'strong_hire' | 'hire' | 'hold' | 'no_hire'
export type ReportFormat = 'markdown' | 'json'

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

export interface ReportRoundRead {
  round_no: number
  question: string
  answer: string
  decision: string | null
  question_type: string | null
  followup_depth: number
  reason: string
  answer_assessment: string
  provider: string
  latency_ms: number
}

export interface ReferenceQuestionRead {
  question_id: number
  question_text: string
  category: string
  difficulty: string
  score: number
}

export interface EvaluationReportRead {
  session_id: number
  candidate_key: string | null
  title: string
  status: string
  created_at: string
  ended_at: string | null
  position_name: string
  category_l1: string
  category_l2: string
  capability_domain: string[]
  resume_title: string
  evaluation: EvaluationRead
  rounds: ReportRoundRead[]
  reference_questions: ReferenceQuestionRead[]
  reference_degraded: boolean
  reference_reranked: boolean
}

export interface CandidateEvaluationItemRead {
  seq: number
  dimension: string
  score: number
  evidence: string
  comment: string
}

export interface CandidateEvaluationRead {
  overall_score: number
  summary: string
  strengths: string[]
  risks: string[]
  items: CandidateEvaluationItemRead[]
}

export interface CandidateReportRoundRead {
  round_no: number
  question: string
  answer: string
  answer_assessment: string
}

/** 候选人端裁剪视图：不含推荐等级、决策依据、模型元数据与参考题命中。 */
export interface CandidateReportRead {
  session_id: number
  title: string
  status: string
  created_at: string
  ended_at: string | null
  position_name: string
  category_l1: string
  category_l2: string
  capability_domain: string[]
  resume_title: string
  evaluation: CandidateEvaluationRead
  rounds: CandidateReportRoundRead[]
}

async function downloadReport(sessionId: number, format: ReportFormat, prefix: string) {
  const res = await request.get<Blob>(`/v1/interview-sessions/${sessionId}/evaluation/export`, {
    params: { format },
    responseType: 'blob',
  })
  const url = URL.createObjectURL(res.data)
  const link = document.createElement('a')
  link.href = url
  link.download = `${prefix}-${sessionId}.${format === 'json' ? 'json' : 'md'}`
  link.click()
  URL.revokeObjectURL(url)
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
  report: (sessionId: number) =>
    request
      .get<EvaluationReportRead>(`/v1/interview-sessions/${sessionId}/evaluation/report`)
      .then((res) => res.data),
  candidateReport: (sessionId: number) =>
    request
      .get<CandidateReportRead>(`/v1/interview-sessions/${sessionId}/evaluation/report`)
      .then((res) => res.data),
  exportReport: (sessionId: number, format: ReportFormat) =>
    downloadReport(sessionId, format, 'interview-report'),
  exportCandidateReport: (sessionId: number, format: ReportFormat) =>
    downloadReport(sessionId, format, 'interview-feedback'),
}
