<script setup lang="ts">
import { reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import type { FormInstance, FormRules } from 'element-plus'

import { useUserStore } from '@/stores/user'

type TabName = 'login' | 'register'

const router = useRouter()
const store = useUserStore()
const activeTab = ref<TabName>('login')
const loading = ref(false)
const error = ref('')
const loginFormRef = ref<FormInstance>()
const registerFormRef = ref<FormInstance>()

const loginForm = reactive({ username: '', password: '' })
const registerForm = reactive({ username: '', email: '', password: '', full_name: '' })

const commonUsernameRules = [
  { required: true, message: '请输入用户名', trigger: 'blur' },
  { min: 3, max: 64, message: '长度 3 到 64 个字符', trigger: 'blur' },
  { pattern: /^[A-Za-z0-9_]+$/, message: '仅支持字母、数字、下划线', trigger: 'blur' },
]
const commonPasswordRules = [
  { required: true, message: '请输入密码', trigger: 'blur' },
  { min: 8, max: 72, message: '长度 8 到 72 个字符', trigger: 'blur' },
]

const loginRules: FormRules = {
  username: commonUsernameRules,
  password: commonPasswordRules,
}
const registerRules: FormRules = {
  username: commonUsernameRules,
  email: [
    { required: true, message: '请输入邮箱', trigger: 'blur' },
    { type: 'email', message: '邮箱格式不正确', trigger: 'blur' },
  ],
  password: commonPasswordRules,
}

async function submitLogin() {
  await loginFormRef.value?.validate()
  loading.value = true
  error.value = ''
  try {
    await store.login({ ...loginForm })
    await router.push('/')
  } catch (e) {
    error.value = e instanceof Error ? e.message : '登录失败'
  } finally {
    loading.value = false
  }
}

async function submitRegister() {
  await registerFormRef.value?.validate()
  loading.value = true
  error.value = ''
  try {
    await store.register({ ...registerForm })
    await store.login({ username: registerForm.username, password: registerForm.password })
    await router.push('/')
  } catch (e) {
    error.value = e instanceof Error ? e.message : '注册失败'
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <main class="page">
    <el-card shadow="never" class="card">
      <template #header><span class="title">登录 InterviewLoop</span></template>
      <el-tabs v-model="activeTab">
        <el-tab-pane label="登录" name="login">
          <el-form ref="loginFormRef" :model="loginForm" :rules="loginRules" label-width="80px">
            <el-form-item label="用户名" prop="username">
              <el-input v-model="loginForm.username" autocomplete="username" />
            </el-form-item>
            <el-form-item label="密码" prop="password">
              <el-input
                v-model="loginForm.password"
                type="password"
                show-password
                autocomplete="current-password"
                @keyup.enter="submitLogin"
              />
            </el-form-item>
          </el-form>
          <el-button type="primary" :loading="loading" @click="submitLogin">登录</el-button>
        </el-tab-pane>

        <el-tab-pane label="注册" name="register">
          <el-form
            ref="registerFormRef"
            :model="registerForm"
            :rules="registerRules"
            label-width="80px"
          >
            <el-form-item label="用户名" prop="username">
              <el-input v-model="registerForm.username" />
            </el-form-item>
            <el-form-item label="邮箱" prop="email">
              <el-input v-model="registerForm.email" />
            </el-form-item>
            <el-form-item label="姓名" prop="full_name">
              <el-input v-model="registerForm.full_name" />
            </el-form-item>
            <el-form-item label="密码" prop="password">
              <el-input v-model="registerForm.password" type="password" show-password />
            </el-form-item>
          </el-form>
          <el-button type="primary" :loading="loading" @click="submitRegister">注册并登录</el-button>
        </el-tab-pane>
      </el-tabs>
      <el-alert v-if="error" type="error" :closable="false" show-icon :title="error" class="alert" />
    </el-card>
  </main>
</template>

<style scoped>
.page {
  max-width: 560px;
  margin: 48px auto;
  padding: 0 24px;
}

.title {
  font-weight: 600;
}

.alert {
  margin-top: 16px;
}
</style>
