import { createRouter, createWebHistory } from 'vue-router'

import { TOKEN_KEY } from '@/api/request'
import { useUserStore } from '@/stores/user'

const router = createRouter({
  history: createWebHistory(import.meta.env.BASE_URL),
  routes: [
    {
      path: '/',
      name: 'home',
      component: () => import('../views/HomeView.vue'),
    },
    {
      path: '/config',
      name: 'config',
      component: () => import('../views/ConfigView.vue'),
      meta: { requiresAuth: true, requiresInterviewer: true },
    },
    {
      path: '/sessions',
      name: 'sessions',
      component: () => import('../views/SessionsView.vue'),
      meta: { requiresAuth: true },
    },
    {
      path: '/resumes',
      name: 'resumes',
      component: () => import('../views/ResumesView.vue'),
      meta: { requiresAuth: true },
    },
    {
      path: '/interview/:id',
      name: 'interview',
      component: () => import('../views/InterviewView.vue'),
      meta: { requiresAuth: true },
    },
    {
      path: '/report/:id',
      name: 'report',
      component: () => import('../views/ReportView.vue'),
      meta: { requiresAuth: true, requiresInterviewer: true },
    },
    {
      path: '/comparison',
      name: 'comparison',
      component: () => import('../views/ComparisonView.vue'),
      meta: { requiresAuth: true, requiresInterviewer: true },
    },
    {
      path: '/prompts',
      name: 'prompts',
      component: () => import('../views/PromptsView.vue'),
      meta: { requiresAuth: true, requiresInterviewer: true },
    },
    {
      path: '/login',
      name: 'login',
      component: () => import('../views/LoginView.vue'),
    },
  ],
})

// 类比 Spring Security 的过滤器链：登录态与面试官端角色双重守卫
router.beforeEach(async (to) => {
  if (!to.meta.requiresAuth) return
  if (!localStorage.getItem(TOKEN_KEY)) {
    return { name: 'login', query: { redirect: to.fullPath } }
  }
  if (to.meta.requiresInterviewer) {
    const store = useUserStore()
    if (!store.currentUser) await store.loadCurrentUser()
    if (!store.isInterviewer) return { name: 'sessions' }
  }
})

export default router
