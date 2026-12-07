<template>
  <div class="chat-wrap">
    <el-card shadow="never" class="chat-card">
      <template #header>
        <div class="head">
          <div>
            <b>AI 预约助手</b>
            <span class="sub">一句话下达任务，AI 检索规则 + 查询实时空闲 + 推荐，你确认后才真正落单</span>
          </div>
          <el-button link type="primary" @click="reset">新对话</el-button>
        </div>
      </template>

      <!-- 消息区 -->
      <div ref="scrollRef" class="messages">
        <div v-for="(m, i) in messages" :key="i" class="msg" :class="m.role">
          <div class="bubble">
            <div v-if="m.role === 'user'" class="text">{{ m.content }}</div>

            <template v-else>
              <!-- 工具调用过程（过程可见的核心） -->
              <div v-for="(t, j) in m.tools || []" :key="j" class="tool">
                <div class="tool-head" @click="t.open = !t.open">
                  <el-icon><Cpu /></el-icon>
                  <span class="tool-name">{{ toolLabel(t.name) }}</span>
                  <el-tag v-if="t.done" size="small" type="success" effect="plain">完成</el-tag>
                  <el-tag v-else size="small" type="warning" effect="plain">执行中…</el-tag>
                  <span class="tool-args">{{ summarizeArgs(t.args) }}</span>
                </div>
                <div v-if="t.open && t.result" class="tool-body">
                  <pre>{{ JSON.stringify(t.result, null, 2) }}</pre>
                </div>
              </div>

              <div class="text answer" v-html="renderText(m.content)"></div>
              <span v-if="m.streaming" class="cursor">▍</span>
            </template>
          </div>
        </div>

        <div v-if="status" class="status">
          <el-icon class="is-loading"><Loading /></el-icon> {{ status }}
        </div>
      </div>

      <!-- 输入区 -->
      <div class="input-area">
        <el-checkbox v-model="confirmed" class="confirm">
          我已确认预约信息，允许 AI 直接创建预约
        </el-checkbox>
        <div class="input-row">
          <el-input
            v-model="input"
            type="textarea"
            :rows="2"
            resize="none"
            placeholder="例如：帮我约明天下午 2 点到 4 点的人工智能实验室，做深度学习实验"
            @keydown.enter.exact.prevent="send"
          />
          <el-button type="primary" :loading="sending" @click="send" style="margin-left: 10px">
            发送
          </el-button>
        </div>
        <div class="tips">
          试试：
          <el-tag
            v-for="q in samples"
            :key="q"
            size="small"
            effect="plain"
            class="sample"
            @click="input = q"
          >
            {{ q }}
          </el-tag>
        </div>
      </div>
    </el-card>
  </div>
</template>

<script setup>
import { ref, nextTick, reactive } from 'vue'
import { Cpu, Loading } from '@element-plus/icons-vue'
import { ElMessage } from 'element-plus'
import { api } from '@/api'

const messages = ref([])
const input = ref('')
const sending = ref(false)
const status = ref('')
const confirmed = ref(false)
const scrollRef = ref(null)

const samples = [
  '实验室几点关门？单次能约多久？',
  '明天下午还有空的人工智能实验室吗？',
  '帮我约后天上午 9 点到 11 点的 3D打印实验室，做课程作业'
]

const toolLabel = (name) =>
  ({
    list_labs: '查询实验室列表',
    query_available_slots: '查询空闲时段',
    check_booking_conflict: '校验时段冲突',
    create_booking: '创建预约'
  })[name] || name

const summarizeArgs = (args) => {
  if (!args) return ''
  const a = args
  const parts = []
  if (a.day) parts.push(a.day)
  if (a.start_time) parts.push(`${a.start_time}-${a.end_time}`)
  if (a.keyword) parts.push(`关键词:${a.keyword}`)
  if (a.purpose) parts.push(a.purpose)
  return parts.join(' ')
}

const escapeHtml = (s) =>
  s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')

const renderText = (s) => {
  if (!s) return ''
  return escapeHtml(s).replace(/\n/g, '<br>')
}

const scrollBottom = async () => {
  await nextTick()
  if (scrollRef.value) scrollRef.value.scrollTop = scrollRef.value.scrollHeight
}

const reset = () => {
  messages.value = []
  status.value = ''
}

const send = async () => {
  const text = input.value.trim()
  if (!text || sending.value) return

  const history = []
  for (const m of messages.value) {
    if (m.content) history.push({ role: m.role, content: m.content })
  }

  messages.value.push({ role: 'user', content: text })
  input.value = ''
  sending.value = true
  status.value = ''

  const reply = reactive({ role: 'assistant', content: '', tools: [], streaming: true })
  messages.value.push(reply)
  await scrollBottom()

  try {
    await api.chatStream(
      { message: text, history, confirmed: confirmed.value },
      (event, payload) => {
        if (event === 'status') {
          status.value = payload.text
        } else if (event === 'tool_start') {
          reply.tools.push({ name: payload.name, args: payload.args, done: false, open: false, result: null })
        } else if (event === 'tool_end') {
          const t = reply.tools.find((x) => x.name === payload.name && !x.done)
          if (t) {
            t.done = true
            t.result = payload.result
          }
        } else if (event === 'token') {
          reply.content += payload.text
          scrollBottom()
        } else if (event === 'error') {
          ElMessage.error(payload.message || '对话出错')
          status.value = ''
        } else if (event === 'done') {
          status.value = ''
        }
      }
    )
  } catch (e) {
    ElMessage.error('请求失败：' + (e.message || ''))
  } finally {
    reply.streaming = false
    sending.value = false
    status.value = ''
    scrollBottom()
  }
}
</script>

<style scoped>
.chat-wrap {
  height: calc(100vh - 120px);
}
.chat-card {
  height: 100%;
  display: flex;
  flex-direction: column;
  border-radius: 10px;
}
:deep(.el-card__body) {
  flex: 1;
  display: flex;
  flex-direction: column;
  overflow: hidden;
  padding: 0;
}
.head {
  display: flex;
  justify-content: space-between;
  align-items: center;
}
.sub {
  font-size: 12px;
  color: #909399;
  margin-left: 10px;
}
.messages {
  flex: 1;
  overflow-y: auto;
  padding: 16px 18px;
  background: #f7f9fc;
}
.msg {
  display: flex;
  margin-bottom: 14px;
}
.msg.user {
  justify-content: flex-end;
}
.bubble {
  max-width: 78%;
  padding: 10px 14px;
  border-radius: 10px;
  background: #fff;
  border: 1px solid #ebeef5;
  font-size: 14px;
  line-height: 1.7;
}
.msg.user .bubble {
  background: #409eff;
  border-color: #409eff;
  color: #fff;
}
.tool {
  background: #f0f7ff;
  border: 1px solid #c6e2ff;
  border-radius: 8px;
  margin-bottom: 8px;
  overflow: hidden;
}
.tool-head {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 10px;
  cursor: pointer;
  font-size: 12px;
}
.tool-name {
  font-weight: 600;
  color: #409eff;
}
.tool-args {
  color: #909399;
  margin-left: auto;
  max-width: 40%;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.tool-body {
  padding: 0 10px 10px;
}
.tool-body pre {
  margin: 0;
  font-size: 11px;
  background: #fff;
  border-radius: 6px;
  padding: 8px;
  max-height: 160px;
  overflow: auto;
  color: #606266;
}
.answer {
  white-space: normal;
}
.cursor {
  color: #409eff;
  animation: blink 1s infinite;
}
@keyframes blink {
  50% {
    opacity: 0;
  }
}
.status {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 12px;
  color: #909399;
  padding: 4px 2px;
}
.input-area {
  border-top: 1px solid #ebeef5;
  padding: 12px 16px 14px;
  background: #fff;
}
.confirm {
  margin-bottom: 8px;
  font-size: 13px;
}
.input-row {
  display: flex;
  align-items: flex-end;
}
.tips {
  margin-top: 10px;
  font-size: 12px;
  color: #909399;
}
.sample {
  cursor: pointer;
  margin-right: 6px;
}
</style>
