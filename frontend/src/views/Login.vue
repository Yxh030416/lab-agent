<template>
  <div class="login-container">
    <div class="login-box">
      <div class="logo">
        <img src="@/assets/imgs/logo.png" alt="" />
      </div>
      <h1>智能实验室预约系统</h1>
      <div class="sub">基于 AI Agent 的智能预约 · 一句话把事办完</div>

      <el-form :model="form" @keyup.enter="login">
        <el-form-item>
          <el-input size="large" v-model="form.username" placeholder="请输入账号" :prefix-icon="User" />
        </el-form-item>
        <el-form-item>
          <el-input
            type="password"
            size="large"
            v-model="form.password"
            placeholder="请输入密码"
            :prefix-icon="Lock"
            show-password
          />
        </el-form-item>
        <el-button
          size="large"
          type="primary"
          style="width: 100%"
          :loading="loading"
          @click="login"
        >
          登 录
        </el-button>

        <div class="hint">
          <div>演示账号：<b>student</b> / 123456（学生）　<b>admin</b> / 123456（管理员）</div>
          <div style="margin-top: 8px">
            还没有账号？<router-link to="/register">注册</router-link>
          </div>
        </div>
      </el-form>
    </div>
  </div>
</template>

<script setup>
import { reactive, ref } from 'vue'
import { User, Lock } from '@element-plus/icons-vue'
import { ElMessage } from 'element-plus'
import router from '@/router'
import { api, setAuth, clearAuth } from '@/api'

const form = reactive({ username: '', password: '' })
const loading = ref(false)

const login = async () => {
  if (!form.username || !form.password) {
    ElMessage.warning('请输入账号和密码')
    return
  }
  loading.value = true
  try {
    clearAuth()
    const data = await api.login(form.username, form.password)
    setAuth(data.token, data.user)
    ElMessage.success(`欢迎回来，${data.user.name}`)
    router.push('/manager/lab')
  } catch (e) {
    // 错误提示已在 request 层统一处理
  } finally {
    loading.value = false
  }
}
</script>

<style scoped>
.login-container {
  height: 100vh;
  display: flex;
  justify-content: center;
  align-items: center;
  background: linear-gradient(135deg, #1f2d3d 0%, #2b5876 100%);
}
.login-box {
  width: 400px;
  border-radius: 12px;
  box-shadow: 0 12px 32px rgba(0, 0, 0, 0.25);
  padding: 36px 32px 28px;
  text-align: center;
  background: #fff;
}
.logo img {
  width: 54px;
  height: 54px;
  border-radius: 12px;
}
h1 {
  font-size: 22px;
  margin: 12px 0 6px;
  color: #1f2d3d;
}
.sub {
  font-size: 13px;
  color: #909399;
  margin-bottom: 26px;
}
.hint {
  margin-top: 18px;
  font-size: 12px;
  color: #909399;
  line-height: 1.7;
}
.hint b {
  color: #303133;
}
</style>
