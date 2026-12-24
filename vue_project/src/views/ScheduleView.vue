<template>
  <div class="schedule-page">
    <!-- 顶部居中大气主标题 + 右侧操作 -->
    <div class="page-hero">
      <div class="hero-center">
        <h2 class="hero-title">定时任务中心</h2>
        <p class="hero-subtitle">高自定义频率的日志巡检与自定义脚本定时调度、防重入保护及执行历史监控</p>
      </div>
      <div class="hero-actions">
        <span class="engine-pill" :class="{ on: schedulerStatus.running }">
          <span class="engine-dot"></span>
          {{ schedulerStatus.running ? '调度引擎运行中' : '调度引擎未启动' }}
        </span>
        <button type="button" class="ghost-btn ghost-primary fw-semibold" @click="openCreate">+ 新建定时任务</button>
        <button type="button" class="ghost-btn" @click="refreshAll">刷新</button>
      </div>
    </div>

    <div class="schedule-body">
      <!-- 定时任务列表卡片 -->
      <div class="panel-card mb-3">
        <div class="panel-top">
          <div class="d-flex align-items-center gap-2 flex-wrap flex-grow-1">
            <input
              type="text"
              class="form-control form-control-sm soft-search"
              placeholder="搜索任务名称或说明..."
              v-model="keyword"
              @input="loadTasks"
            >
            <select
              class="form-select form-select-sm soft-search"
              style="width: 128px"
              v-model="taskTypeFilter"
              @change="loadTasks"
            >
              <option value="all">全部类型</option>
              <option value="log_inspector">日志巡检</option>
              <option value="custom_script">自定义脚本</option>
            </select>
            <select
              class="form-select form-select-sm soft-search"
              style="width: 120px"
              v-model="enabledFilter"
              @change="loadTasks"
            >
              <option value="all">全部状态</option>
              <option value="true">已启用</option>
              <option value="false">已停用</option>
            </select>
          </div>
          <span class="count-badge">共 {{ tasks.length }} 个任务</span>
        </div>

        <div class="table-wrap">
          <table class="table table-hover align-middle schedule-table mb-0">
            <thead>
              <tr>
                <th style="width: 72px" class="text-center">启停</th>
                <th style="width: 21%">任务名称</th>
                <th style="width: 24%">执行内容</th>
                <th style="width: 17%">触发频率 / 下次执行</th>
                <th style="width: 15%">上次执行</th>
                <th style="width: 205px" class="text-center">操作</th>
              </tr>
            </thead>
            <tbody>
              <tr
                v-for="t in tasks"
                :key="t.id"
                :class="{ 'row-active': focusTaskId === t.id, 'row-disabled': !t.is_enabled }"
              >
                <td class="text-center">
                  <div class="form-check form-switch d-inline-flex justify-content-center m-0">
                    <input
                      class="form-check-input switch-ctrl"
                      type="checkbox"
                      :checked="t.is_enabled"
                      :title="t.is_enabled ? '点击停用' : '点击启用'"
                      @change="toggleTask(t)"
                    >
                  </div>
                </td>
                <td>
                  <div class="task-name">{{ t.name }}</div>
                  <div v-if="t.description" class="task-desc">{{ t.description }}</div>
                </td>
                <td>
                  <template v-if="t.task_type === 'log_inspector'">
                    <div class="target-line">
                      <span class="tag-biz">{{ t.target_summary.business_name }}</span>
                      <span class="tag-meta">{{ t.target_summary.subject_label }}</span>
                      <span class="tag-meta">窗口: {{ t.target_summary.window_label }}</span>
                    </div>
                    <div class="scope-tags mt-1">
                      <span v-for="sc in (t.target_summary.scope_labels || [])" :key="sc" class="scope-chip">{{ sc }}</span>
                      <span v-if="t.target_summary.has_wecom" class="wecom-chip" title="巡检完成后自动推到业务企微群">企微已配</span>
                      <span v-if="t.target_summary.has_dingtalk" class="dingtalk-chip" title="巡检完成后自动推到业务钉钉群">钉钉已配</span>
                    </div>
                  </template>
                  <template v-else-if="t.task_type === 'custom_script'">
                    <div class="target-line">
                      <span class="tag-script">自定义脚本</span>
                      <span class="tag-meta font-monospace">{{ t.target_summary.original_filename || '-' }}</span>
                    </div>
                    <div class="scope-tags mt-1">
                      <span v-if="t.target_summary.args" class="scope-chip font-monospace">参数: {{ t.target_summary.args }}</span>
                      <span class="scope-chip">超时: {{ t.target_summary.timeout_minutes || 10 }}分钟</span>
                    </div>
                  </template>
                </td>
                <td>
                  <div class="freq-desc">{{ t.schedule_desc }}</div>
                  <div class="next-time" v-if="t.is_enabled && t.next_run_at">
                    下次：{{ t.next_run_at }}
                  </div>
                  <div class="next-time text-muted" v-else>已停用</div>
                </td>
                <td>
                  <div class="d-flex align-items-center gap-1">
                    <span class="status-pill" :class="'st-' + t.last_status">{{ statusLabel(t.last_status) }}</span>
                    <span v-if="t.latest_log && t.latest_log.duration_seconds !== null" class="small text-muted">
                      {{ t.latest_log.duration_seconds }}s
                    </span>
                  </div>
                  <div class="last-time">{{ t.last_run_at || '尚未执行' }}</div>
                </td>
                <td class="text-center">
                  <div class="row-actions">
                    <button
                      type="button"
                      class="btn-action-green btn-action-xs"
                      :disabled="runningTaskIds.includes(t.id) || t.last_status === 'running'"
                      @click="runNow(t)"
                    >
                      {{ t.last_status === 'running' ? '执行中' : '执行' }}
                    </button>
                    <button type="button" class="btn-action-blue btn-action-xs" @click="openEdit(t)">编辑</button>
                    <button type="button" class="ghost-btn btn-mini" @click="focusLogs(t)">记录</button>
                    <button type="button" class="btn-action-red btn-action-xs" @click="deleteTask(t)">删除</button>
                  </div>
                </td>
              </tr>
              <tr v-if="!loadingTasks && tasks.length === 0">
                <td colspan="6" class="text-muted py-5 text-center">
                  暂无定时任务，点击右上角「+ 新建定时任务」创建第一个巡检计划
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>

      <!-- 执行历史记录卡片 -->
      <div class="panel-card">
        <div class="panel-top">
          <div class="d-flex align-items-center gap-2">
            <span class="fw-semibold" style="font-size: var(--fs-body, 15px); color: #1f2937">
              执行记录{{ focusTaskName ? ` · ${focusTaskName}` : '（全部任务）' }}
            </span>
            <button
              v-if="focusTaskId"
              type="button"
              class="ghost-btn btn-mini ghost-primary"
              @click="clearFocusLogs"
            >
              查看全部
            </button>
          </div>
          <span class="count-badge">最近 {{ logs.length }} 条</span>
        </div>

        <div class="table-wrap">
          <table class="table table-hover align-middle log-table mb-0">
            <thead>
              <tr>
                <th style="width: 70px" class="text-center">ID</th>
                <th style="width: 18%">任务名称</th>
                <th style="width: 90px" class="text-center">触发</th>
                <th style="width: 96px" class="text-center">状态</th>
                <th style="width: 160px">开始时间</th>
                <th style="width: 82px" class="text-center">耗时</th>
                <th>结果摘要</th>
                <th style="width: 96px" class="text-center">跳转</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="log in logs" :key="log.id">
                <td class="text-center text-muted">#{{ log.id }}</td>
                <td class="fw-medium">{{ log.task_name }}</td>
                <td class="text-center">
                  <span class="trigger-pill" :class="log.trigger_type === 'scheduled' ? 'tr-sched' : 'tr-manual'">
                    {{ log.trigger_type === 'scheduled' ? '定时' : '手动' }}
                  </span>
                </td>
                <td class="text-center">
                  <span class="status-pill" :class="'st-' + log.status">{{ statusLabel(log.status) }}</span>
                </td>
                <td class="font-monospace small">{{ log.started_at }}</td>
                <td class="text-center small text-muted">
                  {{ log.duration_seconds !== null && log.duration_seconds !== undefined ? log.duration_seconds + 's' : '-' }}
                </td>
                <td class="log-msg-cell">{{ log.message || '-' }}</td>
                <td class="text-center">
                  <button
                    v-if="log.target_run_ids && log.target_run_ids.business_id"
                    type="button"
                    class="ghost-btn btn-mini ghost-primary"
                    @click="goLogInspector(log.target_run_ids.business_id)"
                  >
                    查看巡检
                  </button>
                  <span v-else class="text-muted small">-</span>
                </td>
              </tr>
              <tr v-if="!loadingLogs && logs.length === 0">
                <td colspan="8" class="text-muted py-4 text-center">暂无执行记录</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </div>

    <!-- 新建 / 编辑弹窗 -->
    <ScheduleEditModal
      :visible="editModalVisible"
      :task="editingTask"
      :businesses="businesses"
      :subjects="subjects"
      :scope-registry="scopeRegistry"
      :window-options="windowOptions"
      @close="editModalVisible = false"
      @saved="onTaskSaved"
    />
  </div>
</template>

<script>
import api from '../api'
import ScheduleEditModal from '../components/scheduler/ScheduleEditModal.vue'

const STATUS_LABELS = {
  pending: '待执行',
  running: '执行中',
  success: '成功',
  partial: '部分完成',
  failed: '失败',
  skipped: '已跳过'
}

export default {
  name: 'ScheduleView',
  components: {
    ScheduleEditModal
  },
  data() {
    return {
      businesses: [],
      subjects: [],
      scopeRegistry: [],
      windowOptions: [],
      schedulerStatus: { running: false },
      tasks: [],
      logs: [],
      keyword: '',
      taskTypeFilter: 'all',
      enabledFilter: 'all',
      loadingTasks: false,
      loadingLogs: false,
      focusTaskId: null,
      focusTaskName: '',
      editModalVisible: false,
      editingTask: null,
      runningTaskIds: [],
      pollTimer: null
    }
  },
  mounted() {
    this.initPage()
  },
  beforeDestroy() {
    this.stopPolling()
  },
  methods: {
    statusLabel(st) {
      return STATUS_LABELS[st] || st || '-'
    },
    async initPage() {
      await this.loadMeta()
      await this.refreshAll()
    },
    async loadMeta() {
      const res = await api.get('/api/schedules/meta/')
      const d = res.data.data || {}
      this.businesses = d.businesses || []
      this.subjects = d.subjects || []
      this.scopeRegistry = d.scope_registry || []
      this.windowOptions = d.window_options || []
      this.schedulerStatus = d.scheduler_status || { running: false }
    },
    async refreshAll() {
      await Promise.all([this.loadTasks(), this.loadLogs()])
      this.syncPolling()
    },
    async loadTasks() {
      this.loadingTasks = true
      try {
        const res = await api.get('/api/schedules/list/', {
          params: {
            task_type: this.taskTypeFilter,
            enabled: this.enabledFilter,
            keyword: this.keyword.trim()
          }
        })
        const d = res.data.data || {}
        this.tasks = d.tasks || []
        if (d.scheduler_status) {
          this.schedulerStatus = d.scheduler_status
        }
      } finally {
        this.loadingTasks = false
      }
    },
    async loadLogs() {
      this.loadingLogs = true
      try {
        const params = { limit: 30 }
        if (this.focusTaskId) params.task_id = this.focusTaskId
        const res = await api.get('/api/schedules/logs/', { params })
        const d = res.data.data || {}
        this.logs = d.logs || []
      } finally {
        this.loadingLogs = false
      }
    },
    syncPolling() {
      const hasRunning = this.tasks.some(t => t.last_status === 'running') || this.logs.some(l => l.status === 'running')
      if (hasRunning && !this.pollTimer) {
        this.pollTimer = setInterval(async () => {
          await Promise.all([this.loadTasks(), this.loadLogs()])
          const stillRunning = this.tasks.some(t => t.last_status === 'running') || this.logs.some(l => l.status === 'running')
          if (!stillRunning) {
            this.stopPolling()
          }
        }, 4000)
      } else if (!hasRunning && this.pollTimer) {
        this.stopPolling()
      }
    },
    stopPolling() {
      if (this.pollTimer) {
        clearInterval(this.pollTimer)
        this.pollTimer = null
      }
    },
    openCreate() {
      this.editingTask = null
      this.editModalVisible = true
    },
    openEdit(task) {
      this.editingTask = task
      this.editModalVisible = true
    },
    async onTaskSaved() {
      this.editModalVisible = false
      await this.refreshAll()
    },
    async toggleTask(task) {
      await api.post('/api/schedules/toggle/', {
        id: task.id,
        is_enabled: !task.is_enabled
      })
      await this.loadTasks()
    },
    async runNow(task) {
      if (this.runningTaskIds.includes(task.id)) return
      this.runningTaskIds.push(task.id)
      try {
        await api.post('/api/schedules/run_now/', { id: task.id })
        this.focusTaskId = task.id
        this.focusTaskName = task.name
        await this.refreshAll()
      } finally {
        this.runningTaskIds = this.runningTaskIds.filter(id => id !== task.id)
      }
    },
    async deleteTask(task) {
      if (!window.confirm(`确认删除定时任务「${task.name}」吗？`)) return
      await api.post('/api/schedules/delete/', { id: task.id })
      if (this.focusTaskId === task.id) {
        this.focusTaskId = null
        this.focusTaskName = ''
      }
      await this.refreshAll()
    },
    focusLogs(task) {
      this.focusTaskId = task.id
      this.focusTaskName = task.name
      this.loadLogs()
    },
    clearFocusLogs() {
      this.focusTaskId = null
      this.focusTaskName = ''
      this.loadLogs()
    },
    goLogInspector(businessId) {
      this.$router.push(`/log_inspector/?business=${businessId}`)
    }
  }
}
</script>

<style scoped>
.schedule-page {
  box-sizing: border-box;
  text-align: left;
  background: #f5f7fa;
  min-height: calc(100vh - 52px);
  padding: 22px 10% 60px;
}
@media (max-width: 992px) {
  .schedule-page {
    padding: 16px 16px 60px;
  }
}
.page-hero {
  position: relative;
  text-align: center;
  padding-bottom: 16px;
  margin-bottom: 18px;
  border-bottom: 1px solid #e5e7eb;
}
.hero-title {
  margin: 0;
  font-size: var(--fs-hero, 26px);
  font-weight: 600;
  color: #1f2937;
  letter-spacing: 0.5px;
}
.hero-subtitle {
  margin: 6px 0 0;
  font-size: var(--fs-subtitle, 13px);
  color: #6b7280;
}
.hero-actions {
  position: absolute;
  right: 0;
  bottom: 12px;
  display: inline-flex;
  align-items: center;
  gap: 6px;
}
@media (max-width: 1100px) {
  .hero-actions {
    position: static;
    margin-top: 10px;
    justify-content: center;
  }
}
.engine-pill {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 12px;
  padding: 3px 10px;
  border-radius: 999px;
  background: #f3f4f6;
  color: #6b7280;
}
.engine-pill.on {
  background: #dcfce7;
  color: #15803d;
}
.engine-dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: currentColor;
}

.panel-card {
  background: #fff;
  border: 1px solid #e5e7eb;
  border-radius: 10px;
  box-shadow: 0 2px 10px rgba(15, 23, 42, 0.04);
  overflow: hidden;
}
.panel-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 10px 14px;
  background: #fafbfc;
  border-bottom: 1px solid #eff1f4;
}
.soft-search {
  max-width: 240px;
  background-color: #fff;
  border-color: #e2e6ec;
}
.count-badge {
  font-size: var(--fs-meta, 13px);
  color: #8492a6;
  flex-shrink: 0;
}
.table-wrap {
  overflow-x: auto;
}
.schedule-table thead th,
.log-table thead th {
  font-size: var(--fs-table-sm, 14px);
  font-weight: 600;
  color: #374151;
  background-color: #fafbfc;
  border-bottom: 1px solid #e5e7eb;
  padding: 10px 12px;
  white-space: nowrap;
}
.schedule-table tbody td,
.log-table tbody td {
  font-size: var(--fs-table-sm, 14px);
  padding: 11px 12px;
  border-bottom-color: #f3f5f8;
}
.row-active {
  background-color: #f3f7ff !important;
}
.row-disabled {
  opacity: 0.72;
}
.switch-ctrl {
  cursor: pointer;
}
.task-name {
  font-weight: 600;
  color: #1f2937;
}
.task-desc {
  font-size: 12px;
  color: #6b7280;
  margin-top: 2px;
}
.target-line {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 5px;
}
.tag-biz {
  font-size: 12px;
  font-weight: 600;
  color: #1d4ed8;
  background: #eff6ff;
  padding: 1px 8px;
  border-radius: 4px;
}
.tag-script {
  font-size: 12px;
  font-weight: 600;
  color: #6d28d9;
  background: #f3e8ff;
  padding: 1px 8px;
  border-radius: 4px;
}
.tag-meta {
  font-size: 12px;
  color: #4b5563;
  background: #f3f4f6;
  padding: 1px 7px;
  border-radius: 4px;
}
.scope-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
}
.scope-chip {
  font-size: 11px;
  color: #6b7280;
  background: #f9fafb;
  border: 1px solid #e5e7eb;
  padding: 0 6px;
  border-radius: 4px;
}
.wecom-chip {
  font-size: 11px;
  color: #15803d;
  background: #dcfce7;
  padding: 0 6px;
  border-radius: 4px;
}
.dingtalk-chip {
  font-size: 11px;
  color: #1d4ed8;
  background: #dbeafe;
  padding: 0 6px;
  border-radius: 4px;
}
.freq-desc {
  font-weight: 500;
  color: #1f2937;
}
.next-time,
.last-time {
  font-family: Consolas, Monaco, monospace;
  font-size: 12px;
  color: #6b7280;
  margin-top: 3px;
}
.status-pill {
  display: inline-block;
  font-size: 12px;
  font-weight: 600;
  padding: 1px 8px;
  border-radius: 999px;
}
.st-pending { background: #f3f4f6; color: #6b7280; }
.st-running { background: #dbeafe; color: #1d4ed8; }
.st-success { background: #dcfce7; color: #15803d; }
.st-partial { background: #fef3c7; color: #b45309; }
.st-failed { background: #fee2e2; color: #b91c1c; }
.st-skipped { background: #f3f4f6; color: #6b7280; }

.trigger-pill {
  display: inline-block;
  font-size: 12px;
  padding: 1px 7px;
  border-radius: 4px;
}
.tr-sched { background: #eef2ff; color: #4338ca; }
.tr-manual { background: #f3f4f6; color: #4b5563; }

.log-msg-cell {
  color: #374151;
  word-break: break-word;
  max-width: 380px;
}
.row-actions {
  display: inline-flex;
  align-items: center;
  flex-wrap: nowrap;
  white-space: nowrap;
  gap: 5px;
}
.ghost-btn {
  display: inline-block;
  border: none;
  background: transparent;
  color: #555;
  font-size: var(--fs-btn, 15px);
  padding: 5px 9px;
  border-radius: 5px;
  cursor: pointer;
  line-height: 1.4;
  white-space: nowrap;
  transition: background-color 0.15s ease, color 0.15s ease;
}
.ghost-btn:hover {
  background-color: #f1f3f5;
  color: #1f2937;
}
.ghost-primary {
  color: #0d6efd;
}
.ghost-primary:hover {
  background-color: #eef5ff;
  color: #0a58ca;
}
.btn-mini {
  padding: 2px 7px;
  font-size: var(--fs-meta, 13px);
}
</style>
