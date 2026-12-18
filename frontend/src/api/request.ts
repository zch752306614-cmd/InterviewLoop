/** 统一 Axios 实例：类比 Java 后端的 RestTemplate / Feign 客户端配置类。 */
import axios, { type AxiosError, type AxiosInstance } from 'axios'

const request: AxiosInstance = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL || '/api',
  timeout: 10000,
  headers: { 'Content-Type': 'application/json' },
})

request.interceptors.response.use(
  (response) => response,
  (err: AxiosError) => {
    const message = err.response
      ? `请求失败 ${err.response.status} ${err.config?.url ?? ''}`
      : `网络异常 ${err.message}`
    console.error('[api]', message)
    return Promise.reject(err)
  },
)

export default request
