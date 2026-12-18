/** 认证接口：与后端 app/schemas/auth.py、user.py 的 DTO 一一对应。 */
import request from './request'

export type UserRole = 'candidate' | 'interviewer' | 'admin'

export interface UserRead {
  id: number
  username: string
  email: string
  full_name: string
  role: UserRole
  status: 'active' | 'disabled'
  created_at: string
}

export interface LoginRequest {
  username: string
  password: string
}

export interface RegisterRequest {
  username: string
  email: string
  password: string
  full_name?: string
  role?: 'candidate' | 'interviewer'
}

export interface TokenResponse {
  access_token: string
  token_type: string
  expires_in: number
  user: UserRead
}

export function login(data: LoginRequest): Promise<TokenResponse> {
  return request.post<TokenResponse>('/v1/auth/login', data).then((res) => res.data)
}

export function register(data: RegisterRequest): Promise<UserRead> {
  return request.post<UserRead>('/v1/auth/register', data).then((res) => res.data)
}

export function getCurrentUser(): Promise<UserRead> {
  return request.get<UserRead>('/v1/auth/me').then((res) => res.data)
}

export function updateCurrentUser(fullName: string): Promise<UserRead> {
  return request.patch<UserRead>('/v1/users/me', { full_name: fullName }).then((res) => res.data)
}
