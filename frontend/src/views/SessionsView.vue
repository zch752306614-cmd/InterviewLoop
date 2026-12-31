<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { RouterLink, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'

import {
  sessionApi,
  type MessageRead,
  type MessageRole,
  type SessionRead,
  type SessionStatus,
} from '@/api/session'
import { catalogApi, resumeApi, type JobCatalogRead, type ResumeRead } from '@/api/resume'
import { planApi, type PlanItemRead, type PlanItemStatus, type PlanRead } from '@/api/planning'
import { useUserStore } from '@/stores/user'

const router = useRouter()
const userStore = useUserStore()
const isInterviewer = computed(() => userStore.isInterviewer)

const STATUS_LABELS: Record<SessionStatus, string> = {
  created: '待开始',
  in_progress: '进行中',
  paused: '已暂停',
  completed: '已完成',
  cancelled: '已取消',
}

const TRANSITIONS: Record<SessionStatus, SessionStatus[]> = {
  created: ['in_progress', 'cancelled'],
  in_progress: ['paused', 'completed', 'cancelled'],
  paused: ['in_progress', 'completed', 'cancelled'],
  completed: [],
  cancelled: [],
}

const sessions = ref<SessionRead[]>([])
const loading = ref(false)
const page = ref(1)
const pageSize = 20
const total = ref(0)
const createVisible = ref(false)
const messageVisible = ref(false)
const activeSession = ref<SessionRead | null>(null)
const messages = ref<MessageRead[]>([])
const cachedStatus = ref<string | null>(null)
const catalogs = ref<JobCatalogRead[]>([])
const resumes = ref<ResumeRead[]>([])
const planVisible = ref(false)
const planLoading = ref(false)
const plan = ref<PlanRead | null>(null)
const planSession = ref<SessionRead | null>(null)

const ITEM_STATUS_LABELS: Record<PlanItemStatus, string> = {
  pending: '待考察',
  done: '已完成',
  skipped: '已跳过',
}

const createForm = reactive({
  title: '',
  resumeId: null as number | null,
  catalogId: null as number | null,
  templateId: '',
  questionCount: 10,
})
const messageForm = reactive<{ role: MessageRole; content: string }>({
  role: 'candidate',
  content: '',
})

function optionalNumber(value: string): number | null {
  return value.trim() ? Number(value) : null
}

function catalogName(id: number): string {
  return catalogs.value.find((item) => item.id === id)?.name ?? `岗位 #${id}`
}

async function loadOptions() {
  const [catalogResult, resumeResult] = await Promise.all([
    catalogApi.list(),
    resumeApi.list(1, 100),
  ])
  catalogs.value = catalogResult
  resumes.value = resumeResult.items
}

async function load() {
  loading.value = true
  try {
    const result = await sessionApi.list(page.value, pageSize)
    sessions.value = result.items
    total.value = result.total
  } finally {
    loading.value = false
  }
}

async function createSession() {
  if (createForm.resumeId === null || createForm.catalogId === null) {
    ElMessage.warning('请先选择简历与面试岗位')
    return
  }
  try {
    await sessionApi.create({
      title: createForm.title,
      resume_id: createForm.resumeId,
      catalog_id: createForm.catalogId,
      template_id: optionalNumber(createForm.templateId),
      planned_question_count: createForm.questionCount,
    })
    ElMessage.success('创建成功')
    createVisible.value = false
    createForm.title = ''
    await load()
  } catch (e) {
    ElMessage.error(e instanceof Error ? e.message : '创建失败')
  }
}

async function transition(row: SessionRead, target: SessionStatus) {
  try {
    await sessionApi.transition(row.id, target)
    ElMessage.success(`状态已更新为${STATUS_LABELS[target]}`)
    await load()
  } catch (e) {
    ElMessage.error(e instanceof Error ? e.message : '状态更新失败')
  }
}

async function openMessages(row: SessionRead) {
  activeSession.value = row
  messageVisible.value = true
  await loadMessages()
}

async function loadMessages() {
  if (activeSession.value === null) return
  const result = await sessionApi.listMessages(activeSession.value.id, 1, 100)
  messages.value = result.items
  cachedStatus.value = (await sessionApi.cachedStatus(activeSession.value.id)).cached_status
}

async function sendMessage() {
  if (activeSession.value === null || !messageForm.content.trim()) return
  try {
    await sessionApi.appendMessage(activeSession.value.id, { ...messageForm })
    messageForm.content = ''
    await loadMessages()
    await load()
  } catch (e) {
    ElMessage.error(e instanceof Error ? e.message : '发送失败')
  }
}

async function openPlan(row: SessionRead) {
  planSession.value = row
  planVisible.value = true
  plan.value = null
  try {
    plan.value = await planApi.get(row.id)
  } catch {
    // 尚未生成时保持空态，由「生成面试计划」按钮触发
  }
}

async function generatePlan() {
  if (planSession.value === null) return
  planLoading.value = true
  try {
    plan.value = await planApi.generate(planSession.value.id)
    ElMessage.success(plan.value.items.length ? '面试计划已生成' : '计划已生成但无考察项')
  } catch (e) {
    ElMessage.error(e instanceof Error ? e.message : '生成失败，请稍后重试')
  } finally {
    planLoading.value = false
  }
}

async function setItemStatus(item: PlanItemRead, status: PlanItemStatus) {
  if (planSession.value === null || plan.value === null) return
  try {
    const updated = await planApi.updateItem(planSession.value.id, item.id, status)
    plan.value.items = plan.value.items.map((row) => (row.id === updated.id ? updated : row))
  } catch (e) {
    ElMessage.error(e instanceof Error ? e.message : '状态更新失败')
  }
}

onMounted(async () => {
  // 刷新页面时先恢复角色，避免面试官端首屏短暂缺失归属列与管理操作
  if (!userStore.currentUser) await userStore.loadCurrentUser()
  await Promise.all([load(), loadOptions()])
})
</script>

<template>
  <main class="page">
    <el-card v-if="userStore.currentUser" shadow="never">
      <template #header>
        <div class="header">
          <span>面试会话</span>
          <el-button type="primary" size="small" @click="createVisible = true">创建任务</el-button>
        </div>
      </template>

      <el-table v-loading="loading" :data="sessions" border>
        <el-table-column prop="id" label="ID" width="80" />
        <el-table-column prop="title" label="标题" min-width="160" />
        <el-table-column v-if="isInterviewer" label="归属用户" width="100">
          <template #default="{ row }">#{{ row.user_id }}</template>
        </el-table-column>
        <el-table-column label="岗位" width="160">
          <template #default="{ row }">{{ catalogName((row as SessionRead).catalog_id) }}</template>
        </el-table-column>
        <el-table-column label="状态" width="110">
          <template #default="{ row }">{{ STATUS_LABELS[row.status as SessionStatus] }}</template>
        </el-table-column>
        <el-table-column label="进度" width="110">
          <template #default="{ row }">
            {{ row.current_round }}/{{ row.planned_question_count }}
          </template>
        </el-table-column>
        <el-table-column prop="created_at" label="创建时间" width="180" />
        <el-table-column label="操作" min-width="200">
          <template #default="{ row }">
            <el-button link type="success" @click="router.push(`/interview/${(row as SessionRead).id}`)">
              进入面试
            </el-button>
            <el-button
              v-for="target in isInterviewer ? TRANSITIONS[row.status as SessionStatus] : []"
              :key="target"
              link
              type="primary"
              @click="transition(row as SessionRead, target)"
            >
              {{ STATUS_LABELS[target] }}
            </el-button>
            <template v-if="isInterviewer">
              <el-button link type="primary" @click="openPlan(row as SessionRead)">计划</el-button>
              <el-button link @click="openMessages(row as SessionRead)">对话</el-button>
              <el-button
                v-if="row.candidate_key"
                link
                type="info"
                @click="
                  router.push({ path: '/comparison', query: { candidate_key: row.candidate_key } })
                "
              >
                对比
              </el-button>
            </template>
            <el-button
              v-if="row.status === 'completed'"
              link
              type="warning"
              @click="router.push(`/report/${(row as SessionRead).id}`)"
            >
              {{ isInterviewer ? '报告' : '查看报告' }}
            </el-button>
          </template>
        </el-table-column>
      </el-table>

      <el-pagination
        v-model:current-page="page"
        class="pager"
        layout="prev, pager, next, total"
        :page-size="pageSize"
        :total="total"
        @current-change="load"
      />
    </el-card>

    <el-dialog v-model="createVisible" title="创建面试任务" width="540px">
      <el-form :model="createForm" label-width="100px">
        <el-form-item label="标题" required><el-input v-model="createForm.title" /></el-form-item>
        <el-form-item label="标准岗位" required>
          <el-select v-model="createForm.catalogId" filterable placeholder="选择面试岗位" class="field">
            <el-option-group
              v-for="group in [...new Set(catalogs.map((item) => item.category_l1))]"
              :key="group"
              :label="group"
            >
              <el-option
                v-for="item in catalogs.filter((row) => row.category_l1 === group)"
                :key="item.id"
                :label="`${item.category_l2} / ${item.name}`"
                :value="item.id"
              />
            </el-option-group>
          </el-select>
        </el-form-item>
        <el-form-item label="简历" required>
          <el-select v-model="createForm.resumeId" filterable placeholder="选择简历" class="field">
            <el-option
              v-for="item in resumes"
              :key="item.id"
              :label="`#${item.id} ${item.title}`"
              :value="item.id"
            />
          </el-select>
          <RouterLink to="/resumes" class="link">去上传简历</RouterLink>
        </el-form-item>
        <el-form-item label="模板 ID"><el-input v-model="createForm.templateId" /></el-form-item>
        <el-form-item label="计划题量">
          <el-input-number v-model="createForm.questionCount" :min="1" :max="100" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="createVisible = false">取消</el-button>
        <el-button type="primary" @click="createSession">创建</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="messageVisible" title="对话历史" width="660px">
      <p class="hint">
        会话 #{{ activeSession?.id }} · 数据库状态 {{ activeSession?.status }} · Redis 缓存
        {{ cachedStatus ?? '无' }}
      </p>
      <div class="message-list">
        <div v-for="message in messages" :key="message.id" class="message">
          <span class="role">{{ message.role }} · 第 {{ message.round_no }} 轮</span>
          <p>{{ message.content }}</p>
        </div>
        <el-empty v-if="messages.length === 0" description="暂无对话" :image-size="60" />
      </div>
      <div class="composer">
        <el-select v-model="messageForm.role" class="role-select">
          <el-option label="候选人" value="candidate" />
          <el-option label="面试官" value="interviewer" />
        </el-select>
        <el-input v-model="messageForm.content" placeholder="输入消息内容" @keyup.enter="sendMessage" />
        <el-button type="primary" @click="sendMessage">发送</el-button>
      </div>
    </el-dialog>

    <el-dialog
      v-model="planVisible"
      :title="`面试计划 · 会话 #${planSession?.id ?? ''}`"
      width="900px"
    >
      <template v-if="plan">
        <el-alert type="info" :closable="false" class="notice">
          模板 {{ plan.prompt_code }} · {{ plan.provider }} / {{ plan.model }} ·
          {{ plan.items.length }} 个考察维度
        </el-alert>
        <p class="plan-summary">{{ plan.summary || '（无摘要）' }}</p>
        <el-table :data="plan.items" border size="small" max-height="420">
          <el-table-column prop="seq" label="#" width="50" />
          <el-table-column prop="dimension" label="考察维度" width="160" />
          <el-table-column prop="target_question" label="目标问题" />
          <el-table-column label="技能标签" width="180">
            <template #default="{ row }">
              <el-tag
                v-for="tag in (row as PlanItemRead).skill_tags"
                :key="tag"
                size="small"
                class="tag"
                >{{ tag }}</el-tag
              >
            </template>
          </el-table-column>
          <el-table-column label="状态" width="170">
            <template #default="{ row }">
              <el-select
                :model-value="(row as PlanItemRead).status"
                size="small"
                @change="(value: PlanItemStatus) => setItemStatus(row as PlanItemRead, value)"
              >
                <el-option
                  v-for="(label, value) in ITEM_STATUS_LABELS"
                  :key="value"
                  :label="label"
                  :value="value"
                />
              </el-select>
            </template>
          </el-table-column>
        </el-table>
      </template>
      <el-empty v-else description="尚未生成面试计划" :image-size="70" />
      <template #footer>
        <el-button @click="planVisible = false">关闭</el-button>
        <el-button v-loading="planLoading" type="primary" @click="generatePlan">
          {{ plan ? '重新生成' : '生成面试计划' }}
        </el-button>
      </template>
    </el-dialog>
  </main>
</template>

<style scoped>
.page {
  max-width: 1080px;
  margin: 32px auto;
  padding: 0 24px;
}

.header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-weight: 600;
}

.pager {
  margin-top: 16px;
  justify-content: flex-end;
}

.hint {
  margin: 0 0 12px;
  font-size: 13px;
  color: #909399;
}

.message-list {
  max-height: 320px;
  overflow-y: auto;
  border: 1px solid var(--color-border);
  border-radius: 4px;
  padding: 12px;
}

.message {
  margin-bottom: 12px;
}

.role {
  font-size: 12px;
  color: #909399;
}

.message p {
  margin: 4px 0 0;
  font-size: 14px;
}

.composer {
  display: flex;
  gap: 8px;
  margin-top: 12px;
}

.role-select {
  width: 130px;
}

.field {
  width: 100%;
}

.link {
  margin-left: 8px;
  font-size: 12px;
}

.notice {
  margin-bottom: 12px;
}

.plan-summary {
  margin: 0 0 12px;
  font-size: 14px;
  line-height: 1.7;
}

.tag {
  margin: 2px;
}
</style>
