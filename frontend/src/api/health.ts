import request from './request'

/** 与后端 app/schemas/health.py 的 HealthResponse 一一对应。 */
export interface HealthResponse {
  status: string
  app: string
  version: string
  env: string
}

export function getHealth(): Promise<HealthResponse> {
  return request.get<HealthResponse>('/v1/health').then((res) => res.data)
}
