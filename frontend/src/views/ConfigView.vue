<script setup lang="ts">
import { onMounted, reactive, ref, watch } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'

import {
  positionApi,
  questionApi,
  templateApi,
  type Difficulty,
  type InterviewQuestion,
  type InterviewQuestionPayload,
  type InterviewTemplate,
  type JobPosition,
  type QuestionFilters,
  type ResourceStatus,
} from '@/api/config'
import { catalogApi } from '@/api/resume'

type TabKey = 'positions' | 'questions' | 'templates'

const activeTab = ref<TabKey>('positions')
const positions = ref<JobPosition[]>([])
const questions = ref<InterviewQuestion[]>([])
const templates = ref<InterviewTemplate[]>([])
const page = ref(1)
const pageSize = 20
const total = ref(0)
const questionFilters = reactive<QuestionFilters>({})
const categories = ref<string[]>([])
const loading = ref(false)
const dialogVisible = ref(false)
const bulkVisible = ref(false)
const bulkJson = ref('')
const editingId = ref<number | null>(null)

interface ConfigForm {
  code: string
  name: string
  description: string
  techStack: string
  category: string
  categoryL1: string
  capabilityDomain: string
  questionText: string
  referenceAnswer: string
  tags: string
  jobId: string
  difficulty: Difficulty
  status: ResourceStatus
  questionCount: number
  durationMinutes: number
}

const emptyForm = (): ConfigForm => ({
  code: '',
  name: '',
  description: '',
  techStack: '',
  category: 'general',
  categoryL1: '',
  capabilityDomain: '',
  questionText: '',
  referenceAnswer: '',
  tags: '',
  jobId: '',
  difficulty: 'medium',
  status: 'active',
  questionCount: 10,
  durationMinutes: 45,
})

const form = reactive<ConfigForm>(emptyForm())

function optionalJobId(): number | null {
  return form.jobId.trim() ? Number(form.jobId) : null
}

function splitList(value: string): string[] {
  return value
    .split(',')
    .map((item) => item.trim())
    .filter(Boolean)
}

async function load() {
  loading.value = true
  try {
    if (activeTab.value === 'positions') {
      const result = await positionApi.list(page.value, pageSize)
      positions.value = result.items
      total.value = result.total
    } else if (activeTab.value === 'questions') {
      const result = await questionApi.list(page.value, pageSize, questionFilters)
      questions.value = result.items
      total.value = result.total
    } else {
      const result = await templateApi.list(page.value, pageSize)
      templates.value = result.items
      total.value = result.total
    }
  } finally {
    loading.value = false
  }
}

function resetForm() {
  Object.assign(form, emptyForm())
}

function openCreate() {
  editingId.value = null
  resetForm()
  dialogVisible.value = true
}

function openEdit(row: JobPosition | InterviewQuestion | InterviewTemplate) {
  resetForm()
  editingId.value = row.id
  form.difficulty = row.difficulty
  if (activeTab.value === 'positions') {
    const item = row as JobPosition
    form.code = item.code
    form.name = item.name
    form.description = item.description
    form.techStack = item.tech_stack.join(',')
  } else if (activeTab.value === 'questions') {
    const item = row as InterviewQuestion
    form.category = item.category
    form.categoryL1 = item.category_l1
    form.capabilityDomain = item.capability_domain
    form.questionText = item.question_text
    form.referenceAnswer = item.reference_answer
    form.tags = item.tags.join(',')
    form.jobId = item.job_id === null ? '' : String(item.job_id)
    form.status = item.status
  } else {
    const item = row as InterviewTemplate
    form.name = item.name
    form.jobId = item.job_id === null ? '' : String(item.job_id)
    form.questionCount = item.question_count
    form.durationMinutes = item.duration_minutes
  }
  dialogVisible.value = true
}

async function submit() {
  try {
    if (activeTab.value === 'positions') {
      const payload = {
        name: form.name,
        description: form.description,
        tech_stack: splitList(form.techStack),
        difficulty: form.difficulty,
        ...(editingId.value === null ? { code: form.code } : {}),
      }
      if (editingId.value === null) await positionApi.create(payload)
      else await positionApi.update(editingId.value, payload)
    } else if (activeTab.value === 'questions') {
      const payload = {
        question_text: form.questionText,
        category: form.category,
        category_l1: form.categoryL1.trim() || undefined,
        capability_domain: form.capabilityDomain,
        reference_answer: form.referenceAnswer,
        tags: splitList(form.tags),
        difficulty: form.difficulty,
        status: form.status,
        job_id: optionalJobId(),
      }
      if (editingId.value === null) await questionApi.create(payload)
      else await questionApi.update(editingId.value, payload)
    } else {
      const payload = {
        name: form.name,
        job_id: optionalJobId(),
        difficulty: form.difficulty,
        question_count: form.questionCount,
        duration_minutes: form.durationMinutes,
      }
      if (editingId.value === null) await templateApi.create(payload)
      else await templateApi.update(editingId.value, payload)
    }
    ElMessage.success('保存成功')
    dialogVisible.value = false
    await load()
  } catch (e) {
    ElMessage.error(e instanceof Error ? e.message : '保存失败')
  }
}

async function remove(id: number) {
  try {
    await ElMessageBox.confirm('确认删除该记录？', '提示', { type: 'warning' })
  } catch {
    return
  }
  try {
    if (activeTab.value === 'positions') await positionApi.remove(id)
    else if (activeTab.value === 'questions') await questionApi.remove(id)
    else await templateApi.remove(id)
    ElMessage.success('删除成功')
    await load()
  } catch (e) {
    ElMessage.error(e instanceof Error ? e.message : '删除失败')
  }
}

async function submitBulk() {
  try {
    const parsed: unknown = JSON.parse(bulkJson.value)
    if (!Array.isArray(parsed)) {
      ElMessage.error('请粘贴题目 JSON 数组')
      return
    }
    const result = await questionApi.bulkCreate(parsed as InterviewQuestionPayload[])
    ElMessage.success(
      `新增 ${result.created} 道，跳过重复 ${result.skipped} 道，向量同步 ${result.synced} 道`
    )
    bulkVisible.value = false
    bulkJson.value = ''
    await load()
  } catch (e) {
    ElMessage.error(e instanceof Error ? e.message : '批量导入失败')
  }
}

watch(activeTab, () => {
  page.value = 1
  void load()
})
watch(questionFilters, () => {
  page.value = 1
  void load()
}, { deep: true })
onMounted(async () => {
  categories.value = [...new Set((await catalogApi.list()).map((item) => item.category_l1))]
  await load()
})
</script>

<template>
  <main class="page">
    <el-card shadow="never">
      <template #header>
        <div class="header">
          <span>岗位与面试配置</span>
          <el-button type="primary" size="small" @click="openCreate">新增</el-button>
        </div>
      </template>

      <el-tabs v-model="activeTab">
        <el-tab-pane label="岗位" name="positions">
          <el-table v-loading="loading" :data="positions" border>
            <el-table-column prop="code" label="编码" width="140" />
            <el-table-column prop="name" label="名称" />
            <el-table-column prop="difficulty" label="难度" width="100" />
            <el-table-column prop="status" label="状态" width="100" />
            <el-table-column label="能力域">
              <template #default="{ row }">{{ row.tech_stack.join('、') }}</template>
            </el-table-column>
            <el-table-column label="操作" width="150">
              <template #default="{ row }">
                <el-button link type="primary" @click="openEdit(row as JobPosition)">编辑</el-button>
                <el-button link type="danger" @click="remove(row.id)">删除</el-button>
              </template>
            </el-table-column>
          </el-table>
        </el-tab-pane>

        <el-tab-pane label="题库" name="questions">
          <div class="question-filters">
            <el-select
              v-model="questionFilters.category_l1"
              clearable
              placeholder="全部行业"
              class="category-filter"
            >
              <el-option v-for="item in categories" :key="item" :label="item" :value="item" />
            </el-select>
            <el-select
              v-model="questionFilters.status"
              clearable
              placeholder="全部状态"
              class="status-filter"
            >
              <el-option label="启用" value="active" />
              <el-option label="归档" value="archived" />
            </el-select>
            <el-input
              v-model="questionFilters.keyword"
              clearable
              placeholder="题干关键词"
              class="keyword-filter"
            />
            <el-button type="primary" size="small" @click="bulkVisible = true">批量导入</el-button>
          </div>
          <el-table v-loading="loading" :data="questions" border>
            <el-table-column prop="category_l1" label="行业" width="130" />
            <el-table-column prop="capability_domain" label="能力域" width="180" show-overflow-tooltip />
            <el-table-column prop="question_text" label="题目" show-overflow-tooltip />
            <el-table-column prop="difficulty" label="难度" width="90" />
            <el-table-column prop="status" label="状态" width="90" />
            <el-table-column prop="source" label="来源" width="90" />
            <el-table-column prop="job_id" label="岗位 ID" width="90" />
            <el-table-column label="操作" width="150">
              <template #default="{ row }">
                <el-button link type="primary" @click="openEdit(row as InterviewQuestion)">编辑</el-button>
                <el-button link type="danger" @click="remove(row.id)">删除</el-button>
              </template>
            </el-table-column>
          </el-table>
        </el-tab-pane>

        <el-tab-pane label="面试模板" name="templates">
          <el-table v-loading="loading" :data="templates" border>
            <el-table-column prop="name" label="名称" />
            <el-table-column prop="difficulty" label="难度" width="100" />
            <el-table-column prop="question_count" label="题量" width="100" />
            <el-table-column prop="duration_minutes" label="时长(分钟)" width="120" />
            <el-table-column label="操作" width="150">
              <template #default="{ row }">
                <el-button link type="primary" @click="openEdit(row as InterviewTemplate)">编辑</el-button>
                <el-button link type="danger" @click="remove(row.id)">删除</el-button>
              </template>
            </el-table-column>
          </el-table>
        </el-tab-pane>
      </el-tabs>

      <el-pagination
        v-model:current-page="page"
        class="pager"
        layout="prev, pager, next, total"
        :page-size="pageSize"
        :total="total"
        @current-change="load"
      />
    </el-card>

    <el-dialog v-model="dialogVisible" :title="editingId === null ? '新增' : '编辑'" width="520px">
      <el-form :model="form" label-width="100px">
        <template v-if="activeTab === 'positions'">
          <el-form-item label="编码" required>
            <el-input v-model="form.code" :disabled="editingId !== null" />
          </el-form-item>
          <el-form-item label="名称" required><el-input v-model="form.name" /></el-form-item>
          <el-form-item label="描述"><el-input v-model="form.description" type="textarea" /></el-form-item>
          <el-form-item label="能力域"><el-input v-model="form.techStack" placeholder="逗号分隔，如：财务分析、估值建模" /></el-form-item>
        </template>
        <template v-else-if="activeTab === 'questions'">
          <el-form-item label="题目" required>
            <el-input v-model="form.questionText" type="textarea" />
          </el-form-item>
          <el-form-item label="行业">
            <el-select v-model="form.categoryL1" clearable placeholder="按分类自动推断">
              <el-option v-for="item in categories" :key="item" :label="item" :value="item" />
            </el-select>
          </el-form-item>
          <el-form-item label="能力域">
            <el-input v-model="form.capabilityDomain" placeholder="如：估值建模、财务分析" />
          </el-form-item>
          <el-form-item label="分类"><el-input v-model="form.category" /></el-form-item>
          <el-form-item label="状态">
            <el-select v-model="form.status">
              <el-option label="启用" value="active" />
              <el-option label="归档" value="archived" />
            </el-select>
          </el-form-item>
          <el-form-item label="参考答案">
            <el-input v-model="form.referenceAnswer" type="textarea" />
          </el-form-item>
          <el-form-item label="标签"><el-input v-model="form.tags" placeholder="逗号分隔" /></el-form-item>
          <el-form-item label="岗位 ID"><el-input v-model="form.jobId" /></el-form-item>
        </template>
        <template v-else>
          <el-form-item label="名称" required><el-input v-model="form.name" /></el-form-item>
          <el-form-item label="岗位 ID"><el-input v-model="form.jobId" /></el-form-item>
          <el-form-item label="题量">
            <el-input-number v-model="form.questionCount" :min="1" :max="100" />
          </el-form-item>
          <el-form-item label="时长(分钟)">
            <el-input-number v-model="form.durationMinutes" :min="5" :max="240" />
          </el-form-item>
        </template>
        <el-form-item label="难度">
          <el-select v-model="form.difficulty">
            <el-option label="简单" value="easy" />
            <el-option label="中等" value="medium" />
            <el-option label="困难" value="hard" />
          </el-select>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" @click="submit">保存</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="bulkVisible" title="批量导入题目（管理员）" width="620px">
      <p class="hint">粘贴 JSON 数组；重复题干会自动跳过，来源标记为 llm。</p>
      <el-input
        v-model="bulkJson"
        type="textarea"
        :rows="12"
        placeholder='[{"question_text":"...","category_l1":"金融财会","capability_domain":"估值建模","difficulty":"medium"}]'
      />
      <template #footer>
        <el-button @click="bulkVisible = false">取消</el-button>
        <el-button type="primary" @click="submitBulk">导入</el-button>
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

.question-filters {
  display: flex;
  gap: 8px;
  margin-bottom: 12px;
}

.category-filter {
  width: 170px;
}

.status-filter {
  width: 120px;
}

.keyword-filter {
  width: 200px;
}

.hint {
  margin: 0 0 8px;
  color: var(--el-text-color-secondary);
  font-size: 13px;
}
</style>
