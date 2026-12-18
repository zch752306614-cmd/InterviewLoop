<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'

import { getHealth, type HealthResponse } from '@/api/health'

const health = ref<HealthResponse | null>(null)
const loading = ref(false)
const error = ref('')

const errorDetail = computed(
  () => `请确认后端已启动：uv run uvicorn app.main:app --reload --port 8000（${error.value}）`,
)

async function loadHealth() {
  loading.value = true
  error.value = ''
  try {
    health.value = await getHealth()
  } catch (e) {
    error.value = e instanceof Error ? e.message : '未知错误'
    ElMessage.error('后端连接失败')
  } finally {
    loading.value = false
  }
}

onMounted(loadHealth)
</script>

<template>
  <main class="page">
    <el-card shadow="never" class="card">
      <template #header>
        <div class="card-header">
          <span>基础通信验证</span>
          <el-button size="small" :loading="loading" @click="loadHealth">重新检测</el-button>
        </div>
      </template>

      <el-skeleton v-if="loading && !health" :rows="3" animated />

      <el-alert
        v-else-if="error"
        type="error"
        :closable="false"
        show-icon
        title="无法连接后端"
        :description="errorDetail"
      />

      <template v-else-if="health">
        <div class="status-line">
          <span>接口状态</span>
          <el-tag type="success" effect="dark">{{ health.status }}</el-tag>
        </div>
        <el-descriptions :column="1" border class="desc">
          <el-descriptions-item label="应用">{{ health.app }}</el-descriptions-item>
          <el-descriptions-item label="版本">{{ health.version }}</el-descriptions-item>
          <el-descriptions-item label="环境">{{ health.env }}</el-descriptions-item>
        </el-descriptions>
        <p class="hint">链路：Vue → Vite 代理 /api → FastAPI /api/v1/health</p>
      </template>
    </el-card>
  </main>
</template>

<style scoped>
.page {
  max-width: 720px;
  margin: 48px auto;
  padding: 0 24px;
}

.card-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-weight: 600;
}

.status-line {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 16px;
  font-size: 14px;
}

.desc {
  margin-bottom: 16px;
}

.hint {
  margin: 0;
  font-size: 13px;
  color: #909399;
}
</style>
