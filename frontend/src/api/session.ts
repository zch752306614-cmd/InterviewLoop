/** 面试会话接口：与后端 app/schemas/session.py 一一对应。 */
import request from './request'

import type { PageResult } from './config'

export type SessionStatus = 'created' | 'in_progress' | 'paused' | 'completed' | 'cancelled'
export type MessageRole = 'interviewer' | 'candidate' | 'system'

export interface SessionRead {
  id: number
  user_id: number
  job_id: number | null
  template_id: number | null
  resume_id: number
  catalog_id: number
  candidate_key: string | null
  title: string
  status: SessionStatus
  planned_question_count: number
  current_round: number
  started_at: string | null
  paused_at: string | null
  ended_at: string | null
  created_at: string
}

export interface SessionCreate {
  title: string
  resume_id: number
  catalog_id: number
  template_id?: number | null
  planned_question_count?: number | null
}

export interface MessageRead {
  id: number
  session_id: number
  round_no: number
  role: MessageRole
  content: string
  created_at: string
}

export interface MessageCreate {
  role: MessageRole
  content: string
}

const BASE = '/v1/interview-sessions'

export const sessionApi = {
  list: (page: number, pageSize: number) =>
    request
      .get<PageResult<SessionRead>>(BASE, { params: { page, page_size: pageSize } })
      .then((res) => res.data),
  create: (data: SessionCreate) =>
    request.post<SessionRead>(BASE, data).then((res) => res.data),
  get: (id: number) => request.get<SessionRead>(`${BASE}/${id}`).then((res) => res.data),
  transition: (id: number, target: SessionStatus) =>
    request.post<SessionRead>(`${BASE}/${id}/transition`, { target }).then((res) => res.data),
  listMessages: (id: number, page: number, pageSize: number) =>
    request
      .get<PageResult<MessageRead>>(`${BASE}/${id}/messages`, {
        params: { page, page_size: pageSize },
      })
      .then((res) => res.data),
  appendMessage: (id: number, data: MessageCreate) =>
    request.post<MessageRead>(`${BASE}/${id}/messages`, data).then((res) => res.data),
  cachedStatus: (id: number) =>
    request
      .get<{ session_id: number; db_status: string; cached_status: string | null }>(
        `${BASE}/${id}/cached-status`,
      )
      .then((res) => res.data),
}
