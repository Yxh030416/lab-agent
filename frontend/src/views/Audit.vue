<template>
  <div>
    <el-card shadow="never">
      <template #header>
        <div class="head">
          <span>预约审核（待处理 {{ rows.length }} 条）</span>
          <el-button link type="primary" @click="load" :loading="loading">刷新</el-button>
        </div>
      </template>

      <el-table :data="rows" stripe empty-text="暂无待审核的预约">
        <el-table-column prop="applicant" label="申请人" width="110" />
        <el-table-column prop="lab_name" label="实验室" min-width="150" />
        <el-table-column label="时间" min-width="210">
          <template #default="{ row }">
            {{ row.day }}　{{ row.start_time }} - {{ row.end_time }}
          </template>
        </el-table-column>
        <el-table-column prop="purpose" label="用途" min-width="150" show-overflow-tooltip />
        <el-table-column label="来源" width="100">
          <template #default="{ row }">
            <el-tag size="small" :type="row.source === 'ai' ? 'success' : 'info'" effect="plain">
              {{ row.source === 'ai' ? 'AI 助手' : '页面' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="160" fixed="right">
          <template #default="{ row }">
            <el-button size="small" type="success" @click="review(row, 'approve')">通过</el-button>
            <el-button size="small" type="danger" @click="review(row, 'reject')">拒绝</el-button>
          </template>
        </el-table-column>
      </el-table>
    </el-card>
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { api } from '@/api'

const rows = ref([])
const loading = ref(false)

const load = async () => {
  loading.value = true
  try {
    rows.value = await api.pendingList()
  } catch (e) {
    /* 已提示 */
  } finally {
    loading.value = false
  }
}

const review = async (row, action) => {
  let reason = ''
  if (action === 'reject') {
    try {
      const r = await ElMessageBox.prompt('请填写拒绝原因', '拒绝预约', {
        inputPlaceholder: '如：该时段有课程安排',
        inputValidator: (v) => !!v || '请填写原因'
      })
      reason = r.value
    } catch {
      return
    }
  }
  try {
    await api.review(row.id, action, reason)
    ElMessage.success(action === 'approve' ? '已通过' : '已拒绝')
    load()
  } catch (e) {
    /* 已提示 */
  }
}

onMounted(load)
</script>

<style scoped>
.head {
  display: flex;
  justify-content: space-between;
  align-items: center;
}
</style>
