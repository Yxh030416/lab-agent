<template>
  <div>
    <div class="toolbar">
      <el-input
        v-model="keyword"
        placeholder="搜索实验室名称或标签，如：AI、3D打印、网络"
        :prefix-icon="Search"
        style="width: 340px"
        clearable
        @keyup.enter="load"
        @clear="load"
      />
      <el-button type="primary" @click="load">搜索</el-button>
      <div class="spacer" />
      <el-date-picker
        v-model="day"
        type="date"
        placeholder="选择日期查看空闲"
        value-format="YYYY-MM-DD"
        :disabled-date="disableDate"
        @change="loadSlots"
      />
    </div>

    <el-row :gutter="16">
      <el-col v-for="lab in labs" :key="lab.id" :xs="24" :sm="12" :lg="8">
        <el-card class="lab-card" shadow="hover">
          <div class="lab-head">
            <div class="lab-name">{{ lab.name }}</div>
            <el-tag size="small" type="success">开放中</el-tag>
          </div>
          <div class="lab-meta">
            <el-icon><Location /></el-icon> {{ lab.building }}{{ lab.room }}
            <span class="dot">·</span>
            <el-icon><UserFilled /></el-icon> 可容纳 {{ lab.capacity }} 人
          </div>
          <div class="lab-desc">{{ lab.description }}</div>
          <div class="tags">
            <el-tag v-for="t in lab.tags" :key="t" size="small" effect="plain">{{ t }}</el-tag>
            <el-tag size="small" type="info" effect="plain">设备 {{ lab.device_count }} 台</el-tag>
          </div>

          <div class="slot-area">
            <div class="slot-title">
              <span>{{ day }} 空闲时段</span>
              <el-button link type="primary" size="small" @click="loadSlots">刷新</el-button>
            </div>
            <div v-if="slotLoading" class="slot-empty">加载中…</div>
            <div v-else-if="!slotsByLab[lab.id] || slotsByLab[lab.id].length === 0" class="slot-empty">
              当天已约满或未开放
            </div>
            <div v-else class="slots">
              <el-tag
                v-for="s in slotsByLab[lab.id]"
                :key="s.start_time + s.end_time"
                class="slot"
                type="primary"
                effect="plain"
                @click="openBooking(lab, s)"
              >
                {{ s.start_time }}-{{ s.end_time }}
              </el-tag>
            </div>
          </div>

          <el-button class="book-btn" type="primary" plain @click="openBooking(lab, null)">
            我要预约
          </el-button>
        </el-card>
      </el-col>
    </el-row>

    <el-dialog v-model="dialog" title="预约实验室" width="480px">
      <el-form :model="form" label-width="80px">
        <el-form-item label="实验室">
          <span>{{ currentLab?.name }}</span>
        </el-form-item>
        <el-form-item label="日期">
          <el-date-picker v-model="form.day" type="date" value-format="YYYY-MM-DD" style="width: 100%" />
        </el-form-item>
        <el-form-item label="时段">
          <el-time-picker
            v-model="form.start_time"
            format="HH:mm"
            value-format="HH:mm"
            placeholder="开始"
            style="width: 46%"
          />
          <span style="margin: 0 6px">至</span>
          <el-time-picker
            v-model="form.end_time"
            format="HH:mm"
            value-format="HH:mm"
            placeholder="结束"
            style="width: 46%"
          />
        </el-form-item>
        <el-form-item label="用途">
          <el-input v-model="form.purpose" placeholder="如：数据结构课程实验" />
        </el-form-item>
        <el-alert
          type="info"
          :closable="false"
          show-icon
          title="单次 1–4 小时 · 至少提前 2 小时 · 最多提前 7 天 · 提交后由管理员审核"
        />
      </el-form>
      <template #footer>
        <el-button @click="dialog = false">取消</el-button>
        <el-button type="primary" :loading="submitting" @click="submit">提交预约</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { reactive, ref, onMounted } from 'vue'
import { Search, Location, UserFilled } from '@element-plus/icons-vue'
import { ElMessage } from 'element-plus'
import { api } from '@/api'

const keyword = ref('')
const labs = ref([])
const slotsByLab = ref({})
const slotLoading = ref(false)
const day = ref(new Date(Date.now() + 86400000).toISOString().slice(0, 10))

const dialog = ref(false)
const submitting = ref(false)
const currentLab = ref(null)
const form = reactive({ day: '', start_time: '', end_time: '', purpose: '' })

const disableDate = (d) => d.getTime() < Date.now() - 86400000 || d.getDay() === 0

const load = async () => {
  try {
    labs.value = await api.labs(keyword.value)
    await loadSlots()
  } catch (e) {
    /* 已提示 */
  }
}

const loadSlots = async () => {
  if (!day.value) return
  slotLoading.value = true
  try {
    const slots = await api.slots(day.value)
    const grouped = {}
    for (const s of slots) {
      if (!grouped[s.lab_id]) grouped[s.lab_id] = []
      grouped[s.lab_id].push(s)
    }
    slotsByLab.value = grouped
  } catch (e) {
    /* 已提示 */
  } finally {
    slotLoading.value = false
  }
}

const openBooking = (lab, slot) => {
  currentLab.value = lab
  form.day = day.value
  form.start_time = slot ? slot.start_time : '09:00'
  form.end_time = slot ? slot.end_time : ''
  form.purpose = ''
  dialog.value = true
}

const submit = async () => {
  if (!form.day || !form.start_time || !form.end_time) {
    ElMessage.warning('请选择日期和时段')
    return
  }
  submitting.value = true
  try {
    await api.createBooking({
      lab_id: currentLab.value.id,
      day: form.day,
      start_time: form.start_time,
      end_time: form.end_time,
      purpose: form.purpose
    })
    ElMessage.success('提交成功，等待管理员审核')
    dialog.value = false
    loadSlots()
  } catch (e) {
    /* 已提示 */
  } finally {
    submitting.value = false
  }
}

onMounted(load)
</script>

<style scoped>
.toolbar {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-bottom: 16px;
}
.spacer {
  flex: 1;
}
.lab-card {
  margin-bottom: 16px;
  border-radius: 10px;
}
.lab-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
}
.lab-name {
  font-size: 16px;
  font-weight: 600;
  color: #1f2d3d;
}
.lab-meta {
  display: flex;
  align-items: center;
  gap: 4px;
  font-size: 12px;
  color: #909399;
  margin-top: 8px;
}
.dot {
  margin: 0 4px;
}
.lab-desc {
  font-size: 13px;
  color: #606266;
  margin: 10px 0;
  min-height: 38px;
  line-height: 1.5;
}
.tags {
  display: flex;
  gap: 6px;
  flex-wrap: wrap;
}
.slot-area {
  margin-top: 14px;
  padding-top: 12px;
  border-top: 1px dashed #ebeef5;
}
.slot-title {
  display: flex;
  justify-content: space-between;
  align-items: center;
  font-size: 12px;
  color: #909399;
  margin-bottom: 8px;
}
.slots {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  max-height: 84px;
  overflow-y: auto;
}
.slot {
  cursor: pointer;
}
.slot-empty {
  font-size: 12px;
  color: #c0c4cc;
}
.book-btn {
  width: 100%;
  margin-top: 14px;
}
</style>
