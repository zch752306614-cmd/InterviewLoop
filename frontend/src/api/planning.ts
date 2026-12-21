/** 第五阶段 M5 接口：Prompt 模板、结构化简历与面试计划。 */
import request from './request'

export interface PromptTemplateRead {
  id: number
  code: string
  name: string
  scene: string
  system_prompt: string
  user_template: string
  version: number
  status: 'active' | 'archived'
  is_builtin: boolean
  created_at: string
  updated_at: string
}

export interface PromptTemplateUpdate {
  name?: string
  system_prompt?: string
  user_template?: string
  status?: 'active' | 'archived'
}

export interface ResumeProfileData {
  summary: string
  years_of_experience: number | null
  skills: string[]
  projects: string[]
  education: string
  highlights: string[]
  risks: string[]
}

export interface ResumeProfileRead {
  id: number
  resume_id: number
  profile: ResumeProfileData
  provider: string
  model: string
  latency_ms: number
  prompt_code: string
  status: string
  created_at: string
}

export type PlanItemStatus = 'pending' | 'done' | 'skipped'

export interface PlanItemRead {
  id: number
  plan_id: number
  seq: number
  dimension: string
  target_question: string
  skill_tags: string[]
  status: PlanItemStatus
}

export interface PlanRead {
  id: number
  session_id: number
  resume_id: number
  catalog_id: number
  prompt_code: string
  provider: string
  model: string
  summary: string
  status: string
  created_at: string
  items: PlanItemRead[]
}

export const promptApi = {
  list: () =>
    request.get<PromptTemplateRead[]>('/v1/prompt-templates').then((res) => res.data),
  update: (code: string, data: PromptTemplateUpdate) =>
    request.patch<PromptTemplateRead>(`/v1/prompt-templates/${code}`, data).then((res) => res.data),
}

export const profileApi = {
  get: (resumeId: number) =>
    request.get<ResumeProfileRead>(`/v1/resumes/${resumeId}/profile`).then((res) => res.data),
  extract: (resumeId: number, force = false) =>
    request
      .post<ResumeProfileRead>(`/v1/resumes/${resumeId}/profile`, undefined, {
        params: { force },
      })
      .then((res) => res.data),
}

export const planApi = {
  get: (sessionId: number) =>
    request.get<PlanRead>(`/v1/interview-sessions/${sessionId}/plan`).then((res) => res.data),
  generate: (sessionId: number) =>
    request.post<PlanRead>(`/v1/interview-sessions/${sessionId}/plan`).then((res) => res.data),
  updateItem: (sessionId: number, itemId: number, status: PlanItemStatus) =>
    request
      .patch<PlanItemRead>(`/v1/interview-sessions/${sessionId}/plan/items/${itemId}`, { status })
      .then((res) => res.data),
}
