<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'

import {
  comparisonApi,
  type CandidateComparisonRead,
  type ComparisonFormat,
  type ComparisonSessionRead,
  type DimensionTrendRead,
} from '@/api/comparison'
import type { Recommendation } from '@/api/evaluation'
import { sessionApi } from '@/api/session'

const route = useRoute()
const router = useRouter()

const RECOMMENDATION_LABELS: Record<Recommendation, string> = {
  strong_hire: '强烈推荐',
  hire: '推荐',
  hold: '待定',
  no_hire: '不推荐',
}
const RECOMMENDATION_TAGS: Record<Recommendation, 'success' | 'warning' | 'danger'> = {
  strong_hire: 'success',
  hire: 'success',
  hold: 'warning',
  no_hire: 'danger',
}

interface CandidateOption {
  key: string
  count: number
}

const candidates = ref<CandidateOption[]>([])
const selectedKey = ref('')
const comparison = ref<CandidateComparisonRead | null>(null)
const loading = ref(false)
const exporting = ref(false)

const scoreDelta = computed(() => {
  const trend = comparison.value?.score_trend ?? []
  const first = trend[0]
  const last = trend[trend.length - 1]
  if (first === undefined || last === undefined || trend.length < 2) return null
  return last - first
})

async function loadCandidates() {
  try {
    const result = await sessionApi.list(1, 100)
    const counts = new Map<string, number>()
    for (const row of result.items) {
      if (!row.candidate_key) continue
      counts.set(row.candidate_key, (counts.get(row.candidate_key) ?? 0) + 1)
    }
    const initial = typeof route.query.candidate_key === 'string' ? route.query.candidate_key : ''
    if (initial && !counts.has(initial)) counts.set(initial, 0)
    candidates.value = [...counts.entries()]
      .map(([key, count]) => ({ key, count }))
      .sort((a, b) => b.count - a.count || a.key.localeCompare(b.key))
    if (!selectedKey.value) {
      selectedKey.value = initial || candidates.value[0]?.key || ''
    }
  } catch (error) {
    ElMessage.error(error instanceof Error ? error.message : '加载候选人列表失败')
  }
}

async function loadComparison() {
  if (!selectedKey.value) {
    comparison.value = null
    return
  }
  loading.value = true
  try {
    comparison.value = await comparisonApi.get(selectedKey.value)
    if (route.query.candidate_key !== selectedKey.value) {
      await router.replace({ query: { candidate_key: selectedKey.value } })
    }
  } catch (error) {
    comparison.value = null
    ElMessage.error(error instanceof Error ? error.message : '加载对比数据失败')
  } finally {
    loading.value = false
  }
}

async function download(format: ComparisonFormat) {
  if (!selectedKey.value) return
  exporting.value = true
  try {
    await comparisonApi.exportReport(selectedKey.value, format)
  } catch (error) {
    ElMessage.error(error instanceof Error ? error.message : '导出失败')
  } finally {
    exporting.value = false
  }
}

function deltaText(value: number | null) {
  return value === null ? '—' : `${value > 0 ? '+' : ''}${value.toFixed(0)}`
}

function scoreText(value: number | null) {
  return value === null ? '—' : value.toFixed(0)
}

watch(selectedKey, () => void loadComparison())
onMounted(() => void loadCandidates())
</script>

<template>
  <main class="page">
    <el-page-header @back="router.push('/sessions')">
      <template #content>
        <span class="title">候选人跨会话对比</span>
      </template>
      <template #extra>
        <el-button
          size="small"
          :disabled="!comparison || exporting"
          @click="download('markdown')"
        >
          导出 Markdown
        </el-button>
        <el-button
          size="small"
          :disabled="!comparison || exporting"
          @click="download('json')"
        >
          导出 JSON
        </el-button>
      </template>
    </el-page-header>

    <div class="toolbar">
      <el-select
        v-model="selectedKey"
        filterable
        placeholder="选择候选人"
        class="candidate-select"
      >
        <el-option
          v-for="option in candidates"
          :key="option.key"
          :label="`候选人 ${option.key.slice(0, 10)}（${option.count} 次会话）`"
          :value="option.key"
        />
      </el-select>
      <span class="hint">身份来自简历姓名与邮箱归一化哈希；仅统计已完成且已生成评估的会话</span>
    </div>

    <div v-loading="loading" class="content">
      <template v-if="comparison">
        <el-card shadow="never">
          <div class="summary-head">
            <div>
              <div class="headline">
                {{ comparison.candidate_name || '未识别姓名' }}
                <el-tag v-if="comparison.weak_match" size="small" type="warning">
                  弱匹配
                </el-tag>
              </div>
              <div class="meta">
                邮箱：{{ comparison.candidate_email || '-' }}｜标识：
                <code>{{ comparison.candidate_key }}</code>
              </div>
              <div class="meta">
                可对比会话：{{ comparison.session_count }} 次｜总分变化：
                <strong>{{ deltaText(scoreDelta) }}</strong>
              </div>
            </div>
          </div>
        </el-card>

        <el-card shadow="never" class="block">
          <template #header>会话总览</template>
          <el-table :data="comparison.sessions" border>
            <el-table-column prop="session_id" label="会话 ID" width="100" />
            <el-table-column prop="title" label="标题" show-overflow-tooltip />
            <el-table-column prop="position_name" label="岗位" width="160" show-overflow-tooltip />
            <el-table-column label="总分" width="100">
              <template #default="{ row }">
                <strong>{{ (row as ComparisonSessionRead).overall_score.toFixed(2) }}</strong>
              </template>
            </el-table-column>
            <el-table-column label="推荐等级" width="110">
              <template #default="{ row }">
                <el-tag
                  size="small"
                  :type="RECOMMENDATION_TAGS[(row as ComparisonSessionRead).recommendation]"
                >
                  {{ RECOMMENDATION_LABELS[(row as ComparisonSessionRead).recommendation] }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column prop="created_at" label="评估时间" width="180" />
            <el-table-column label="操作" width="100">
              <template #default="{ row }">
                <el-button
                  link
                  type="primary"
                  @click="router.push(`/report/${(row as ComparisonSessionRead).session_id}`)"
                >
                  报告
                </el-button>
              </template>
            </el-table-column>
          </el-table>
        </el-card>

        <el-card shadow="never" class="block">
          <template #header>维度趋势</template>
          <el-table :data="comparison.dimensions" border>
            <el-table-column prop="dimension" label="维度" min-width="160" />
            <el-table-column
              v-for="(item, index) in comparison.sessions"
              :key="item.session_id"
              :label="`#${item.session_id}`"
              width="90"
              align="center"
            >
              <template #default="{ row }">
                {{ scoreText((row as DimensionTrendRead).scores[index] ?? null) }}
              </template>
            </el-table-column>
            <el-table-column label="变化" width="90" align="center">
              <template #default="{ row }">
                {{ deltaText((row as DimensionTrendRead).delta) }}
              </template>
            </el-table-column>
          </el-table>
          <p class="hint">「—」表示该次评估未包含此维度；变化为末次减首次，仅首尾都有分时计算。</p>
        </el-card>

        <el-card shadow="never" class="block">
          <template #header>逐次评估摘要</template>
          <div v-for="item in comparison.sessions" :key="item.session_id" class="session-card">
            <div class="round-head">
              <strong>会话 #{{ item.session_id }} · {{ item.title }}</strong>
              <span class="score-small">{{ item.overall_score.toFixed(2) }} / 5</span>
              <el-tag size="small" :type="RECOMMENDATION_TAGS[item.recommendation]">
                {{ RECOMMENDATION_LABELS[item.recommendation] }}
              </el-tag>
            </div>
            <div class="meta">
              {{ item.position_name }}（{{ item.category_l1 }}）· 简历：{{ item.resume_title }}
            </div>
            <p class="summary">{{ item.summary || '（无总体评价）' }}</p>
            <p class="line">优势：{{ item.strengths.join('、') || '（无）' }}</p>
            <p class="line">待提升：{{ item.risks.join('、') || '（无）' }}</p>
          </div>
        </el-card>
      </template>
      <el-empty
        v-else-if="!loading"
        :description="candidates.length ? '该候选人暂无可对比的评估记录' : '暂无面试会话'"
        :image-size="60"
      />
    </div>
  </main>
</template>

<style scoped>
.page {
  max-width: 1120px;
  margin: 24px auto;
  padding: 0 24px;
}

.title {
  font-weight: 600;
}

.toolbar {
  display: flex;
  align-items: center;
  gap: 16px;
  margin-top: 16px;
}

.candidate-select {
  width: 320px;
}

.content {
  margin-top: 16px;
}

.block {
  margin-top: 16px;
}

.summary-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
}

.headline {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 18px;
  font-weight: 600;
}

.meta,
.hint,
.score-small {
  font-size: 12px;
  color: #909399;
  line-height: 1.7;
}

.summary,
.line {
  margin: 8px 0;
  font-size: 14px;
  line-height: 1.7;
}

.summary {
  padding: 10px 12px;
  background: var(--color-background-soft, #f5f7fa);
  border-radius: 6px;
}

.session-card {
  border-bottom: 1px solid var(--color-border);
  padding: 12px 0;
}

.session-card:last-child {
  border-bottom: none;
}

.round-head {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 6px;
}
</style>
