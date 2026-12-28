/** 第六阶段 M9b 跨会话对比接口：与后端 app/schemas/comparison.py 一一对应。 */
import request from './request'

import type { EvaluationItemRead, Recommendation } from './evaluation'

export type ComparisonFormat = 'markdown' | 'json'

export interface ComparisonSessionRead {
  session_id: number
  title: string
  status: string
  position_name: string
  category_l1: string
  resume_title: string
  overall_score: number
  recommendation: Recommendation
  summary: string
  strengths: string[]
  risks: string[]
  created_at: string
  ended_at: string | null
  items: EvaluationItemRead[]
}

export interface DimensionTrendRead {
  dimension: string
  scores: (number | null)[]
  delta: number | null
}

export interface CandidateComparisonRead {
  candidate_key: string
  candidate_name: string
  candidate_email: string
  weak_match: boolean
  session_count: number
  sessions: ComparisonSessionRead[]
  dimensions: DimensionTrendRead[]
  score_trend: number[]
  recommendation_trend: Recommendation[]
}

const BASE = '/v1/candidates'

export const comparisonApi = {
  get: (candidateKey: string) =>
    request
      .get<CandidateComparisonRead>(`${BASE}/${candidateKey}/comparison`)
      .then((res) => res.data),
  exportReport: async (candidateKey: string, format: ComparisonFormat) => {
    const res = await request.get<Blob>(`${BASE}/${candidateKey}/comparison/export`, {
      params: { format },
      responseType: 'blob',
    })
    const url = URL.createObjectURL(res.data)
    const link = document.createElement('a')
    link.href = url
    link.download = `candidate-comparison-${candidateKey.slice(0, 12)}.${format === 'json' ? 'json' : 'md'}`
    link.click()
    URL.revokeObjectURL(url)
  },
}
