<script setup lang="ts">
import type { CandidateEvaluationItemRead, CandidateReportRead } from '@/api/evaluation'

defineProps<{ report: CandidateReportRead }>()

const STATUS_LABELS: Record<string, string> = {
  created: '待开始',
  in_progress: '进行中',
  paused: '已暂停',
  completed: '已完成',
  cancelled: '已取消',
}
</script>

<template>
  <div class="candidate-report">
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
      <template #header><span>维度评分与评语</span></template>
      <el-table :data="report.evaluation.items" border>
        <el-table-column prop="seq" label="#" width="56" />
        <el-table-column prop="dimension" label="考察维度" width="180" />
        <el-table-column label="分数" width="150">
          <template #default="{ row }">
            <el-progress :percentage="(row as CandidateEvaluationItemRead).score * 20" :stroke-width="6" />
            <span class="score-small">{{ (row as CandidateEvaluationItemRead).score }}/5</span>
          </template>
        </el-table-column>
        <el-table-column prop="comment" label="评语" />
        <el-table-column prop="evidence" label="证据" />
      </el-table>
    </el-card>

    <el-card shadow="never" class="block">
      <template #header>
        <div class="header">
          <span>逐轮问答</span>
          <span class="hint">共 {{ report.rounds.length }} 组问答</span>
        </div>
      </template>
      <div v-for="rnd in report.rounds" :key="rnd.round_no" class="round">
        <div class="round-head"><b>第 {{ rnd.round_no }} 轮</b></div>
        <p class="utterance"><b>面试官：</b>{{ rnd.question || '（无）' }}</p>
        <p class="utterance"><b>候选人：</b>{{ rnd.answer || '（无）' }}</p>
        <p v-if="rnd.answer_assessment" class="hint">回答反馈：{{ rnd.answer_assessment }}</p>
      </div>
      <el-empty v-if="!report.rounds.length" description="暂无对话记录" :image-size="60" />
    </el-card>
  </div>
</template>

<style scoped>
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
</style>
