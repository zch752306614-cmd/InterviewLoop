/** 第五阶段 M7b 接口：RAG 题库参考题预览。 */
import request from './request'

export interface ReferenceQuestion {
  question_id: number
  question_text: string
  category: string
  difficulty: string
  score: number
}

export interface ReferencePreview {
  session_id: number
  degraded: boolean
  reranked: boolean
  questions: ReferenceQuestion[]
}

export const ragApi = {
  preview: (sessionId: number) =>
    request
      .get<ReferencePreview>(`/v1/interview-sessions/${sessionId}/reference-questions`)
      .then((res) => res.data),
}
