<script setup lang="ts">
import { computed, onMounted } from 'vue'
import { RouterLink, RouterView, useRouter } from 'vue-router'

import { useUserStore } from '@/stores/user'

const store = useUserStore()
const router = useRouter()
const displayName = computed(
  () => store.currentUser?.full_name || store.currentUser?.username || '',
)

function logout() {
  store.logout()
  void router.push('/login')
}

onMounted(() => store.loadCurrentUser())
</script>

<template>
  <div class="app-shell">
    <header class="app-header">
      <span class="brand">InterviewLoop</span>
      <nav class="nav">
        <RouterLink to="/">首页</RouterLink>
        <RouterLink to="/sessions">面试</RouterLink>
        <RouterLink to="/resumes">简历</RouterLink>
        <template v-if="store.isInterviewer">
          <RouterLink to="/config">配置</RouterLink>
          <RouterLink to="/prompts">模板</RouterLink>
          <RouterLink to="/comparison">对比</RouterLink>
        </template>
        <template v-if="store.isLoggedIn">
          <el-tag size="small" :type="store.isInterviewer ? 'warning' : 'info'">
            {{ store.isInterviewer ? '面试官端' : '候选人端' }}
          </el-tag>
          <span class="username">{{ displayName }}</span>
          <el-button link type="primary" @click="logout">退出</el-button>
        </template>
        <RouterLink v-else to="/login">登录</RouterLink>
      </nav>
    </header>
    <RouterView />
  </div>
</template>

<style scoped>
.app-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 0 32px;
  height: 56px;
  border-bottom: 1px solid var(--color-border);
}

.brand {
  font-size: 18px;
  font-weight: 600;
}

nav a {
  color: var(--color-text);
  text-decoration: none;
  font-size: 14px;
  white-space: nowrap;
}

.nav {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 16px;
}

.username {
  font-size: 14px;
  color: #909399;
}

nav a.router-link-exact-active {
  font-weight: 600;
}
</style>
