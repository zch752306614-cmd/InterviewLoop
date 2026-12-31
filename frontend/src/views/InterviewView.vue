<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, shallowRef, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'

import {
  agentApi,
  streamTurn,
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
import { useInterviewDraft } from '@/composables/useInterviewDraft'
import { useInterviewTimer } from '@/composables/useInterviewTimer'
import { useTypewriter } from '@/composables/useTypewriter'
import { useUserStore } from '@/stores/user'
import { draftStorageKey, formatClockTime } from '@/utils/interviewTiming'

type ChatMessage = { id: number; round_no: number; role: MessageRole; content: string }
type PendingAction = { kind: 'start' } | { kind: 'answer'; content: string }

const route = useRoute()
const router = useRouter()
const userStore = useUserStore()
const sessionId = computed(() => Number(route.params.id))
const isInterviewer = computed(() => userStore.isInterviewer)
const draftKey = computed(() =>
  userStore.currentUser ? draftStorageKey(userStore.currentUser.id, sessionId.value) : '',
)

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
const messages = ref<ChatMessage[]>([])
const context = ref<ContextRead | null>(null)
const turns = ref<InterviewTurnRead[]>([])
const cachedContext = ref<ContextRead | null>(null)
const references = ref<ReferencePreview | null>(null)
const evaluation = ref<EvaluationRead | null>(null)
const lastTurn = ref<TurnResponse | null>(null)
const busy = ref(false)
const evalBusy = ref(false)
const showAudit = ref(false)
const loadError = ref<string | null>(null)
const submitError = ref<string | null>(null)
const pendingAction = ref<PendingAction | null>(null)
const reconnecting = ref(false)
const online = ref(navigator.onLine)
const streamPreview = ref('')

const { draft: answer, savedAt: draftSavedAt, clear: clearDraft } = useInterviewDraft(draftKey)
const { elapsedLabel, running: timingRunning } = useInterviewTimer(session)
const typewriter = useTypewriter()
const seenMessageId = shallowRef(0)
const typingMessageId = shallowRef<number | null>(null)
let initialized = false

const canAnswer = computed(
  () => session.value?.status === 'in_progress' && messages.value.length > 0,
)
const progressPercent = computed(() => {
  if (context.value === null || context.value.question_count === 0) return 0
  return Math.round((context.value.done_count / context.value.question_count) * 100)
})

function messageContent(message: ChatMessage): string {
  return message.id === typingMessageId.value ? typewriter.displayed.value : message.content
}

function revealLatestMessage() {
  const latest = [...messages.value].reverse().find((item) => item.role === 'interviewer')
  if (!latest || latest.id <= seenMessageId.value) return
  seenMessageId.value = latest.id
  typingMessageId.value = latest.id
  typewriter.play(latest.content)
}

async function loadAll(options: { revealLatest?: boolean } = {}) {
  if (!userStore.currentUser) await userStore.loadCurrentUser()
  const id = sessionId.value
  const interviewer = isInterviewer.value
  const [detail, history, snapshot, audit, cache, report, refs] = await Promise.all([
    sessionApi.get(id),
    sessionApi.listMessages(id, 1, 200),
    interviewer ? agentApi.context(id).catch(() => null) : Promise.resolve(null),
    interviewer ? agentApi.turns(id).catch(() => []) : Promise.resolve([]),
    interviewer ? agentApi.cachedContext(id).catch(() => null) : Promise.resolve(null),
    interviewer ? evaluationApi.get(id).catch(() => null) : Promise.resolve(null),
    interviewer ? ragApi.preview(id).catch(() => null) : Promise.resolve(null),
  ])
  session.value = detail
  messages.value = history.items
  context.value = snapshot
  turns.value = audit
  cachedContext.value = cache?.cached_context ?? null
  evaluation.value = report
  references.value = refs
  loadError.value = null

  const maxId = history.items.reduce((max, item) => Math.max(max, item.id), 0)
  // 首次进入按 session_id 恢复历史，不重播历史消息；仅新产生的提问启用打字机。
  if (!initialized) {
    seenMessageId.value = maxId
    initialized = true
    return
  }
  // SSE 已逐字呈现过问题，落库后直接采用最终裁决结果，不再重播打字机。
  if (!(options.revealLatest ?? true)) {
    seenMessageId.value = maxId
    typingMessageId.value = null
    return
  }
  revealLatestMessage()
}

async function syncAfterInterrupt() {
  reconnecting.value = true
  try {
    await loadAll()
    const pending = pendingAction.value
    const latest = messages.value[messages.value.length - 1]
    if (
      pending?.kind === 'answer' &&
      latest?.role === 'candidate' &&
      latest.content === pending.content
    ) {
      clearDraft()
      pendingAction.value = null
      submitError.value = null
      ElMessage.success('已与服务端同步，本次回答已送达')
    } else {
      ElMessage.success('已重新同步会话状态')
    }
  } catch (e) {
    ElMessage.error(e instanceof Error ? e.message : '重新同步失败')
  } finally {
    reconnecting.value = false
  }
}

async function run(
  action: (onDelta: (text: string) => void) => Promise<TurnResponse>,
  pending: PendingAction | null = null,
) {
  typewriter.reset()
  busy.value = true
  streamPreview.value = ''
  submitError.value = null
  pendingAction.value = pending
  try {
    lastTurn.value = await action((text) => {
      streamPreview.value += text
    })
    streamPreview.value = ''
    clearDraft()
    pendingAction.value = null
    await loadAll({ revealLatest: false })
    if (lastTurn.value.finished) ElMessage.info('考察已完成，可以结束会话')
  } catch (e) {
    const reason = e instanceof Error ? e.message : '未知错误'
    submitError.value =
      pending?.kind === 'answer'
        ? `${reason}。回答草稿已保留，可重新同步或重试提交。`
        : `${reason}。可重新同步或重试本次操作。`
    ElMessage.error('请求失败，会话状态未变化')
  } finally {
    busy.value = false
    streamPreview.value = ''
  }
}

function retryPending() {
  const pending = pendingAction.value
  if (!pending) return
  if (pending.kind === 'start') {
    void run((onDelta) => streamTurn(sessionId.value, { action: 'start' }, onDelta), pending)
  } else {
    void run(
      (onDelta) =>
        streamTurn(sessionId.value, { action: 'answer', content: pending.content }, onDelta),
      pending,
    )
  }
}

async function setupInterview() {
  if (session.value === null) return
  if (session.value.status === 'created') {
    try {
      await sessionApi.transition(session.value.id, 'in_progress')
      await loadAll()
      ElMessage.success('会话已开始')
    } catch (e) {
      submitError.value = e instanceof Error ? e.message : '开始会话失败'
    }
    return
  }
  await run((onDelta) => streamTurn(sessionId.value, { action: 'start' }, onDelta), {
    kind: 'start',
  })
}

function submitAnswer() {
  const content = answer.value.trim()
  if (!content) return
  void run(
    (onDelta) => streamTurn(sessionId.value, { action: 'answer', content }, onDelta),
    { kind: 'answer', content },
  )
}

async function finishInterview() {
  if (session.value === null) return
  try {
    await sessionApi.transition(session.value.id, 'completed')
    ElMessage.success(
      isInterviewer.value ? '面试已结束' : '面试已结束，可在会话列表查看评估报告',
    )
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

function handleOnline() {
  online.value = true
  void syncAfterInterrupt()
}

function handleOffline() {
  online.value = false
}

watch(
  sessionId,
  () => {
    initialized = false
    typewriter.reset()
    typingMessageId.value = null
    seenMessageId.value = 0
    loadError.value = null
    submitError.value = null
    pendingAction.value = null
    void loadAll().catch((e: unknown) => {
      loadError.value = e instanceof Error ? e.message : '加载面试数据失败'
      ElMessage.error(loadError.value)
    })
  },
  { immediate: true },
)

onMounted(() => {
  window.addEventListener('online', handleOnline)
  window.addEventListener('offline', handleOffline)
})

onUnmounted(() => {
  window.removeEventListener('online', handleOnline)
  window.removeEventListener('offline', handleOffline)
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
        <span v-if="session" class="timer" :class="{ active: timingRunning }">
          用时 {{ elapsedLabel }}
        </span>
      </template>
    </el-page-header>

    <el-alert
      v-if="!online"
      class="banner"
      type="warning"
      show-icon
      :closable="false"
      title="网络已断开，回答草稿会自动保存，恢复后可继续面试"
    />
    <el-alert
      v-if="loadError"
      class="banner"
      type="error"
      show-icon
      :closable="false"
      :title="`加载失败：${loadError}`"
    >
      <template #default>
        <el-button size="small" type="primary" :loading="reconnecting" @click="syncAfterInterrupt">
          重新连接
        </el-button>
      </template>
    </el-alert>
    <el-alert
      v-if="submitError"
      class="banner"
      type="error"
      show-icon
      :closable="false"
      :title="submitError"
    >
      <template #default>
        <div class="banner-actions">
          <el-button size="small" :loading="reconnecting" @click="syncAfterInterrupt">
            重新同步
          </el-button>
          <el-button v-if="pendingAction" size="small" type="primary" @click="retryPending">
            重试上次提交
          </el-button>
        </div>
      </template>
    </el-alert>

    <el-row :gutter="16" class="layout">
      <el-col :span="isInterviewer ? 16 : 24">
        <el-card shadow="never">
          <template #header>
            <div class="header">
              <span>对话</span>
              <div class="header-right">
                <el-button
                  v-if="typewriter.playing"
                  link
                  type="primary"
                  size="small"
                  @click="typewriter.skip()"
                >
                  跳过动画
                </el-button>
                <span class="hint">第 {{ session?.current_round ?? 0 }} 轮</span>
              </div>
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
              <p>
                {{ messageContent(message) }}
                <span
                  v-if="message.id === typingMessageId && typewriter.playing"
                  class="caret"
                />
              </p>
            </div>
            <div v-if="busy" class="message other thinking">
              <span class="meta">
                {{ ROLE_LABELS.interviewer }} · {{ streamPreview ? '实时生成中' : '正在思考' }}
              </span>
              <p v-if="streamPreview" class="stream-bubble">
                {{ streamPreview }}<span class="caret" />
              </p>
              <p v-else class="thinking-bubble">
                <span class="dots"><i class="dot" /><i class="dot" /><i class="dot" /></span>
                {{ pendingAction?.kind === 'answer' ? '正在评估回答并决定下一步提问…' : '正在生成面试问题…' }}
              </p>
            </div>
            <el-empty
              v-if="messages.length === 0 && !busy && !loadError"
              description="尚未开始提问"
              :image-size="70"
            />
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
              <el-button
                v-if="!isInterviewer && session?.status === 'completed'"
                type="primary"
                plain
                @click="router.push(`/report/${sessionId}`)"
              >
                查看评估报告
              </el-button>
              <span v-if="draftSavedAt" class="hint draft-hint">
                草稿已自动保存 {{ formatClockTime(draftSavedAt) }}
              </span>
            </div>
          </div>
        </el-card>
      </el-col>

      <el-col v-if="isInterviewer" :span="8">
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

.timer {
  margin-left: 12px;
  font-size: 13px;
  font-variant-numeric: tabular-nums;
  color: #909399;
}

.timer.active {
  color: #409eff;
  font-weight: 600;
}

.banner {
  margin-top: 12px;
}

.banner-actions {
  display: flex;
  gap: 8px;
  margin-top: 6px;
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

.header-right {
  display: flex;
  align-items: center;
  gap: 8px;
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
  white-space: pre-wrap;
}

.message.mine p {
  background: #ecf5ff;
}

.thinking-bubble {
  display: flex;
  align-items: center;
  gap: 8px;
  color: #606266;
}

.dots {
  display: inline-flex;
  align-items: center;
  gap: 3px;
}

.dot {
  display: inline-block;
  width: 5px;
  height: 5px;
  border-radius: 50%;
  background: #409eff;
  animation: pulse 1.2s infinite ease-in-out;
}

.dot:nth-child(2) {
  animation-delay: 0.2s;
}

.dot:nth-child(3) {
  animation-delay: 0.4s;
}

@keyframes pulse {
  0%,
  80%,
  100% {
    opacity: 0.25;
  }
  40% {
    opacity: 1;
  }
}

.caret {
  display: inline-block;
  width: 2px;
  height: 1em;
  margin-left: 2px;
  vertical-align: -0.15em;
  background: #409eff;
  animation: blink 0.9s steps(1) infinite;
}

@keyframes blink {
  50% {
    opacity: 0;
  }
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
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  margin-top: 10px;
}

.draft-hint {
  margin-left: auto;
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
