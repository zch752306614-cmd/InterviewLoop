<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import type { UploadFile } from 'element-plus'

import { resumeApi, type ResumeRead } from '@/api/resume'
import { profileApi, type ResumeProfileRead } from '@/api/planning'

const resumes = ref<ResumeRead[]>([])
const loading = ref(false)
const page = ref(1)
const pageSize = 20
const total = ref(0)
const textVisible = ref(false)
const detailVisible = ref(false)
const detailText = ref('')
const uploading = ref(false)
const profileVisible = ref(false)
const profileLoading = ref(false)
const profile = ref<ResumeProfileRead | null>(null)
const profileResumeId = ref(0)
const profileTitle = ref('')

const profileGroups = computed(() => {
  const data = profile.value?.profile
  return [
    { label: '技能栈', values: data?.skills ?? [] },
    { label: '项目经历', values: data?.projects ?? [] },
    { label: '可深挖亮点', values: data?.highlights ?? [] },
    { label: '待追问疑点', values: data?.risks ?? [] },
  ]
})

const textForm = reactive({ title: '', raw_text: '' })

async function load() {
  loading.value = true
  try {
    const result = await resumeApi.list(page.value, pageSize)
    resumes.value = result.items
    total.value = result.total
  } finally {
    loading.value = false
  }
}

async function createText() {
  if (textForm.raw_text.trim().length < 20) {
    ElMessage.warning('简历正文至少 20 个字符')
    return
  }
  try {
    await resumeApi.createText({
      title: textForm.title.trim(),
      raw_text: textForm.raw_text.trim(),
    })
    ElMessage.success('简历已保存')
    textVisible.value = false
    textForm.title = ''
    textForm.raw_text = ''
    await load()
  } catch (e) {
    ElMessage.error(e instanceof Error ? e.message : '保存失败')
  }
}

async function handleFileChange(file: UploadFile) {
  if (!file.raw) return
  uploading.value = true
  try {
    await resumeApi.uploadPdf(file.raw)
    ElMessage.success('PDF 简历已解析')
    await load()
  } catch (e) {
    ElMessage.error(e instanceof Error ? e.message : '上传失败')
  } finally {
    uploading.value = false
  }
}

async function showDetail(row: ResumeRead) {
  try {
    const detail = await resumeApi.detail(row.id)
    detailText.value = detail.raw_text
    detailVisible.value = true
  } catch (e) {
    ElMessage.error(e instanceof Error ? e.message : '读取失败')
  }
}

async function remove(row: ResumeRead) {
  try {
    await resumeApi.remove(row.id)
    ElMessage.success('已删除')
    await load()
  } catch (e) {
    ElMessage.error(e instanceof Error ? e.message : '删除失败')
  }
}

async function openProfile(row: ResumeRead) {
  profileResumeId.value = row.id
  profileTitle.value = row.title
  profileVisible.value = true
  profile.value = null
  try {
    profile.value = await profileApi.get(row.id)
  } catch {
    // 尚未抽取时保持空态，由「生成结构化简历」按钮触发
  }
}

async function extractProfile(force: boolean) {
  profileLoading.value = true
  try {
    profile.value = await profileApi.extract(profileResumeId.value, force)
    ElMessage.success(force ? '已重新抽取' : '结构化抽取完成')
  } catch (e) {
    ElMessage.error(e instanceof Error ? e.message : '抽取失败，请稍后重试')
  } finally {
    profileLoading.value = false
  }
}

onMounted(load)
</script>

<template>
  <main class="page">
    <el-card shadow="never">
      <template #header>
        <div class="header">
          <span>我的简历</span>
          <div class="actions">
            <el-button size="small" @click="textVisible = true">粘贴文本</el-button>
            <el-upload
              :auto-upload="false"
              accept=".pdf"
              :limit="1"
              :show-file-list="false"
              :on-change="handleFileChange"
            >
              <el-button v-loading="uploading" type="primary" size="small">上传 PDF</el-button>
            </el-upload>
          </div>
        </div>
      </template>

      <el-alert
        type="info"
        :closable="false"
        title="创建面试必须选择一份简历与一个标准岗位；PDF 仅支持带文本层的文件，扫描件请改用纯文本粘贴"
        class="notice"
      />

      <el-table v-loading="loading" :data="resumes" border>
        <el-table-column prop="id" label="ID" width="80" />
        <el-table-column prop="title" label="简历名称" />
        <el-table-column label="来源" width="100">
          <template #default="{ row }">{{ row.source_type === 'pdf' ? 'PDF' : '文本' }}</template>
        </el-table-column>
        <el-table-column prop="page_count" label="页数" width="80" />
        <el-table-column prop="text_length" label="文本长度" width="110" />
        <el-table-column prop="created_at" label="创建时间" width="180" />
        <el-table-column label="操作" width="240">
          <template #default="{ row }">
            <el-button link type="primary" @click="showDetail(row as ResumeRead)">查看</el-button>
            <el-button link type="primary" @click="openProfile(row as ResumeRead)">结构化</el-button>
            <el-button link type="danger" @click="remove(row as ResumeRead)">删除</el-button>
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

    <el-dialog v-model="textVisible" title="粘贴纯文本简历" width="600px">
      <el-form :model="textForm" label-width="90px">
        <el-form-item label="简历名称">
          <el-input v-model="textForm.title" placeholder="留空则默认为「文本简历」" />
        </el-form-item>
        <el-form-item label="简历正文" required>
          <el-input
            v-model="textForm.raw_text"
            type="textarea"
            :rows="12"
            maxlength="20000"
            show-word-limit
            placeholder="粘贴简历全文，至少 20 个字符"
          />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="textVisible = false">取消</el-button>
        <el-button type="primary" @click="createText">保存</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="detailVisible" title="简历正文" width="660px">
      <pre class="detail-text">{{ detailText }}</pre>
    </el-dialog>

    <el-dialog v-model="profileVisible" :title="`结构化简历 · ${profileTitle}`" width="700px">
      <template v-if="profile">
        <el-alert type="info" :closable="false" class="notice">
          模板 {{ profile.prompt_code }} · {{ profile.provider }} / {{ profile.model }} ·
          {{ profile.latency_ms }} ms
        </el-alert>
        <p class="summary">{{ profile.profile.summary || '（无摘要）' }}</p>
        <div class="profile-grid">
          <div><span>经验年限</span>{{ profile.profile.years_of_experience ?? '未识别' }} 年</div>
          <div><span>学历背景</span>{{ profile.profile.education || '未填写' }}</div>
        </div>
        <div v-for="group in profileGroups" :key="group.label" class="tag-group">
          <span class="tag-label">{{ group.label }}</span>
          <el-tag v-for="tag in group.values" :key="tag" size="small" class="tag">{{
            tag
          }}</el-tag>
          <span v-if="group.values.length === 0" class="empty">无</span>
        </div>
      </template>
      <el-empty v-else description="尚未做结构化抽取" :image-size="70" />
      <template #footer>
        <el-button @click="profileVisible = false">关闭</el-button>
        <el-button
          v-loading="profileLoading"
          type="primary"
          @click="extractProfile(profile !== null)"
        >
          {{ profile ? '重新抽取' : '生成结构化简历' }}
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

.actions {
  display: flex;
  gap: 8px;
}

.notice {
  margin-bottom: 16px;
}

.pager {
  margin-top: 16px;
  justify-content: flex-end;
}

.detail-text {
  max-height: 420px;
  overflow-y: auto;
  white-space: pre-wrap;
  word-break: break-word;
  font-size: 13px;
  line-height: 1.7;
}

.summary {
  margin: 0 0 12px;
  font-size: 14px;
  line-height: 1.7;
}

.profile-grid {
  display: flex;
  gap: 32px;
  font-size: 13px;
  margin-bottom: 12px;
}

.profile-grid span {
  color: #909399;
  margin-right: 8px;
}

.tag-group {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
  margin: 8px 0;
}

.tag-label {
  width: 96px;
  font-size: 13px;
  color: #909399;
}

.tag {
  margin: 2px 0;
}

.empty {
  font-size: 13px;
  color: #c0c4cc;
}
</style>
