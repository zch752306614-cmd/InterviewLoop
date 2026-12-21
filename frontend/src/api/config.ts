/** 岗位、题库、面试模板接口：与后端 app/schemas/config.py 一一对应。 */
import request from './request'

export type Difficulty = 'easy' | 'medium' | 'hard'
export type ResourceStatus = 'active' | 'archived'

export interface PageResult<T> {
  items: T[]
  total: number
  page: number
  page_size: number
}

export interface JobPosition {
  id: number
  code: string
  name: string
  description: string
  tech_stack: string[]
  difficulty: Difficulty
  status: ResourceStatus
  created_by: number
  created_at: string
}

export interface JobPositionPayload {
  code?: string
  name: string
  description?: string
  tech_stack?: string[]
  difficulty?: Difficulty
  status?: ResourceStatus
}

export interface InterviewQuestion {
  id: number
  job_id: number | null
  category: string
  question_text: string
  difficulty: Difficulty
  reference_answer: string
  tags: string[]
  created_by: number
  created_at: string
}

export interface InterviewQuestionPayload {
  job_id?: number | null
  category?: string
  question_text: string
  difficulty?: Difficulty
  reference_answer?: string
  tags?: string[]
}

export interface InterviewTemplate {
  id: number
  name: string
  job_id: number | null
  difficulty: Difficulty
  question_count: number
  duration_minutes: number
  config: Record<string, unknown>
  created_by: number
  created_at: string
}

export interface InterviewTemplatePayload {
  name: string
  job_id?: number | null
  difficulty?: Difficulty
  question_count?: number
  duration_minutes?: number
  config?: Record<string, unknown>
}

const BASE = '/v1'

export const positionApi = {
  list: (page: number, pageSize: number) =>
    request
      .get<PageResult<JobPosition>>(`${BASE}/job-positions`, { params: { page, page_size: pageSize } })
      .then((res) => res.data),
  create: (data: JobPositionPayload) =>
    request.post<JobPosition>(`${BASE}/job-positions`, data).then((res) => res.data),
  update: (id: number, data: JobPositionPayload) =>
    request.patch<JobPosition>(`${BASE}/job-positions/${id}`, data).then((res) => res.data),
  remove: (id: number) => request.delete(`${BASE}/job-positions/${id}`),
}

export const questionApi = {
  list: (page: number, pageSize: number, category?: string) =>
    request
      .get<PageResult<InterviewQuestion>>(`${BASE}/interview-questions`, {
        params: { page, page_size: pageSize, ...(category ? { category } : {}) },
      })
      .then((res) => res.data),
  create: (data: InterviewQuestionPayload) =>
    request.post<InterviewQuestion>(`${BASE}/interview-questions`, data).then((res) => res.data),
  update: (id: number, data: InterviewQuestionPayload) =>
    request.patch<InterviewQuestion>(`${BASE}/interview-questions/${id}`, data).then((res) => res.data),
  remove: (id: number) => request.delete(`${BASE}/interview-questions/${id}`),
}

export const templateApi = {
  list: (page: number, pageSize: number) =>
    request
      .get<PageResult<InterviewTemplate>>(`${BASE}/interview-templates`, {
        params: { page, page_size: pageSize },
      })
      .then((res) => res.data),
  create: (data: InterviewTemplatePayload) =>
    request.post<InterviewTemplate>(`${BASE}/interview-templates`, data).then((res) => res.data),
  update: (id: number, data: InterviewTemplatePayload) =>
    request.patch<InterviewTemplate>(`${BASE}/interview-templates/${id}`, data).then((res) => res.data),
  remove: (id: number) => request.delete(`${BASE}/interview-templates/${id}`),
}
