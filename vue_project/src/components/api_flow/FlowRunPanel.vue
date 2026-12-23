<template>
  <div class="flow-run-panel">
    <div v-if="loading" class="text-muted py-4 text-center">加载中...</div>
    <template v-else-if="tool">
      <!-- 环境与域名选择栏 -->
      <div class="env-bar">
        <div class="env-item">
          <span class="text-muted">域名</span>
          <select class="form-select form-select-sm" v-model="domain_id" style="width: 265px">
            <option v-for="d in domains" :key="d.id" :value="d.id">
              {{ d.name }} ({{ d.domain }})
            </option>
          </select>
        </div>
        <div class="env-item">
          <span class="text-muted">环境</span>
          <select class="form-select form-select-sm" v-model="env_id" style="width: 145px">
            <option v-for="e in envs" :key="e.id" :value="e.id">
              {{ e.name }} ({{ e.env }})
            </option>
          </select>
        </div>
        <label class="form-check-label env-check">
          <input type="checkbox" class="form-check-input me-1" v-model="force_refresh_token">
          强制刷新 Token
        </label>
      </div>

      <!-- 主体：左结果（延续旧 run_tools 布局体验）/ 右入参，或并排 -->
      <div class="run-grid mt-3">
        <!-- 左侧：开始构造按钮 + 结果展示 -->
        <div class="run-left">
          <div class="d-flex align-items-center gap-2 mb-3">
            <button
              class="btn-action-green btn-action-lg flex-grow-1"
              :disabled="running"
              @click="execute"
            >
              {{ running ? '正在构造...' : '开始构造' }}
            </button>
            <button class="ghost-btn" :disabled="running" @click="reset_defaults">重置</button>
          </div>

          <div v-if="!run_result" class="result-placeholder">
            构造结果将显示在此处
          </div>
          <template v-else>
            <div class="status-line mb-2" :class="run_result.code === 0 ? 'status-ok' : 'status-err'">
              {{ run_result.code === 0 ? '构造成功' : '构造失败' }}：{{ run_result.msg || '' }}
            </div>

            <!-- 提取结果（点击值复制） -->
            <div v-if="extracted_entries.length > 0" class="mb-2">
              <div class="res-label mb-1">提取结果（点击值可复制）</div>
              <table class="table table-sm table-bordered mb-0 res-table">
                <tbody>
                  <tr v-for="entry in extracted_entries" :key="entry.key">
                    <td class="bg-light fw-semibold" style="width: 36%">{{ entry.key }}</td>
                    <td class="font-monospace copy-cell" title="点击复制" @click="copy_text(entry.text)">
                      {{ entry.text }}
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>

            <div v-if="run_result.ErrorMsg" class="mb-2">
              <div class="res-label text-danger mb-1">错误详情</div>
              <pre class="raw-box text-danger">{{ run_result.ErrorMsg }}</pre>
            </div>

            <div>
              <div class="d-flex justify-content-between align-items-center mb-1">
                <span class="res-label">完整返回</span>
                <button class="ghost-btn ghost-primary py-0" @click="copy_text(raw_json_str)">复制</button>
              </div>
              <pre class="raw-box">{{ raw_json_str }}</pre>
            </div>
          </template>
        </div>

        <!-- 右侧：表单入参 -->
        <div class="run-right">
          <div v-if="!tool.all_inputs || tool.all_inputs.length === 0" class="text-muted small py-3">
            该工具无需填写表单入参，直接点击左侧「开始构造」即可。
          </div>
          <div v-for="(inp, idx) in tool.all_inputs" :key="inp.par_name || idx" class="mb-3">
            <label class="form-label small fw-semibold mb-1 d-flex align-items-center gap-2">
              <span>
                <span v-if="inp.need_user" class="text-danger me-1">*</span>
                {{ inp.des || inp.par_name }}
              </span>
              <code class="text-muted fw-normal">{{ '{#' + inp.par_name + '#}' }}</code>
              <span v-if="inp.type === 'account'" class="account-tag">
                {{ (inp.system || 'oss').toUpperCase() }} 自动鉴权
              </span>
            </label>

            <input
              v-if="inp.type === 'text'"
              type="text"
              class="form-control form-control-sm soft-input"
              v-model="form_data[inp.par_name]"
              :placeholder="inp.help_text || '请输入...'"
            >

            <div v-else-if="inp.type === 'account'" class="input-group input-group-sm">
              <input
                type="text"
                class="form-control soft-input"
                v-model="form_data[inp.par_name]"
                :placeholder="inp.help_text || '输入测试用户名（自动换 Token）'"
              >
              <select
                v-if="env_accounts.length > 0"
                class="form-select"
                style="max-width: 175px"
                @change="pick_account(inp.par_name, $event)"
              >
                <option value="">快捷选角色...</option>
                <option v-for="acc in env_accounts" :key="acc.id" :value="acc.username">
                  {{ role_text(acc.role) }} ({{ acc.username }})
                </option>
              </select>
            </div>

            <div v-else-if="inp.type === 'radio'" class="pt-1">
              <label
                v-for="(opt, oi) in inp.data || []"
                :key="oi"
                class="form-check form-check-inline"
              >
                <input
                  class="form-check-input"
                  type="radio"
                  :name="'flow_radio_' + tool.id + '_' + inp.par_name"
                  :value="opt.value"
                  v-model="form_data[inp.par_name]"
                >
                <span class="form-check-label small">{{ opt.des || opt.value }}</span>
              </label>
            </div>

            <div v-else-if="inp.type === 'checkbox'" class="pt-1">
              <label
                v-for="(opt, oi) in inp.data || []"
                :key="oi"
                class="form-check form-check-inline"
              >
                <input
                  class="form-check-input"
                  type="checkbox"
                  :value="opt.value"
                  v-model="form_data[inp.par_name]"
                >
                <span class="form-check-label small">{{ opt.des || opt.value }}</span>
              </label>
            </div>

            <select
              v-else-if="inp.type === 'select'"
              class="form-select form-select-sm soft-input"
              v-model="form_data[inp.par_name]"
            >
              <option v-for="(opt, oi) in inp.data || []" :key="oi" :value="opt.value">
                {{ opt.des || opt.value }}
              </option>
            </select>
          </div>
        </div>
      </div>
    </template>
    <div v-else class="text-danger py-4 text-center">{{ load_error || '未找到该工具' }}</div>
  </div>
</template>

<script>
import axios from 'axios'
import { roleLabel } from '../api_test/role_labels'

export default {
  name: 'FlowRunPanel',
  props: {
    toolId: {
      type: [Number, String],
      required: true
    },
    toolData: {
      type: Object,
      default: null
    }
  },
  data() {
    return {
      loading: false,
      load_error: '',
      tool: null,
      domains: [],
      envs: [],
      accounts: [],
      domain_id: null,
      env_id: null,
      force_refresh_token: false,
      form_data: {},
      running: false,
      run_result: null
    }
  },
  computed: {
    env_accounts() {
      if (!this.env_id) return []
      return this.accounts.filter(a => a.env_id === this.env_id)
    },
    extracted_entries() {
      if (!this.run_result || typeof this.run_result !== 'object') return []
      const skip = new Set(['code', 'msg', 'ErrorMsg'])
      return Object.keys(this.run_result)
        .filter(k => !skip.has(k))
        .map(k => {
          const v = this.run_result[k]
          const text = (v !== null && typeof v === 'object') ? JSON.stringify(v) : String(v)
          return { key: k, text }
        })
    },
    raw_json_str() {
      if (!this.run_result) return ''
      return JSON.stringify(this.run_result, null, 2)
    }
  },
  watch: {
    toolId() {
      this.init_panel()
    },
    toolData: {
      deep: true,
      handler(val) {
        if (val) {
          this.tool = val
          this.init_form_defaults()
        }
      }
    }
  },
  mounted() {
    this.load_meta()
    this.init_panel()
  },
  methods: {
    role_text(role) {
      return roleLabel(role)
    },
    load_meta() {
      axios.get('/api/flow/meta/').then(res => {
        if (res.data.code !== 0) return
        const d = res.data.data || {}
        this.domains = d.domains || []
        this.envs = d.envs || []
        this.accounts = d.accounts || []
        if (!this.domain_id && this.domains.length > 0) {
          const def = this.domains.find(x => x.is_default) || this.domains[0]
          this.domain_id = def.id
        }
        if (!this.env_id && this.envs.length > 0) {
          const def = this.envs.find(x => x.is_default) || this.envs[0]
          this.env_id = def.id
        }
      })
    },
    init_panel() {
      this.run_result = null
      this.load_error = ''
      if (this.toolData) {
        this.tool = this.toolData
        this.init_form_defaults()
        return
      }
      if (!this.toolId) return
      this.loading = true
      axios.get(`/api/flow/tools/${this.toolId}/`).then(res => {
        if (res.data.code === 0) {
          this.tool = res.data.data.tool
          this.init_form_defaults()
        } else {
          this.tool = null
          this.load_error = res.data.msg || '加载失败'
        }
      }).catch(() => {
        this.tool = null
        this.load_error = '请求工具信息失败'
      }).finally(() => {
        this.loading = false
      })
    },
    init_form_defaults() {
      const form = {}
      const inputs = (this.tool && Array.isArray(this.tool.all_inputs)) ? this.tool.all_inputs : []
      for (const inp of inputs) {
        if (!inp || !inp.par_name) continue
        if (inp.type === 'text' || inp.type === 'account') {
          form[inp.par_name] = inp.default_value !== undefined && inp.default_value !== null ? String(inp.default_value) : ''
        } else if (inp.type === 'radio' || inp.type === 'select') {
          const opts = Array.isArray(inp.data) ? inp.data : []
          const chosen = opts.find(o => o.chose) || opts[0]
          form[inp.par_name] = chosen ? chosen.value : ''
        } else if (inp.type === 'checkbox') {
          const opts = Array.isArray(inp.data) ? inp.data : []
          form[inp.par_name] = opts.filter(o => o.chose).map(o => o.value)
        } else {
          form[inp.par_name] = ''
        }
      }
      this.form_data = form
    },
    reset_defaults() {
      this.init_form_defaults()
      this.run_result = null
    },
    pick_account(par_name, ev) {
      const val = ev.target.value
      if (val) {
        this.$set(this.form_data, par_name, val)
      }
      ev.target.value = ''
    },
    execute() {
      if (!this.tool) return
      this.running = true
      this.run_result = null
      axios.post('/api/flow/run/', {
        tool_id: this.tool.id,
        user_data: this.form_data,
        domain_id: this.domain_id,
        env_id: this.env_id,
        force_refresh_token: this.force_refresh_token
      }).then(res => {
        this.run_result = res.data.data || { code: res.data.code, msg: res.data.msg }
      }).catch(err => {
        this.run_result = { code: -1, msg: '网络或服务异常：' + (err.message || err) }
      }).finally(() => {
        this.running = false
      })
    },
    copy_text(text) {
      if (!text) return
      if (this.$copyText) {
        this.$copyText(text)
      } else if (navigator.clipboard) {
        navigator.clipboard.writeText(text)
      }
    }
  }
}
</script>

<style scoped>
.flow-run-panel {
  display: flex;
  flex-direction: column;
  height: 100%;
}
.env-bar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 12px;
  padding: 9px 12px;
  background: #f8f9fa;
  border-radius: 5px;
  text-align: left;
  font-size: var(--fs-body, 15px);
}
.env-item {
  display: flex;
  align-items: center;
  gap: 6px;
}
.env-check {
  font-size: var(--fs-body, 15px);
  cursor: pointer;
  margin-left: auto;
}
.run-grid {
  display: flex;
  gap: 18px;
  text-align: left;
  flex: 1;
}
.run-left {
  width: 42%;
  min-width: 240px;
  padding-right: 16px;
  border-right: 1px solid #eceef0;
  display: flex;
  flex-direction: column;
}
.run-right {
  flex: 1;
  min-width: 0;
}
.run-main-btn {
  border: none;
  background: #ebf1f8;
  color: #1f4e8c;
  font-size: var(--fs-side-item, 16px);
  font-weight: 500;
  padding: 8px 14px;
  border-radius: 4px;
  cursor: pointer;
  transition: background-color 0.15s ease;
}
.run-main-btn:hover:not(:disabled) {
  background: #dce7f5;
}
.run-main-btn:disabled {
  opacity: 0.65;
  cursor: not-allowed;
}
.ghost-btn {
  border: none;
  background: transparent;
  color: #555;
  font-size: var(--fs-table-sm, 14px);
  padding: 5px 8px;
  border-radius: 4px;
  cursor: pointer;
  transition: background-color 0.15s ease, color 0.15s ease;
}
.ghost-btn:hover {
  background-color: #f1f3f5;
  color: #222;
}
.ghost-primary {
  color: #0d6efd;
}
.ghost-primary:hover {
  background-color: #eef5ff;
}
.soft-input {
  background-color: #f6f8fb;
  border-color: #e4e8ee;
}
.soft-input:focus {
  background-color: #fff;
}
.account-tag {
  font-size: 11px;
  font-weight: 400;
  color: #0b5ed7;
  background: #eef5ff;
  padding: 1px 6px;
  border-radius: 3px;
}
.res-label {
  font-size: var(--fs-table-sm, 14px);
  color: #6b7280;
}
.res-table {
  font-size: var(--fs-table-sm, 14px);
}
.result-placeholder {
  color: #9aa0a6;
  font-size: var(--fs-table-sm, 14px);
  flex: 1;
  min-height: 220px;
  display: flex;
  align-items: center;
  justify-content: center;
  background: #fafafa;
  border-radius: 4px;
}
.status-line {
  font-size: var(--fs-table-sm, 14px);
  padding: 6px 10px;
  border-radius: 4px;
}
.status-ok {
  background: #edf7f0;
  color: #146c43;
}
.status-err {
  background: #fdecec;
  color: #b02a37;
}
.copy-cell {
  cursor: pointer;
  word-break: break-all;
}
.copy-cell:hover {
  background-color: #eef6ff;
}
.run-right .form-label,
.run-right .form-check-label {
  font-size: var(--fs-body, 15px) !important;
}
.run-right .form-control,
.run-right .form-select {
  font-size: var(--fs-body, 15px);
}
.raw-box {
  background: #fafafa;
  border: 1px solid #eceef0;
  border-radius: 4px;
  padding: 8px 10px;
  font-size: var(--fs-meta, 13px);
  max-height: 240px;
  overflow: auto;
  white-space: pre-wrap;
  word-break: break-all;
  margin-bottom: 0;
}
</style>
