/** 简历与标准岗位字典接口：与后端 app/schemas/resume.py 一一对应。 */
import request from './request'

import type { PageResult } from './config'

export type SourceType = 'text' | 'pdf'

export interface ResumeRead {
  id: number
  user_id: number
  source_type: SourceType
  title: string
  file_name: string
  file_size: number
  page_count: number
  text_length: number
  created_at: string
}

export interface ResumeDetail extends ResumeRead {
  raw_text: string
}

export interface ResumeTextPayload {
  title: string
  raw_text: string
}

export interface JobCatalogRead {
  id: number
  code: string
  name: string
  category_l1: string
  category_l2: string
  tech_stack: string[]
  sort_no: number
  status: 'active' | 'archived'
}

const RESUME_BASE = '/v1/resumes'
const CATALOG_BASE = '/v1/job-catalog'

export const resumeApi = {
  list: (page: number, pageSize: number) =>
    request
      .get<PageResult<ResumeRead>>(RESUME_BASE, { params: { page, page_size: pageSize } })
      .then((res) => res.data),
  createText: (data: ResumeTextPayload) =>
    request.post<ResumeRead>(`${RESUME_BASE}/text`, data).then((res) => res.data),
  uploadPdf: (file: File) => {
    const form = new FormData()
    form.append('file', file)
    return request.post<ResumeRead>(`${RESUME_BASE}/pdf`, form).then((res) => res.data)
  },
  detail: (id: number) =>
    request.get<ResumeDetail>(`${RESUME_BASE}/${id}`).then((res) => res.data),
  remove: (id: number) => request.delete(`${RESUME_BASE}/${id}`),
}

export const catalogApi = {
  list: (categoryL1?: string) =>
    request
      .get<JobCatalogRead[]>(CATALOG_BASE, { params: categoryL1 ? { category_l1: categoryL1 } : {} })
      .then((res) => res.data),
}
