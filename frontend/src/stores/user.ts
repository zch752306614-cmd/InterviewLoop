/** 登录态：类比 Spring Security 的 SecurityContext，但由前端持有 JWT。 */
import { computed, ref } from 'vue'
import { defineStore } from 'pinia'

import {
  getCurrentUser,
  login as loginApi,
  register as registerApi,
  type LoginRequest,
  type RegisterRequest,
  type UserRead,
} from '@/api/auth'
import { TOKEN_KEY } from '@/api/request'

export const useUserStore = defineStore('user', () => {
  const token = ref<string | null>(localStorage.getItem(TOKEN_KEY))
  const currentUser = ref<UserRead | null>(null)
  const isLoggedIn = computed(() => token.value !== null)
  const isInterviewer = computed(() => currentUser.value?.role === 'admin')

  function setToken(value: string) {
    token.value = value
    localStorage.setItem(TOKEN_KEY, value)
  }

  async function login(payload: LoginRequest) {
    const result = await loginApi(payload)
    setToken(result.access_token)
    currentUser.value = result.user
  }

  async function register(payload: RegisterRequest) {
    return await registerApi(payload)
  }

  async function loadCurrentUser() {
    if (!token.value) return
    try {
      currentUser.value = await getCurrentUser()
    } catch {
      logout()
    }
  }

  function logout() {
    token.value = null
    currentUser.value = null
    localStorage.removeItem(TOKEN_KEY)
  }

  return { token, currentUser, isLoggedIn, isInterviewer, login, register, loadCurrentUser, logout }
})
