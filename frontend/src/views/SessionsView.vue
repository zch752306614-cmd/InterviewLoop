<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { RouterLink } from 'vue-router'
import { ElMessage } from 'element-plus'

import {
  sessionApi,
  type MessageRead,
  type MessageRole,
  type SessionRead,
  type SessionStatus,
} from '@/api/session'
import { catalogApi, resumeApi, type JobCatalogRead, type ResumeRead } from '@/api/resume'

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

onMounted(() => {
  void load()
  void loadOptions()
})
</script>

<template>
  <main class="page">
    <el-card shadow="never">
      <template #header>
        <div class="header">
          <span>面试会话</span>
          <el-button type="primary" size="small" @click="createVisible = true">创建任务</el-button>
        </div>
      </template>

      <el-table v-loading="loading" :data="sessions" border>
        <el-table-column prop="id" label="ID" width="80" />
        <el-table-column prop="title" label="标题" />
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
        <el-table-column label="操作" width="320">
          <template #default="{ row }">
            <el-button
              v-for="target in TRANSITIONS[row.status as SessionStatus]"
              :key="target"
              link
              type="primary"
              @click="transition(row as SessionRead, target)"
            >
              {{ STATUS_LABELS[target] }}
            </el-button>
            <el-button link @click="openMessages(row as SessionRead)">对话</el-button>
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
</style>
