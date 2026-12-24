<template>
  <div v-if="visible" class="modal-mask" @click.self="$emit('close')">
    <div class="modal-box schedule-modal">
      <div class="modal-head">
        <h6 class="mb-0 fw-semibold">{{ isEdit ? '编辑定时任务' : '新建定时任务' }}</h6>
        <button type="button" class="ghost-btn" @click="$emit('close')">✕</button>
      </div>

      <div class="modal-body-box text-start">
        <!-- 1. 基础信息 -->
        <div class="section-block">
          <div class="section-title">基础信息</div>
          <div class="form-grid-2">
            <div>
              <label class="form-label field-label">任务名称 <span class="text-danger">*</span></label>
              <input
                type="text"
                class="form-control form-control-sm"
                v-model="form.name"
                placeholder="如：习题全学科-每天早9点巡检"
              >
            </div>
            <div>
              <label class="form-label field-label">任务说明</label>
              <input
                type="text"
                class="form-control form-control-sm"
                v-model="form.description"
                placeholder="简述用途（可选）"
              >
            </div>
          </div>
        </div>

        <!-- 2. 触发频率（高自定义） -->
        <div class="section-block">
          <div class="section-title">触发频率</div>
          <div class="mode-tabs">
            <button
              v-for="m in modeTabs"
              :key="m.key"
              type="button"
              class="mode-tab"
              :class="{ active: form.schedule_mode === m.key }"
              @click="switchMode(m.key)"
            >
              {{ m.label }}
            </button>
          </div>

          <!-- 固定间隔 -->
          <div v-if="form.schedule_mode === 'interval'" class="freq-box">
            <div class="d-flex align-items-center gap-2 flex-wrap">
              <span class="freq-text">每隔</span>
              <input
                type="number"
                min="1"
                class="form-control form-control-sm"
                style="width: 96px"
                v-model.number="intervalCfg.every"
                @change="refreshPreview"
              >
              <select
                class="form-select form-select-sm"
                style="width: 96px"
                v-model="intervalCfg.unit"
                @change="refreshPreview"
              >
                <option value="minutes">分钟</option>
                <option value="hours">小时</option>
              </select>
              <span class="freq-text">执行一次</span>
              <div class="quick-chips ms-auto">
                <button type="button" class="chip-btn" @click="setIntervalQuick(15, 'minutes')">15分钟</button>
                <button type="button" class="chip-btn" @click="setIntervalQuick(30, 'minutes')">30分钟</button>
                <button type="button" class="chip-btn" @click="setIntervalQuick(1, 'hours')">1小时</button>
                <button type="button" class="chip-btn" @click="setIntervalQuick(4, 'hours')">4小时</button>
              </div>
            </div>
          </div>

          <!-- 每天多时间点 -->
          <div v-else-if="form.schedule_mode === 'daily'" class="freq-box">
            <div class="d-flex align-items-center gap-2 flex-wrap">
              <span class="freq-text">每天触发时间点：</span>
              <div
                v-for="(t, idx) in dailyCfg.times"
                :key="idx"
                class="time-chip"
              >
                <input
                  type="time"
                  class="form-control form-control-sm time-input"
                  v-model="dailyCfg.times[idx]"
                  @change="refreshPreview"
                >
                <button
                  v-if="dailyCfg.times.length > 1"
                  type="button"
                  class="time-del"
                  title="移除时间点"
                  @click="removeDailyTime(idx)"
                >×</button>
              </div>
              <button type="button" class="chip-btn" @click="addDailyTime">+ 添加时间点</button>
            </div>
          </div>

          <!-- 每周 -->
          <div v-else-if="form.schedule_mode === 'weekly'" class="freq-box">
            <div class="d-flex align-items-center gap-2 flex-wrap mb-2">
              <span class="freq-text">选择星期：</span>
              <button
                v-for="d in weekdayOptions"
                :key="d.val"
                type="button"
                class="weekday-pill"
                :class="{ active: weeklyCfg.days.includes(d.val) }"
                @click="toggleWeekday(d.val)"
              >
                {{ d.label }}
              </button>
              <div class="quick-chips ms-auto">
                <button type="button" class="chip-btn" @click="setWeekdaysQuick([1,2,3,4,5])">工作日</button>
                <button type="button" class="chip-btn" @click="setWeekdaysQuick([1,2,3,4,5,6,7])">每天</button>
              </div>
            </div>
            <div class="d-flex align-items-center gap-2">
              <span class="freq-text">触发时间：</span>
              <input
                type="time"
                class="form-control form-control-sm time-input"
                v-model="weeklyCfg.time"
                @change="refreshPreview"
              >
            </div>
          </div>

          <!-- 自定义 Cron -->
          <div v-else-if="form.schedule_mode === 'cron'" class="freq-box">
            <div class="d-flex align-items-center gap-2 flex-wrap mb-2">
              <input
                type="text"
                class="form-control form-control-sm font-monospace"
                style="max-width: 280px"
                v-model="cronCfg.expr"
                placeholder="分 时 日 月 周，如 */30 9-21 * * 1-5"
                @change="refreshPreview"
              >
              <button type="button" class="chip-btn" @click="refreshPreview">校验预览</button>
              <span class="text-muted small">5位：分(0-59) 时(0-23) 日(1-31) 月(1-12) 周(0/7=日,1-6=一至六)</span>
            </div>
            <div class="quick-chips">
              <button type="button" class="chip-btn" @click="setCronQuick('*/30 9-21 * * 1-5')">工作日白天每30分</button>
              <button type="button" class="chip-btn" @click="setCronQuick('0 9,14,18 * * 1-5')">工作日 9/14/18点</button>
              <button type="button" class="chip-btn" @click="setCronQuick('0 8 * * 1')">每周一 08:00</button>
              <button type="button" class="chip-btn" @click="setCronQuick('0 */2 * * *')">每2小时整点</button>
            </div>
          </div>

          <!-- 未来 5 次触发时间预览 -->
          <div class="preview-strip">
            <div v-if="previewError" class="text-danger small">{{ previewError }}</div>
            <template v-else>
              <div class="preview-head">
                <span class="preview-desc">{{ previewDesc || '未来触发时间预览' }}</span>
                <span class="text-muted small">（北京时间）</span>
              </div>
              <div class="preview-times">
                <span v-for="(t, i) in previewTimes" :key="i" class="preview-tag">{{ t }}</span>
              </div>
            </template>
          </div>
        </div>

        <!-- 3. 任务执行配置（单选：日志巡检 / 自定义脚本） -->
        <div class="section-block">
          <div class="d-flex align-items-center justify-content-between flex-wrap gap-2 mb-2">
            <div class="section-title mb-0">任务执行配置</div>
            <div class="d-flex align-items-center gap-3">
              <label class="form-check form-check-inline mb-0 small fw-semibold">
                <input type="radio" class="form-check-input" value="log_inspector" v-model="form.task_type">
                <span class="form-check-label">日志巡检</span>
              </label>
              <label class="form-check form-check-inline mb-0 small fw-semibold">
                <input type="radio" class="form-check-input" value="custom_script" v-model="form.task_type">
                <span class="form-check-label">自定义脚本</span>
              </label>
            </div>
          </div>

          <!-- 3A. 日志巡检表单 -->
          <template v-if="form.task_type === 'log_inspector'">
            <div class="form-grid-3">
              <div>
                <label class="form-label field-label">目标业务 <span class="text-danger">*</span></label>
                <select class="form-select form-select-sm" v-model.number="form.business_id" @change="onBusinessChange">
                  <option v-for="b in businesses" :key="b.id" :value="b.id">{{ b.name }}</option>
                </select>
              </div>
              <div>
                <label class="form-label field-label">学科范围</label>
                <select class="form-select form-select-sm" v-model="form.subject">
                  <option v-for="s in subjects" :key="s.key" :value="s.key">
                    {{ s.label }}{{ s.envs && s.envs.length ? ` (${s.envs.join('/')})` : '' }}
                  </option>
                </select>
              </div>
              <div>
                <label class="form-label field-label">巡检时间窗口</label>
                <select class="form-select form-select-sm" v-model.number="form.window_hours">
                  <option v-for="w in windowOptions" :key="w.value" :value="w.value">{{ w.label }}</option>
                </select>
              </div>
            </div>

            <div v-if="selectedBusiness" class="wecom-hint mt-2">
              <span v-if="selectedBusiness.has_wecom || selectedBusiness.has_dingtalk" class="badge-wecom-ok">
                ✓ 该业务已配置推送机器人（{{ [selectedBusiness.has_wecom && '企微群', selectedBusiness.has_dingtalk && '钉钉群'].filter(Boolean).join(' + ') }}），每次巡检完成后自动推送结果到群
              </span>
              <span v-else class="badge-wecom-none">
                该业务暂未配置企微 / 钉钉群 Webhook（可在「日志巡检 → + 管理业务」中填写）
              </span>
            </div>

            <div class="mt-2">
              <label class="form-label field-label">巡检类型 <span class="text-danger">*</span></label>
              <div class="scope-box">
                <label v-for="sc in scopeRegistry" :key="sc.scope_type" class="form-check form-check-inline mb-0">
                  <input
                    type="checkbox"
                    class="form-check-input"
                    :value="sc.scope_type"
                    v-model="form.scopes"
                  >
                  <span class="form-check-label small">{{ sc.label }}</span>
                </label>
              </div>
            </div>
          </template>

          <!-- 3B. 自定义脚本表单 -->
          <template v-else-if="form.task_type === 'custom_script'">
            <div class="freq-box">
              <div class="mb-2">
                <label class="form-label field-label">
                  上传脚本文件 <span class="text-danger">*</span>
                  <span class="text-muted fw-normal">（支持 .py / .bat / .cmd / .ps1，最大 2MB）</span>
                </label>
                <div class="d-flex align-items-center gap-2 flex-wrap">
                  <input
                    ref="scriptFileInput"
                    type="file"
                    accept=".py,.bat,.cmd,.ps1"
                    class="form-control form-control-sm"
                    style="max-width: 340px"
                    :disabled="uploadingScript"
                    @change="handleScriptUpload"
                  >
                  <span v-if="uploadingScript" class="small text-primary">上传中…</span>
                  <span v-else-if="form.script_filename" class="script-uploaded-pill">
                    ✓ 已上传：{{ form.original_filename || form.script_filename }}
                  </span>
                </div>
              </div>

              <div class="form-grid-2 mt-2">
                <div>
                  <label class="form-label field-label">命令行参数（可选）</label>
                  <input
                    type="text"
                    class="form-control form-control-sm font-monospace"
                    v-model="form.script_args"
                    placeholder="如：--env test --limit 50"
                  >
                </div>
                <div>
                  <label class="form-label field-label">单次超时时间（分钟，1~120）</label>
                  <input
                    type="number"
                    min="1"
                    max="120"
                    class="form-control form-control-sm"
                    v-model.number="form.timeout_minutes"
                  >
                </div>
              </div>
            </div>
          </template>
        </div>

        <!-- 4. 运行保护 -->
        <div class="section-block mb-0">
          <div class="d-flex align-items-center justify-content-between flex-wrap gap-3">
            <div class="d-flex align-items-center gap-3">
              <span class="field-label mb-0">防重入策略：</span>
              <label class="form-check form-check-inline mb-0 small">
                <input type="radio" class="form-check-input" value="skip" v-model="form.overlap_policy">
                <span class="form-check-label">上轮未完自动跳过（推荐）</span>
              </label>
              <label class="form-check form-check-inline mb-0 small">
                <input type="radio" class="form-check-input" value="allow" v-model="form.overlap_policy">
                <span class="form-check-label">允许触发</span>
              </label>
            </div>
            <label class="form-check mb-0 small fw-semibold">
              <input type="checkbox" class="form-check-input" v-model="form.is_enabled">
              <span class="form-check-label">保存后立即启用</span>
            </label>
          </div>
        </div>
      </div>

      <div class="modal-foot">
        <button type="button" class="ghost-btn" @click="$emit('close')">取消</button>
        <button type="button" class="btn-action-green" :disabled="saving" @click="handleSave">
          {{ saving ? '保存中…' : '保存任务' }}
        </button>
      </div>
    </div>
  </div>
</template>

<script>
import api from '../../api'

export default {
  name: 'ScheduleEditModal',
  props: {
    visible: { type: Boolean, default: false },
    task: { type: Object, default: null },
    businesses: { type: Array, default: () => [] },
    subjects: { type: Array, default: () => [] },
    scopeRegistry: { type: Array, default: () => [] },
    windowOptions: { type: Array, default: () => [] }
  },
  data() {
    return {
      saving: false,
      uploadingScript: false,
      modeTabs: [
        { key: 'interval', label: '固定间隔' },
        { key: 'daily', label: '每天' },
        { key: 'weekly', label: '每周' },
        { key: 'cron', label: '自定义 Cron' }
      ],
      weekdayOptions: [
        { val: 1, label: '周一' },
        { val: 2, label: '周二' },
        { val: 3, label: '周三' },
        { val: 4, label: '周四' },
        { val: 5, label: '周五' },
        { val: 6, label: '周六' },
        { val: 7, label: '周日' }
      ],
      form: this.defaultForm(),
      intervalCfg: { every: 30, unit: 'minutes' },
      dailyCfg: { times: ['09:00'] },
      weeklyCfg: { days: [1, 2, 3, 4, 5], time: '09:00' },
      cronCfg: { expr: '*/30 9-21 * * 1-5' },
      previewDesc: '',
      previewTimes: [],
      previewError: ''
    }
  },
  computed: {
    isEdit() {
      return Boolean(this.task && this.task.id)
    },
    selectedBusiness() {
      return this.businesses.find(b => b.id === this.form.business_id) || null
    }
  },
  watch: {
    visible(val) {
      if (val) {
        this.initForm()
        this.refreshPreview()
      }
    }
  },
  methods: {
    defaultForm() {
      const firstBiz = this.businesses && this.businesses[0]
      return {
        id: null,
        name: '',
        task_type: 'log_inspector',
        description: '',
        schedule_mode: 'daily',
        business_id: firstBiz ? firstBiz.id : null,
        subject: 'all',
        window_hours: 24,
        scopes: firstBiz && firstBiz.enabled_scopes ? [...firstBiz.enabled_scopes] : ['error', 'timeout', 'open_error'],
        script_filename: '',
        original_filename: '',
        script_args: '',
        timeout_minutes: 10,
        overlap_policy: 'skip',
        is_enabled: true
      }
    },
    initForm() {
      this.intervalCfg = { every: 30, unit: 'minutes' }
      this.dailyCfg = { times: ['09:00'] }
      this.weeklyCfg = { days: [1, 2, 3, 4, 5], time: '09:00' }
      this.cronCfg = { expr: '*/30 9-21 * * 1-5' }

      if (this.task && this.task.id) {
        const tp = this.task.task_params || {}
        const sc = this.task.schedule_config || {}
        const firstBiz = this.businesses[0]
        this.form = {
          id: this.task.id,
          name: this.task.name || '',
          task_type: this.task.task_type || 'log_inspector',
          description: this.task.description || '',
          schedule_mode: this.task.schedule_mode || 'daily',
          business_id: tp.business_id || (firstBiz ? firstBiz.id : null),
          subject: tp.subject || 'all',
          window_hours: tp.window_hours || 24,
          scopes: Array.isArray(tp.scopes) && tp.scopes.length
            ? [...tp.scopes]
            : (firstBiz && firstBiz.enabled_scopes ? [...firstBiz.enabled_scopes] : ['error', 'timeout', 'open_error']),
          script_filename: tp.script_filename || '',
          original_filename: tp.original_filename || tp.script_filename || '',
          script_args: tp.args || '',
          timeout_minutes: tp.timeout_minutes || 10,
          overlap_policy: this.task.overlap_policy || 'skip',
          is_enabled: this.task.is_enabled !== false
        }
        if (this.form.schedule_mode === 'interval') {
          this.intervalCfg = { every: sc.every || 30, unit: sc.unit || 'minutes' }
        } else if (this.form.schedule_mode === 'daily') {
          this.dailyCfg = { times: Array.isArray(sc.times) && sc.times.length ? [...sc.times] : ['09:00'] }
        } else if (this.form.schedule_mode === 'weekly') {
          this.weeklyCfg = {
            days: Array.isArray(sc.days) && sc.days.length ? [...sc.days] : [1, 2, 3, 4, 5],
            time: sc.time || '09:00'
          }
        } else if (this.form.schedule_mode === 'cron') {
          this.cronCfg = { expr: sc.expr || '*/30 9-21 * * 1-5' }
        }
      } else {
        this.form = this.defaultForm()
      }
    },
    currentScheduleConfig() {
      const mode = this.form.schedule_mode
      if (mode === 'interval') return { ...this.intervalCfg }
      if (mode === 'daily') return { times: [...this.dailyCfg.times] }
      if (mode === 'weekly') return { days: [...this.weeklyCfg.days], time: this.weeklyCfg.time }
      return { expr: this.cronCfg.expr }
    },
    switchMode(mode) {
      this.form.schedule_mode = mode
      this.refreshPreview()
    },
    setIntervalQuick(every, unit) {
      this.intervalCfg = { every, unit }
      this.refreshPreview()
    },
    addDailyTime() {
      this.dailyCfg.times.push('18:00')
      this.refreshPreview()
    },
    removeDailyTime(idx) {
      this.dailyCfg.times.splice(idx, 1)
      this.refreshPreview()
    },
    toggleWeekday(val) {
      const idx = this.weeklyCfg.days.indexOf(val)
      if (idx >= 0) {
        if (this.weeklyCfg.days.length > 1) {
          this.weeklyCfg.days.splice(idx, 1)
        }
      } else {
        this.weeklyCfg.days.push(val)
      }
      this.refreshPreview()
    },
    setWeekdaysQuick(days) {
      this.weeklyCfg.days = [...days]
      this.refreshPreview()
    },
    setCronQuick(expr) {
      this.cronCfg.expr = expr
      this.refreshPreview()
    },
    onBusinessChange() {
      const biz = this.selectedBusiness
      if (biz && Array.isArray(biz.enabled_scopes) && biz.enabled_scopes.length) {
        this.form.scopes = [...biz.enabled_scopes]
      }
    },
    async refreshPreview() {
      this.previewError = ''
      try {
        const res = await fetch('/api/schedules/preview/', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            schedule_mode: this.form.schedule_mode,
            schedule_config: this.currentScheduleConfig(),
            count: 5
          })
        })
        const json = await res.json()
        if (json.code === 0 && json.data) {
          this.previewDesc = json.data.schedule_desc || ''
          this.previewTimes = json.data.next_runs || []
        } else {
          this.previewError = json.message || '频率配置非法'
          this.previewTimes = []
        }
      } catch (e) {
        this.previewError = '预览失败：' + e.message
        this.previewTimes = []
      }
    },
    async handleScriptUpload(event) {
      const file = event.target && event.target.files && event.target.files[0]
      if (!file) return
      const formData = new FormData()
      formData.append('file', file)
      this.uploadingScript = true
      try {
        const res = await api.post('/api/schedules/upload_script/', formData, {
          headers: { 'Content-Type': 'multipart/form-data' }
        })
        const d = res.data.data || {}
        this.form.script_filename = d.script_filename || ''
        this.form.original_filename = d.original_filename || file.name
      } catch (e) {
        if (this.$refs.scriptFileInput) {
          this.$refs.scriptFileInput.value = ''
        }
      } finally {
        this.uploadingScript = false
      }
    },
    async handleSave() {
      if (!this.form.name.trim()) {
        alert('请填写任务名称')
        return
      }
      let taskParams = {}
      if (this.form.task_type === 'log_inspector') {
        if (!this.form.business_id) {
          alert('请选择目标业务')
          return
        }
        if (!this.form.scopes.length) {
          alert('请至少勾选 1 个巡检类型')
          return
        }
        taskParams = {
          business_id: this.form.business_id,
          subject: this.form.subject,
          window_hours: this.form.window_hours,
          scopes: this.form.scopes
        }
      } else if (this.form.task_type === 'custom_script') {
        if (!this.form.script_filename) {
          alert('请先上传要执行的脚本文件')
          return
        }
        taskParams = {
          script_filename: this.form.script_filename,
          original_filename: this.form.original_filename || this.form.script_filename,
          args: (this.form.script_args || '').trim(),
          timeout_minutes: this.form.timeout_minutes || 10
        }
      }

      this.saving = true
      try {
        const payload = {
          id: this.form.id,
          name: this.form.name.trim(),
          task_type: this.form.task_type,
          description: (this.form.description || '').trim(),
          schedule_mode: this.form.schedule_mode,
          schedule_config: this.currentScheduleConfig(),
          task_params: taskParams,
          overlap_policy: this.form.overlap_policy,
          is_enabled: this.form.is_enabled
        }
        const res = await api.post('/api/schedules/save/', payload)
        this.$emit('saved', res.data.data)
      } finally {
        this.saving = false
      }
    }
  }
}
</script>

<style scoped>
.modal-mask {
  position: fixed;
  inset: 0;
  background: rgba(15, 23, 42, 0.4);
  z-index: 1050;
  display: flex;
  align-items: center;
  justify-content: center;
}
.schedule-modal {
  background: #fff;
  border-radius: 10px;
  width: 760px;
  max-width: calc(100vw - 32px);
  max-height: calc(100vh - 48px);
  display: flex;
  flex-direction: column;
  overflow: hidden;
  box-shadow: 0 12px 36px rgba(15, 23, 42, 0.2);
}
.modal-head {
  padding: 13px 18px;
  border-bottom: 1px solid #eff1f4;
  display: flex;
  align-items: center;
  justify-content: space-between;
  background: #fafbfc;
}
.modal-body-box {
  padding: 16px 20px;
  overflow-y: auto;
}
.modal-foot {
  padding: 10px 18px;
  border-top: 1px solid #eff1f4;
  display: flex;
  justify-content: flex-end;
  gap: 8px;
  background: #fafbfc;
}
.section-block {
  margin-bottom: 16px;
  padding-bottom: 14px;
  border-bottom: 1px solid #f1f3f5;
}
.section-title {
  font-size: var(--fs-table-sm, 14px);
  font-weight: 600;
  color: #1f2937;
  margin-bottom: 10px;
}
.field-label {
  font-size: var(--fs-meta, 13px);
  font-weight: 600;
  color: #4b5563;
  margin-bottom: 4px;
}
.form-grid-2 {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 12px;
}
.form-grid-3 {
  display: grid;
  grid-template-columns: 1fr 1fr 1fr;
  gap: 12px;
}
.mode-tabs {
  display: flex;
  gap: 6px;
  margin-bottom: 10px;
}
.mode-tab {
  border: 1px solid #d1d5db;
  background: #f9fafb;
  color: #374151;
  border-radius: 6px;
  padding: 4px 12px;
  font-size: var(--fs-table-sm, 14px);
  cursor: pointer;
  transition: all 0.15s ease;
}
.mode-tab:hover {
  border-color: #2563eb;
  color: #2563eb;
}
.mode-tab.active {
  background: #eff6ff;
  border-color: #2563eb;
  color: #1d4ed8;
  font-weight: 600;
}
.freq-box {
  background: #f8fafc;
  border: 1px solid #e5e7eb;
  border-radius: 8px;
  padding: 12px;
}
.freq-text {
  font-size: var(--fs-table-sm, 14px);
  color: #374151;
}
.quick-chips {
  display: inline-flex;
  flex-wrap: wrap;
  gap: 6px;
}
.chip-btn {
  border: 1px solid #d1d5db;
  background: #fff;
  color: #4b5563;
  border-radius: 999px;
  padding: 2px 10px;
  font-size: 12px;
  cursor: pointer;
}
.chip-btn:hover {
  border-color: #2563eb;
  color: #2563eb;
  background: #eff6ff;
}
.time-chip {
  display: inline-flex;
  align-items: center;
  gap: 4px;
}
.time-input {
  width: 112px;
}
.time-del {
  border: none;
  background: #fee2e2;
  color: #dc2626;
  width: 22px;
  height: 22px;
  border-radius: 50%;
  line-height: 20px;
  padding: 0;
  cursor: pointer;
}
.weekday-pill {
  border: 1px solid #d1d5db;
  background: #fff;
  color: #374151;
  border-radius: 6px;
  padding: 3px 10px;
  font-size: 13px;
  cursor: pointer;
}
.weekday-pill.active {
  background: #2563eb;
  border-color: #2563eb;
  color: #fff;
  font-weight: 600;
}
.preview-strip {
  margin-top: 10px;
  padding: 8px 12px;
  background: #f0fdf4;
  border: 1px solid #bbf7d0;
  border-radius: 6px;
}
.preview-head {
  font-size: 13px;
  color: #166534;
  font-weight: 600;
  margin-bottom: 6px;
}
.preview-times {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}
.preview-tag {
  font-family: Consolas, Monaco, monospace;
  font-size: 12px;
  background: #fff;
  border: 1px solid #86efac;
  color: #15803d;
  padding: 2px 8px;
  border-radius: 4px;
}
.wecom-hint {
  font-size: 12px;
}
.badge-wecom-ok {
  color: #15803d;
  background: #dcfce7;
  padding: 3px 10px;
  border-radius: 999px;
  display: inline-block;
}
.badge-wecom-none {
  color: #92400e;
  background: #fef3c7;
  padding: 3px 10px;
  border-radius: 999px;
  display: inline-block;
}
.script-uploaded-pill {
  font-size: 12px;
  font-weight: 600;
  color: #15803d;
  background: #dcfce7;
  padding: 3px 10px;
  border-radius: 999px;
}
.scope-box {
  padding: 8px 12px;
  border: 1px solid #e5e7eb;
  border-radius: 6px;
  background: #f9fafb;
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
}
.ghost-btn {
  display: inline-block;
  border: none;
  background: transparent;
  color: #555;
  font-size: var(--fs-btn, 15px);
  padding: 5px 10px;
  border-radius: 5px;
  cursor: pointer;
  line-height: 1.4;
}
.ghost-btn:hover {
  background-color: #f1f3f5;
  color: #1f2937;
}
</style>
