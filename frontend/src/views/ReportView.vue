<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'

import CandidateReportPanel from './CandidateReportPanel.vue'
import {
  evaluationApi,
  type CandidateReportRead,
  type EvaluationItemRead,
  type EvaluationReportRead,
  type Recommendation,
  type ReferenceQuestionRead,
  type ReportFormat,
} from '@/api/evaluation'
import { useUserStore } from '@/stores/user'

const route = useRoute()
const router = useRouter()
const userStore = useUserStore()
const isInterviewer = computed(() => userStore.isInterviewer)
const sessionId = computed(() => Number(route.params.id))

const STATUS_LABELS: Record<string, string> = {
  created: '待开始',
  in_progress: '进行中',
  paused: '已暂停',
  completed: '已完成',
  cancelled: '已取消',
}
const DECISION_LABELS: Record<string, string> = {
  main: '主问题',
  followup: '智能追问',
  finish: '结束',
}
const RECOMMENDATION_LABELS: Record<Recommendation, string> = {
  strong_hire: '强烈推荐',
  hire: '推荐',
  hold: '待定',
  no_hire: '不推荐',
}
const RECOMMENDATION_TAGS: Record<Recommendation, 'success' | 'primary' | 'warning' | 'danger'> = {
  strong_hire: 'success',
  hire: 'primary',
  hold: 'warning',
  no_hire: 'danger',
}

const report = ref<EvaluationReportRead | null>(null)
const candidateReport = ref<CandidateReportRead | null>(null)
const loading = ref(false)
const busy = ref(false)

async function load() {
  loading.value = true
  try {
    if (isInterviewer.value) {
      candidateReport.value = null
      report.value = await evaluationApi.report(sessionId.value)
    } else {
      report.value = null
      candidateReport.value = await evaluationApi.candidateReport(sessionId.value)
    }
  } finally {
    loading.value = false
  }
}

async function regenerate() {
  busy.value = true
  try {
    await evaluationApi.generate(sessionId.value)
    await load()
    ElMessage.success('评估报告已重新生成')
  } catch (e) {
    ElMessage.error(e instanceof Error ? e.message : '生成失败')
  } finally {
    busy.value = false
  }
}

function printReport() {
  window.print()
}

async function download(format: ReportFormat) {
  try {
    if (isInterviewer.value) {
      await evaluationApi.exportReport(sessionId.value, format)
    } else {
      await evaluationApi.exportCandidateReport(sessionId.value, format)
    }
  } catch (e) {
    ElMessage.error(e instanceof Error ? e.message : '导出失败')
  }
}

onMounted(async () => {
  if (!userStore.currentUser) await userStore.loadCurrentUser()
  await load().catch((e: unknown) => {
    ElMessage.error(e instanceof Error ? e.message : '加载评估报告失败')
  })
})
</script>

<template>
  <main class="page">
    <el-page-header @back="router.push('/sessions')">
      <template #content>
        <span class="title">
          {{ isInterviewer ? '评估报告' : '面试反馈报告' }} ·
          {{ report?.title ?? candidateReport?.title ?? `会话 #${sessionId}` }}
        </span>
      </template>
      <template #extra>
        <el-button size="small" @click="download('markdown')">导出 Markdown</el-button>
        <el-button size="small" @click="download('json')">导出 JSON</el-button>
        <el-button size="small" @click="printReport">打印</el-button>
        <el-button
          v-if="isInterviewer && report?.candidate_key"
          size="small"
          type="primary"
          @click="
            router.push({
              path: '/comparison',
              query: { candidate_key: report.candidate_key },
            })
          "
        >
          候选人对比
        </el-button>
      </template>
    </el-page-header>

    <div v-loading="loading" class="content">
      <template v-if="isInterviewer && report">
        <el-card shadow="never">
          <div class="summary-head">
            <div>
              <div class="meta">
                {{ report.position_name }} · {{ report.category_l1 }} / {{ report.category_l2 }}
              </div>
              <div class="meta">
                简历：{{ report.resume_title }} · 状态：{{ STATUS_LABELS[report.status] ?? report.status }}
                · 结束时间：{{ report.ended_at ?? '-' }}
              </div>
              <div v-if="report.capability_domain.length" class="meta">
                能力域：{{ report.capability_domain.join('、') }}
              </div>
            </div>
            <div class="score-box">
              <span class="score">{{ report.evaluation.overall_score.toFixed(2) }} / 5</span>
              <el-tag
                size="small"
                :type="RECOMMENDATION_TAGS[report.evaluation.recommendation]"
              >
                {{ RECOMMENDATION_LABELS[report.evaluation.recommendation] }}
              </el-tag>
              <el-button
                v-if="report.status === 'completed'"
                link
                type="primary"
                size="small"
                :loading="busy"
                @click="regenerate"
              >
                重新生成
              </el-button>
            </div>
          </div>
          <p class="summary">{{ report.evaluation.summary || '（无总体评价）' }}</p>
          <el-row :gutter="16">
            <el-col :span="12">
              <p class="section-title">优势</p>
              <p v-for="(item, index) in report.evaluation.strengths" :key="index" class="line">
                · {{ item }}
              </p>
              <p v-if="!report.evaluation.strengths.length" class="hint">（无）</p>
            </el-col>
            <el-col :span="12">
              <p class="section-title">待提升</p>
              <p v-for="(item, index) in report.evaluation.risks" :key="index" class="line">
                · {{ item }}
              </p>
              <p v-if="!report.evaluation.risks.length" class="hint">（无）</p>
            </el-col>
          </el-row>
        </el-card>

        <el-card shadow="never" class="block">
          <template #header><span>维度评分与证据</span></template>
          <el-table :data="report.evaluation.items" border>
            <el-table-column prop="seq" label="#" width="56" />
            <el-table-column prop="dimension" label="考察维度" width="180" />
            <el-table-column label="分数" width="150">
              <template #default="{ row }">
                <el-progress :percentage="(row as EvaluationItemRead).score * 20" :stroke-width="6" />
                <span class="score-small">{{ (row as EvaluationItemRead).score }}/5</span>
              </template>
            </el-table-column>
            <el-table-column prop="comment" label="评语" />
            <el-table-column prop="evidence" label="证据" />
          </el-table>
        </el-card>

        <el-card shadow="never" class="block">
          <template #header>
            <div class="header">
              <span>逐轮对话与决策依据</span>
              <span class="hint">共 {{ report.rounds.length }} 组问答</span>
            </div>
          </template>
          <div v-for="rnd in report.rounds" :key="rnd.round_no" class="round">
            <div class="round-head">
              <b>第 {{ rnd.round_no }} 轮</b>
              <el-tag v-if="rnd.decision" size="small" type="info">
                {{ DECISION_LABELS[rnd.decision] ?? rnd.decision }}
              </el-tag>
              <span v-if="rnd.followup_depth" class="hint">追问深度 {{ rnd.followup_depth }}</span>
              <span v-if="rnd.provider" class="hint">
                {{ rnd.provider }} · {{ rnd.latency_ms }} ms
              </span>
            </div>
            <p class="utterance"><b>面试官：</b>{{ rnd.question || '（无）' }}</p>
            <p class="utterance"><b>候选人：</b>{{ rnd.answer || '（无）' }}</p>
            <p v-if="rnd.reason" class="hint">决策理由：{{ rnd.reason }}</p>
            <p v-if="rnd.answer_assessment" class="hint">回答评价：{{ rnd.answer_assessment }}</p>
          </div>
          <el-empty v-if="!report.rounds.length" description="暂无对话记录" :image-size="60" />
        </el-card>

        <el-card shadow="never" class="block">
          <template #header>
            <div class="header">
              <span>参考题命中</span>
              <el-tag v-if="report.reference_degraded" type="warning" size="small">检索降级</el-tag>
              <el-tag v-else-if="report.reference_reranked" type="success" size="small">已重排</el-tag>
            </div>
          </template>
          <p class="hint">
            {{ report.reference_degraded ? '检索暂不可用，本次报告未包含参考题命中。' : '语义召回 + 重排精筛，仅供出题参考，不强制照抄。' }}
          </p>
          <el-table
            v-if="report.reference_questions.length"
            :data="report.reference_questions"
            border
            size="small"
          >
            <el-table-column prop="question_id" label="题号" width="80" />
            <el-table-column prop="category" label="行业" width="140" />
            <el-table-column prop="difficulty" label="难度" width="90" />
            <el-table-column label="分数" width="100">
              <template #default="{ row }">
                {{ (row as ReferenceQuestionRead).score.toFixed(4) }}
              </template>
            </el-table-column>
            <el-table-column prop="question_text" label="题目" />
          </el-table>
        </el-card>

        <p class="meta footer">
          评估生成：{{ report.evaluation.provider }} · {{ report.evaluation.model }} ·
          {{ report.evaluation.latency_ms }} ms · 模板 {{ report.evaluation.prompt_code }} ·
          {{ report.evaluation.created_at }}
        </p>
      </template>
      <CandidateReportPanel v-else-if="candidateReport" :report="candidateReport" />
      <el-empty v-else description="暂无评估报告" :image-size="80" />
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

.content {
  margin-top: 16px;
}

.block {
  margin-top: 16px;
}

.header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-weight: 600;
}

.summary-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16px;
}

.score-box {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-shrink: 0;
}

.score {
  font-size: 26px;
  font-weight: 700;
}

.score-small {
  display: block;
  font-size: 12px;
  color: #909399;
}

.summary,
.line {
  margin: 8px 0;
  font-size: 14px;
  line-height: 1.7;
}

.summary {
  margin: 16px 0;
  padding: 12px;
  background: var(--color-background-soft, #f5f7fa);
  border-radius: 6px;
}

.section-title {
  margin: 10px 0 6px;
  font-size: 13px;
  font-weight: 600;
  color: #606266;
}

.meta,
.hint {
  font-size: 12px;
  color: #909399;
  line-height: 1.7;
}

.round {
  border-bottom: 1px solid var(--color-border);
  padding: 12px 0;
}

.round:last-child {
  border-bottom: none;
}

.round-head {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 8px;
}

.utterance {
  margin: 6px 0;
  font-size: 13px;
  line-height: 1.7;
  white-space: pre-wrap;
}

.footer {
  margin-top: 16px;
  text-align: right;
}

@media print {
  :deep(.el-page-header__extra),
  .score-box :deep(.el-button) {
    display: none;
  }
}
</style>
