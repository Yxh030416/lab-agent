<template>
  <div>
    <el-card shadow="never">
      <template #header>
        <div class="head">
          <span>我的预约</span>
          <el-button link type="primary" @click="load" :loading="loading">刷新</el-button>
        </div>
      </template>

      <el-table :data="rows" stripe style="width: 100%" empty-text="还没有预约记录，去「实验室预约」看看">
        <el-table-column prop="lab_name" label="实验室" min-width="150" />
        <el-table-column label="时间" min-width="220">
          <template #default="{ row }">
            {{ row.day }}　{{ row.start_time }} - {{ row.end_time }}
          </template>
        </el-table-column>
        <el-table-column prop="purpose" label="用途" min-width="160" show-overflow-tooltip />
        <el-table-column label="来源" width="90">
          <template #default="{ row }">
            <el-tag size="small" :type="row.source === 'ai' ? 'success' : 'info'" effect="plain">
              {{ row.source === 'ai' ? 'AI 助手' : '页面' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="状态" width="110">
          <template #default="{ row }">
            <el-tag :type="statusType(row.status)" size="small">{{ row.status_text }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="备注" min-width="140">
          <template #default="{ row }">
            <span class="reason">{{ row.reject_reason || row.cancel_reason }}</span>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="100" fixed="right">
          <template #default="{ row }">
            <el-button
              v-if="row.status === 'PENDING' || row.status === 'APPROVED'"
              link
              type="danger"
              @click="cancel(row)"
            >
              取消
            </el-button>
            <span v-else class="disabled">—</span>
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

const statusType = (s) => {
  return { PENDING: 'warning', APPROVED: 'success', REJECTED: 'danger', CANCELLED: 'info' }[s] || 'info'
}

const load = async () => {
  loading.value = true
  try {
    rows.value = await api.myBookings()
  } catch (e) {
    /* 已提示 */
  } finally {
    loading.value = false
  }
}

const cancel = async (row) => {
  try {
    await ElMessageBox.confirm(`确定取消「${row.lab_name} ${row.day} ${row.start_time}」的预约吗？`, '取消预约', {
      type: 'warning'
    })
  } catch {
    return
  }
  try {
    await api.cancelBooking(row.id)
    ElMessage.success('已取消')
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
.reason {
  font-size: 12px;
  color: #909399;
}
.disabled {
  color: #c0c4cc;
}
</style>
