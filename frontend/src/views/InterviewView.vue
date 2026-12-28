<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'

import {
  agentApi,
  type ContextRead,
  type InterviewTurnRead,
  type TurnResponse,
  type TurnType,
} from '@/api/agent'
import { sessionApi, type MessageRole, type SessionRead, type SessionStatus } from '@/api/session'
import {
  evaluationApi,
  type EvaluationRead,
  type Recommendation,
} from '@/api/evaluation'
import { ragApi, type ReferencePreview } from '@/api/rag'

const route = useRoute()
const router = useRouter()
const sessionId = computed(() => Number(route.params.id))

const STATUS_LABELS: Record<SessionStatus, string> = {
  created: '待开始',
  in_progress: '进行中',
  paused: '已暂停',
  completed: '已完成',
  cancelled: '已取消',
}
const DECISION_LABELS: Record<TurnType, string> = {
  main: '主问题',
  followup: '智能追问',
  finish: '结束',
}
const ROLE_LABELS: Record<MessageRole, string> = {
  interviewer: '面试官',
  candidate: '我',
  system: '系统',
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

const session = ref<SessionRead | null>(null)
const messages = ref<{ id: number; round_no: number; role: MessageRole; content: string }[]>([])
const context = ref<ContextRead | null>(null)
const turns = ref<InterviewTurnRead[]>([])
const cachedContext = ref<ContextRead | null>(null)
const references = ref<ReferencePreview | null>(null)
const evaluation = ref<EvaluationRead | null>(null)
const lastTurn = ref<TurnResponse | null>(null)
const answer = ref('')
const busy = ref(false)
const evalBusy = ref(false)
const showAudit = ref(false)

const canAnswer = computed(
  () => session.value?.status === 'in_progress' && messages.value.length > 0,
)
const progressPercent = computed(() => {
  if (context.value === null || context.value.question_count === 0) return 0
  return Math.round((context.value.done_count / context.value.question_count) * 100)
})

async function loadAll() {
  const id = sessionId.value
  const [detail, history, snapshot, audit, cache, report, refs] = await Promise.all([
    sessionApi.get(id),
    sessionApi.listMessages(id, 1, 200),
    agentApi.context(id).catch(() => null),
    agentApi.turns(id),
    agentApi.cachedContext(id).catch(() => null),
    evaluationApi.get(id).catch(() => null),
    ragApi.preview(id).catch(() => null),
  ])
  session.value = detail
  messages.value = history.items
  context.value = snapshot
  turns.value = audit
  cachedContext.value = cache?.cached_context ?? null
  evaluation.value = report
  references.value = refs
}

async function run(action: () => Promise<TurnResponse>) {
  busy.value = true
  try {
    lastTurn.value = await action()
    answer.value = ''
    await loadAll()
    if (lastTurn.value.finished) ElMessage.info('考察已完成，可以结束会话')
  } catch (e) {
    ElMessage.error(e instanceof Error ? e.message : '操作失败')
  } finally {
    busy.value = false
  }
}

async function setupInterview() {
  if (session.value === null) return
  if (session.value.status === 'created') {
    await sessionApi.transition(session.value.id, 'in_progress')
    await loadAll()
    ElMessage.success('会话已开始')
    return
  }
  await run(() => agentApi.start(sessionId.value))
}

function submitAnswer() {
  const content = answer.value.trim()
  if (!content) return
  void run(() => agentApi.answer(sessionId.value, content))
}

async function finishInterview() {
  if (session.value === null) return
  try {
    await sessionApi.transition(session.value.id, 'completed')
    ElMessage.success('面试已结束')
    await loadAll()
  } catch (e) {
    ElMessage.error(e instanceof Error ? e.message : '结束失败')
  }
}

async function generateEvaluation() {
  evalBusy.value = true
  try {
    evaluation.value = await evaluationApi.generate(sessionId.value)
    ElMessage.success('评估报告已生成')
  } catch (e) {
    ElMessage.error(e instanceof Error ? e.message : '生成评估报告失败')
  } finally {
    evalBusy.value = false
  }
}

onMounted(() => {
  void loadAll().catch((e: unknown) => {
    ElMessage.error(e instanceof Error ? e.message : '加载面试数据失败')
  })
})
</script>

<template>
  <main class="page">
    <el-page-header @back="router.push('/sessions')">
      <template #content>
        <span class="title">面试 · 会话 #{{ sessionId }}</span>
        <el-tag v-if="session" size="small" class="status">
          {{ STATUS_LABELS[session.status] }}
        </el-tag>
      </template>
    </el-page-header>

    <el-row :gutter="16" class="layout">
      <el-col :span="16">
        <el-card shadow="never">
          <template #header>
            <div class="header">
              <span>对话</span>
              <span class="hint">第 {{ session?.current_round ?? 0 }} 轮</span>
            </div>
          </template>

          <div class="messages">
            <div
              v-for="message in messages"
              :key="message.id"
              class="message"
              :class="message.role === 'candidate' ? 'mine' : 'other'"
            >
              <span class="meta">{{ ROLE_LABELS[message.role] }} · 第 {{ message.round_no }} 轮</span>
              <p>{{ message.content }}</p>
            </div>
            <el-empty v-if="messages.length === 0" description="尚未开始提问" :image-size="70" />
          </div>

          <div v-if="lastTurn" class="decision">
            <el-tag size="small" type="info">{{ DECISION_LABELS[lastTurn.decision] }}</el-tag>
            <span v-if="lastTurn.reason">{{ lastTurn.reason }}</span>
            <span v-if="lastTurn.answer_assessment" class="hint">
              回答评价：{{ lastTurn.answer_assessment }}
            </span>
          </div>

          <div class="composer">
            <el-input
              v-model="answer"
              type="textarea"
              :rows="3"
              :disabled="!canAnswer || busy"
              placeholder="输入你的回答，提交后由 AI 决定追问还是推进下一维度"
            />
            <div class="actions">
              <el-button v-loading="busy" type="primary" :disabled="!canAnswer" @click="submitAnswer">
                提交回答
              </el-button>
              <el-button
                v-loading="busy"
                :disabled="session?.status !== 'in_progress' && session?.status !== 'created'"
                @click="setupInterview"
              >
                {{ session?.status === 'created' ? '开始会话' : messages.length ? '继续' : '生成首个问题' }}
              </el-button>
              <el-button
                v-if="session?.status === 'in_progress'"
                @click="finishInterview"
              >
                完成面试
              </el-button>
            </div>
          </div>
        </el-card>
      </el-col>

      <el-col :span="8">
        <el-card shadow="never" class="side">
          <template #header><span>面试进度</span></template>
          <template v-if="context">
            <p class="hint">岗位 {{ context.position_name }}</p>
            <el-progress :percentage="progressPercent" :stroke-width="10" />
            <p class="line">已完成 {{ context.done_count }} / {{ context.question_count }} 个维度</p>
            <p class="line">当前维度：{{ context.current_dimension || '（全部完成）' }}</p>
            <p class="line">
              连续追问 {{ context.followup_depth }} / {{ context.max_followup_depth }}
            </p>
            <el-divider />
            <p class="hint">上下文窗口</p>
            <p class="line">
              送入 {{ context.history_count }} 条 / 共 {{ context.history_total }} 条历史
            </p>
            <p class="line">Redis 快照：{{ cachedContext ? '已缓存' : '无' }}</p>
            <el-collapse class="progress-collapse">
              <el-collapse-item title="计划进度明细">
                <pre class="progress-text">{{ context.plan_progress }}</pre>
              </el-collapse-item>
            </el-collapse>
          </template>
          <el-empty v-else description="尚未生成面试计划" :image-size="60" />
        </el-card>

        <el-card shadow="never" class="side">
          <template #header>
            <div class="header">
              <span>题库参考题</span>
              <el-tag v-if="references?.degraded" type="warning" size="small">检索降级</el-tag>
              <el-tag v-else-if="references?.reranked" type="success" size="small">已重排</el-tag>
            </div>
          </template>
          <p class="hint">语义召回 + 重排精筛，仅供 LLM 参考，不强制照抄</p>
          <div v-for="q in references?.questions ?? []" :key="q.question_id" class="reference">
            <span class="meta">{{ q.category }} · {{ q.difficulty }} · {{ q.score.toFixed(2) }}</span>
            <p>{{ q.question_text }}</p>
          </div>
          <el-empty
            v-if="!references?.questions?.length"
            :description="references?.degraded ? '检索暂不可用' : '暂无参考题'"
            :image-size="50"
          />
        </el-card>

        <el-card shadow="never" class="side">
          <template #header>
            <div class="header">
              <span>提问决策审计</span>
              <el-button link type="primary" size="small" @click="showAudit = !showAudit">
                {{ showAudit ? '收起' : '展开' }}
              </el-button>
            </div>
          </template>
          <div v-if="showAudit">
            <div v-for="turn in turns" :key="turn.id" class="audit">
              <span class="meta">
                #{{ turn.id }} · 第 {{ turn.round_no }} 轮 · {{ DECISION_LABELS[turn.decision] }}
              </span>
              <p v-if="turn.question_type !== turn.decision" class="override">
                LLM 想「{{ DECISION_LABELS[turn.question_type] }}」，被规则改为
                「{{ DECISION_LABELS[turn.decision] }}」
              </p>
              <p class="hint">{{ turn.provider || '无需调用 LLM' }} · {{ turn.latency_ms }} ms</p>
            </div>
            <el-empty v-if="turns.length === 0" description="暂无决策记录" :image-size="50" />
          </div>
          <p v-else class="hint">共 {{ turns.length }} 条决策记录</p>
        </el-card>

        <el-card shadow="never" class="side">
          <template #header>
            <div class="header">
              <span>评估报告</span>
              <el-button
                v-if="evaluation"
                link
                type="warning"
                size="small"
                @click="router.push(`/report/${sessionId}`)"
              >
                完整报告
              </el-button>
              <el-button
                v-if="session?.status === 'completed'"
                link
                type="primary"
                size="small"
                :loading="evalBusy"
                @click="generateEvaluation"
              >
                {{ evaluation ? '重新生成' : '生成报告' }}
              </el-button>
            </div>
          </template>
          <template v-if="evaluation">
            <div class="eval-head">
              <span class="eval-score">{{ evaluation.overall_score.toFixed(2) }} / 5</span>
              <el-tag size="small" :type="RECOMMENDATION_TAGS[evaluation.recommendation]">
                {{ RECOMMENDATION_LABELS[evaluation.recommendation] }}
              </el-tag>
            </div>
            <p class="line">{{ evaluation.summary }}</p>
            <div v-for="item in evaluation.items" :key="item.id" class="eval-item">
              <p class="line">
                {{ item.seq }}. {{ item.dimension }} · <b>{{ item.score }}/5</b>
              </p>
              <el-progress :percentage="item.score * 20" :stroke-width="6" />
              <p v-if="item.evidence" class="hint">依据：{{ item.evidence }}</p>
              <p v-if="item.comment" class="line">{{ item.comment }}</p>
            </div>
            <el-divider />
            <p class="hint">优势</p>
            <p v-for="(item, index) in evaluation.strengths" :key="index" class="line">
              · {{ item }}
            </p>
            <p class="hint">待提升</p>
            <p v-for="(item, index) in evaluation.risks" :key="index" class="line">
              · {{ item }}
            </p>
            <p class="hint eval-meta">
              {{ evaluation.provider }} · {{ evaluation.model }} · {{ evaluation.latency_ms }} ms
            </p>
          </template>
          <el-empty
            v-else
            :description="
              session?.status === 'completed' ? '暂无评估报告' : '面试完成后可生成评估报告'
            "
            :image-size="60"
          />
        </el-card>
      </el-col>
    </el-row>
  </main>
</template>

<style scoped>
.page {
  max-width: 1280px;
  margin: 24px auto;
  padding: 0 24px;
}

.title {
  font-weight: 600;
}

.status {
  margin-left: 10px;
}

.layout {
  margin-top: 16px;
}

.header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-weight: 600;
}

.hint {
  font-size: 12px;
  color: #909399;
}

.messages {
  min-height: 320px;
  max-height: 460px;
  overflow-y: auto;
  padding: 8px 4px;
}

.message {
  margin-bottom: 14px;
  max-width: 82%;
}

.message.mine {
  margin-left: auto;
  text-align: right;
}

.message p {
  margin: 4px 0 0;
  padding: 10px 12px;
  border-radius: 8px;
  background: var(--color-background-soft, #f5f7fa);
  font-size: 14px;
  line-height: 1.7;
  text-align: left;
}

.message.mine p {
  background: #ecf5ff;
}

.meta {
  font-size: 12px;
  color: #909399;
}

.decision {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  padding: 8px 0;
  font-size: 13px;
}

.composer {
  margin-top: 12px;
  border-top: 1px solid var(--color-border);
  padding-top: 12px;
}

.actions {
  display: flex;
  gap: 8px;
  margin-top: 10px;
}

.side {
  margin-bottom: 16px;
}

.line {
  margin: 8px 0;
  font-size: 13px;
}

.progress-collapse {
  margin-top: 12px;
}

.progress-text {
  margin: 0;
  white-space: pre-wrap;
  font-size: 12px;
  line-height: 1.6;
}

.reference {
  border-bottom: 1px solid var(--color-border);
  padding: 8px 0;
  font-size: 13px;
}

.reference p {
  margin: 4px 0 0;
  line-height: 1.5;
}

.audit {
  border-bottom: 1px solid var(--color-border);
  padding: 8px 0;
  font-size: 13px;
}

.audit p {
  margin: 4px 0 0;
}

.override {
  color: #e6a23c;
}

.eval-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}

.eval-score {
  font-size: 22px;
  font-weight: 700;
}

.eval-item {
  margin: 12px 0;
}

.eval-meta {
  margin-top: 16px;
}
</style>
