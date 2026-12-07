<template>
  <div>
    <el-container style="min-height: 100vh">
      <el-aside width="210px" class="aside">
        <div class="brand">
          <img src="@/assets/imgs/logo.png" alt="" />
          <span>实验室预约</span>
        </div>
        <el-menu
          router
          :default-active="$route.path"
          background-color="#1f2d3d"
          text-color="#bfcbd9"
          active-text-color="#ffd04b"
        >
          <el-menu-item index="/manager/lab">
            <el-icon><House /></el-icon><span>实验室预约</span>
          </el-menu-item>
          <el-menu-item index="/manager/my">
            <el-icon><Calendar /></el-icon><span>我的预约</span>
          </el-menu-item>
          <el-menu-item v-if="isAdmin" index="/manager/audit">
            <el-icon><Checked /></el-icon><span>预约审核</span>
          </el-menu-item>
          <el-menu-item index="/manager/chat">
            <el-icon><ChatDotRound /></el-icon><span>AI 助手</span>
          </el-menu-item>
        </el-menu>
      </el-aside>

      <el-container>
        <el-header class="header">
          <div class="title">智能实验室预约系统</div>
          <el-dropdown>
            <div class="user">
              <el-avatar :size="30">{{ user.name?.[0] || 'U' }}</el-avatar>
              <span class="name">{{ user.name }}</span>
              <el-tag size="small" :type="isAdmin ? 'warning' : 'info'">
                {{ isAdmin ? '管理员' : '学生' }}
              </el-tag>
            </div>
            <template #dropdown>
              <el-dropdown-menu>
                <el-dropdown-item @click="logout">退出登录</el-dropdown-item>
              </el-dropdown-menu>
            </template>
          </el-dropdown>
        </el-header>
        <el-main>
          <router-view />
        </el-main>
      </el-container>
    </el-container>
  </div>
</template>

<script setup>
import { computed } from 'vue'
import { House, Calendar, Checked, ChatDotRound } from '@element-plus/icons-vue'
import router from '@/router'
import { getUser, clearAuth } from '@/api'

const user = getUser()
const isAdmin = computed(() => user.role === 'admin')

const logout = () => {
  clearAuth()
  router.push('/login')
}
</script>

<style scoped>
.aside {
  background: #1f2d3d;
}
.brand {
  height: 60px;
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 0 16px;
  color: #fff;
  font-weight: 600;
  font-size: 15px;
  border-bottom: 1px solid #2b3a4d;
}
.brand img {
  width: 26px;
  height: 26px;
  border-radius: 6px;
}
.header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  border-bottom: 1px solid #e4e7ed;
  background: #fff;
}
.title {
  font-size: 17px;
  font-weight: 600;
  color: #303133;
}
.user {
  display: flex;
  align-items: center;
  gap: 8px;
  cursor: pointer;
}
.name {
  font-size: 14px;
  color: #303133;
}
</style>
