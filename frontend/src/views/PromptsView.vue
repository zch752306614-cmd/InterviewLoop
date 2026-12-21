<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'

import { promptApi, type PromptTemplateRead } from '@/api/planning'
import { useUserStore } from '@/stores/user'

const store = useUserStore()
const isAdmin = computed(() => store.currentUser?.role === 'admin')
const templates = ref<PromptTemplateRead[]>([])
const loading = ref(false)
const editVisible = ref(false)
const saving = ref(false)
const editing = ref<PromptTemplateRead | null>(null)
const form = reactive({
  name: '',
  system_prompt: '',
  user_template: '',
  status: 'active' as 'active' | 'archived',
})

async function load() {
  loading.value = true
  try {
    templates.value = await promptApi.list()
  } finally {
    loading.value = false
  }
}

function openEdit(row: PromptTemplateRead) {
  editing.value = row
  form.name = row.name
  form.system_prompt = row.system_prompt
  form.user_template = row.user_template
  form.status = row.status
  editVisible.value = true
}

async function save() {
  if (editing.value === null) return
  saving.value = true
  try {
    await promptApi.update(editing.value.code, { ...form })
    ElMessage.success('模板已更新，版本自动加一')
    editVisible.value = false
    await load()
  } catch (e) {
    ElMessage.error(e instanceof Error ? e.message : '保存失败')
  } finally {
    saving.value = false
  }
}

onMounted(load)
</script>

<template>
  <main class="page">
    <el-card shadow="never">
      <template #header>
        <div class="header"><span>Prompt 模板</span></div>
      </template>

      <el-alert
        type="info"
        :closable="false"
        class="notice"
        title="模板随代码入库并版本化；管理员修改后版本自动加一，内置 seed 不会覆盖已修改的版本。占位符使用双花括号包裹的大写键名。"
      />

      <el-table v-loading="loading" :data="templates" border>
        <el-table-column prop="code" label="编码" width="180" />
        <el-table-column prop="name" label="名称" width="170" />
        <el-table-column prop="scene" label="场景" width="170" />
        <el-table-column prop="version" label="版本" width="80" />
        <el-table-column label="状态" width="100">
          <template #default="{ row }">
            {{ (row as PromptTemplateRead).status === 'active' ? '启用' : '停用' }}
          </template>
        </el-table-column>
        <el-table-column label="来源" width="100">
          <template #default="{ row }">
            {{ (row as PromptTemplateRead).is_builtin ? '内置' : '自定义' }}
          </template>
        </el-table-column>
        <el-table-column label="操作" width="100">
          <template #default="{ row }">
            <el-button v-if="isAdmin" link type="primary" @click="openEdit(row as PromptTemplateRead)">
              编辑
            </el-button>
            <span v-else class="readonly">只读</span>
          </template>
        </el-table-column>
      </el-table>
    </el-card>

    <el-dialog v-model="editVisible" :title="`编辑模板 · ${editing?.code ?? ''}`" width="760px">
      <el-form :model="form" label-width="110px">
        <el-form-item label="名称"><el-input v-model="form.name" /></el-form-item>
        <el-form-item label="状态">
          <el-select v-model="form.status">
            <el-option label="启用" value="active" />
            <el-option label="停用" value="archived" />
          </el-select>
        </el-form-item>
        <el-form-item label="系统提示词">
          <el-input v-model="form.system_prompt" type="textarea" :rows="8" />
        </el-form-item>
        <el-form-item label="用户模板">
          <el-input v-model="form.user_template" type="textarea" :rows="6" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="editVisible = false">取消</el-button>
        <el-button v-loading="saving" type="primary" @click="save">保存</el-button>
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
  font-weight: 600;
}

.notice {
  margin-bottom: 16px;
}

.readonly {
  font-size: 12px;
  color: #909399;
}
</style>
