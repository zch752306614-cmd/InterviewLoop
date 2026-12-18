/** 统一 Axios 实例：类比 Java 后端的 RestTemplate / Feign 客户端配置类。 */
import axios, { type AxiosError, type AxiosInstance } from 'axios'

export const TOKEN_KEY = 'il_access_token'

const request: AxiosInstance = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL || '/api',
  timeout: 10000,
  headers: { 'Content-Type': 'application/json' },
})

request.interceptors.request.use((config) => {
  const token = localStorage.getItem(TOKEN_KEY)
  if (token) {
    config.headers.Authorization = `Bearer ${token}`
  }
  return config
})

request.interceptors.response.use(
  (response) => response,
  (err: AxiosError) => {
    const message = err.response
      ? `请求失败 ${err.response.status} ${err.config?.url ?? ''}`
      : `网络异常 ${err.message}`
    if (err.response?.status === 401) {
      localStorage.removeItem(TOKEN_KEY)
    }
    console.error('[api]', message)
    return Promise.reject(err)
  },
)

export default request
