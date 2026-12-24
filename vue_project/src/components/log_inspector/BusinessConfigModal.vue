<template>
  <div v-if="visible" class="modal-mask" @click.self="$emit('close')">
    <div class="modal-dialog-box">
      <div class="modal-hdr">
        <h5 class="mb-0">业务巡检配置管理</h5>
        <button type="button" class="btn-close" @click="$emit('close')"></button>
      </div>

      <div class="modal-body-split">
        <!-- 左侧业务列表 -->
        <div class="biz-list-col">
          <button type="button" class="btn btn-sm btn-primary w-100 mb-2" @click="startCreate">
            + 新增业务
          </button>
          <div
            v-for="b in businesses"
            :key="b.id"
            class="biz-list-item"
            :class="{ active: editingId === b.id }"
            @click="selectBiz(b)"
          >
            <div class="fw-semibold">{{ b.name }}</div>
            <div class="small text-muted">{{ b.code }} · {{ b.default_qa_owner || '未设QA' }}</div>
          </div>
        </div>

        <!-- 右侧配置表单 -->
        <div class="biz-form-col">
          <div class="form-grid-2">
            <div>
              <label class="form-label small fw-semibold">业务名称 *</label>
              <input v-model="form.name" type="text" class="form-control form-control-sm" placeholder="如：英语" />
            </div>
            <div>
              <label class="form-label small fw-semibold">业务标识 code *</label>
              <input v-model="form.code" type="text" class="form-control form-control-sm" placeholder="如：english" />
            </div>
          </div>

          <div class="form-grid-3 mt-2">
            <div>
              <label class="form-label small fw-semibold">SLS Endpoint</label>
              <input v-model="form.sls_endpoint" type="text" class="form-control form-control-sm" />
            </div>
            <div>
              <label class="form-label small fw-semibold">SLS Project</label>
              <input v-model="form.sls_project" type="text" class="form-control form-control-sm" placeholder="如：tyty" />
            </div>
            <div>
              <label class="form-label small fw-semibold">SLS Logstore</label>
              <input v-model="form.sls_logstore" type="text" class="form-control form-control-sm" placeholder="如：tyty_dcp_tpems" />
            </div>
          </div>

          <div class="form-grid-2 mt-2">
            <div>
              <label class="form-label small fw-semibold">排除 Topic 前缀（逗号分隔）</label>
              <input v-model="form.topic_exclude_str" type="text" class="form-control form-control-sm" placeholder="vs2_, vs5_, vs6_, vs7_, xs_" />
            </div>
            <div>
              <label class="form-label small fw-semibold">URL 环境过滤 subject_envs（逗号分隔，空=全正式）</label>
              <input v-model="form.subject_envs_str" type="text" class="form-control form-control-sm" placeholder="如：ws, gs, ts" />
            </div>
          </div>

          <div class="form-grid-2 mt-2">
            <div>
              <label class="form-label small fw-semibold">默认开发（提单默认处理人）</label>
              <input v-model="form.default_dev_owner" type="text" class="form-control form-control-sm"/>
            </div>
            <div>
              <label class="form-label small fw-semibold">默认测试（QA）</label>
              <input v-model="form.default_qa_owner" type="text" class="form-control form-control-sm"/>
            </div>
          </div>

          <div class="mt-2">
            <label class="form-label small fw-semibold">巡检范围（enabled_scopes）</label>
            <div class="scope-checkboxes">
              <label v-for="s in scopeRegistry" :key="s.scope_type" class="form-check form-check-inline small">
                <input
                  type="checkbox"
                  class="form-check-input"
                  :value="s.scope_type"
                  v-model="form.enabled_scopes"
                />
                <span class="form-check-label">{{ s.label }}</span>
              </label>
            </div>
          </div>

          <div class="form-grid-4 mt-2">
            <div>
              <label class="form-label small fw-semibold">主窗口(天)</label>
              <input v-model.number="form.window_days" type="number" min="1" class="form-control form-control-sm" />
            </div>
            <div>
              <label class="form-label small fw-semibold">超时阈值(秒)</label>
              <input v-model.number="form.timeout_seconds" type="number" min="1" class="form-control form-control-sm" />
            </div>
            <div>
              <label class="form-label small fw-semibold">手机号窗口(天)</label>
              <input v-model.number="form.security_phone_days" type="number" min="1" class="form-control form-control-sm" />
            </div>
            <div>
              <label class="form-label small fw-semibold">Token窗口(天)</label>
              <input v-model.number="form.security_token_days" type="number" min="1" class="form-control form-control-sm" />
            </div>
          </div>

          <div class="form-grid-3 mt-2">
            <div>
              <label class="form-label small fw-semibold">TAPD 工作区 ID</label>
              <input v-model="form.tapd_workspace_id" type="text" class="form-control form-control-sm" placeholder="如：67615724" />
            </div>
            <div>
              <label class="form-label small fw-semibold">默认 TAPD 迭代 ID</label>
              <input v-model="form.tapd_iteration_id" type="text" class="form-control form-control-sm" />
            </div>
            <div>
              <label class="form-label small fw-semibold">默认迭代名称</label>
              <input v-model="form.tapd_iteration_name" type="text" class="form-control form-control-sm" />
            </div>
          </div>

          <div class="form-grid-3 mt-2">
            <div>
              <label class="form-label small fw-semibold">企微群名 / Webhook</label>
              <input v-model="form.wecom_group" type="text" class="form-control form-control-sm" placeholder="可选" />
            </div>
            <div>
              <label class="form-label small fw-semibold">钉钉群 Webhook</label>
              <input v-model="form.dingtalk_webhook" type="text" class="form-control form-control-sm" placeholder="https://oapi.dingtalk.com/robot/send?access_token=..." />
            </div>
            <div>
              <label class="form-label small fw-semibold">钉钉加签 Secret</label>
              <input v-model="form.dingtalk_secret" type="text" class="form-control form-control-sm" placeholder="选加签时填 SEC...，关键词模式留空" />
            </div>
          </div>

          <div class="form-grid-3 mt-2">
            <div>
              <label class="form-label small fw-semibold">菜单排序</label>
              <input v-model.number="form.sort" type="number" class="form-control form-control-sm" />
            </div>
            <div class="d-flex align-items-end pb-1">
              <label class="form-check small">
                <input v-model="form.is_active" type="checkbox" class="form-check-input" />
                <span class="form-check-label">参与定时巡检</span>
              </label>
            </div>
          </div>

          <div class="modal-ftr mt-3">
            <button
              v-if="editingId"
              type="button"
              class="btn-action-red btn-action-sm me-auto"
              @click="handleDelete"
            >
              删除此业务
            </button>
            <button type="button" class="btn btn-sm btn-secondary" @click="$emit('close')">取消</button>
            <button type="button" class="btn-action-green btn-action-sm" :disabled="saving" @click="handleSave">
              {{ saving ? '保存中…' : '保存配置' }}
            </button>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script>
import api from '../../api'

export default {
  name: 'BusinessConfigModal',
  props: {
    visible: { type: Boolean, default: false },
    businesses: { type: Array, default: () => [] },
    scopeRegistry: { type: Array, default: () => [] },
    defaults: { type: Object, default: () => ({}) }
  },
  data() {
    return {
      editingId: null,
      saving: false,
      form: this.emptyForm()
    }
  },
  watch: {
    visible(val) {
      if (val) {
        if (this.businesses.length) {
          this.selectBiz(this.businesses[0])
        } else {
          this.startCreate()
        }
      }
    }
  },
  methods: {
    emptyForm() {
      const def = this.defaults || {}
      const params = def.analysis_params || {}
      return {
        name: '',
        code: '',
        sls_endpoint: def.sls_endpoint || 'cn-hangzhou.log.aliyuncs.com',
        sls_project: 'tyty',
        sls_logstore: 'tyty_dcp_tpems',
        topic_exclude_str: (def.topic_exclude_prefixes || ['vs2_', 'vs5_', 'vs6_', 'vs7_', 'xs_']).join(', '),
        subject_envs_str: '',
        default_dev_owner: '',
        default_qa_owner: '',
        enabled_scopes: [...(def.enabled_scopes || ['error', 'timeout', 'open_error', 'phone_security', 'token_surge'])],
        window_days: params.window_days || 7,
        timeout_seconds: params.timeout_seconds || 60,
        security_phone_days: params.security_phone_days || 1,
        security_token_days: params.security_token_days || 1,
        tapd_workspace_id: '67615724',
        tapd_iteration_id: '',
        tapd_iteration_name: '',
        wecom_group: '',
        dingtalk_webhook: '',
        dingtalk_secret: '',
        sort: 0,
        is_active: true
      }
    },
    startCreate() {
      this.editingId = null
      this.form = this.emptyForm()
    },
    selectBiz(b) {
      this.editingId = b.id
      const params = b.analysis_params || {}
      this.form = {
        name: b.name || '',
        code: b.code || '',
        sls_endpoint: b.sls_endpoint || 'cn-hangzhou.log.aliyuncs.com',
        sls_project: b.sls_project || '',
        sls_logstore: b.sls_logstore || '',
        topic_exclude_str: (b.topic_exclude_prefixes || []).join(', '),
        subject_envs_str: (b.subject_envs || []).join(', '),
        default_dev_owner: b.default_dev_owner || '',
        default_qa_owner: b.default_qa_owner || '',
        enabled_scopes: [...(b.enabled_scopes || [])],
        window_days: params.window_days || 7,
        timeout_seconds: params.timeout_seconds || 60,
        security_phone_days: params.security_phone_days || 1,
        security_token_days: params.security_token_days || 1,
        tapd_workspace_id: b.tapd_workspace_id || '',
        tapd_iteration_id: b.tapd_iteration_id || '',
        tapd_iteration_name: b.tapd_iteration_name || '',
        wecom_group: b.wecom_group || '',
        dingtalk_webhook: b.dingtalk_webhook || '',
        dingtalk_secret: b.dingtalk_secret || '',
        sort: b.sort || 0,
        is_active: b.is_active !== false
      }
    },
    async handleSave() {
      this.saving = true
      try {
        const payload = {
          id: this.editingId,
          name: this.form.name,
          code: this.form.code,
          sls_endpoint: this.form.sls_endpoint,
          sls_project: this.form.sls_project,
          sls_logstore: this.form.sls_logstore,
          topic_exclude_prefixes: this.form.topic_exclude_str,
          subject_envs: this.form.subject_envs_str,
          default_dev_owner: this.form.default_dev_owner,
          default_qa_owner: this.form.default_qa_owner,
          enabled_scopes: this.form.enabled_scopes,
          analysis_params: {
            window_days: this.form.window_days || 7,
            timeout_seconds: this.form.timeout_seconds || 60,
            security_phone_days: this.form.security_phone_days || 1,
            security_token_days: this.form.security_token_days || 1
          },
          tapd_workspace_id: this.form.tapd_workspace_id,
          tapd_iteration_id: this.form.tapd_iteration_id,
          tapd_iteration_name: this.form.tapd_iteration_name,
          wecom_group: this.form.wecom_group,
          dingtalk_webhook: this.form.dingtalk_webhook,
          dingtalk_secret: this.form.dingtalk_secret,
          sort: this.form.sort,
          is_active: this.form.is_active
        }
        const res = await api.post('/api/log_inspector/businesses/save/', payload)
        this.$emit('saved', res.data.data)
      } finally {
        this.saving = false
      }
    },
    async handleDelete() {
      if (!this.editingId) return
      if (!window.confirm(`确认删除业务「${this.form.name}」吗？（软删除）`)) return
      await api.post('/api/log_inspector/businesses/delete/', { id: this.editingId })
      this.$emit('deleted', this.editingId)
    }
  }
}
</script>

<style scoped>
.modal-mask {
  position: fixed;
  inset: 0;
  background: rgba(0, 0, 0, 0.45);
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: 1050;
}
.modal-dialog-box {
  background: #fff;
  border-radius: 12px;
  width: 900px;
  max-width: calc(100vw - 32px);
  max-height: calc(100vh - 48px);
  display: flex;
  flex-direction: column;
  overflow: hidden;
  box-shadow: 0 12px 40px rgba(0, 0, 0, 0.25);
}
.modal-hdr {
  padding: 14px 20px;
  border-bottom: 1px solid #e5e7eb;
  display: flex;
  justify-content: space-between;
  align-items: center;
}
.modal-body-split {
  display: flex;
  overflow: auto;
  min-height: 440px;
}
.biz-list-col {
  width: 210px;
  flex-shrink: 0;
  border-right: 1px solid #e5e7eb;
  padding: 12px;
  background: #f9fafb;
}
.biz-list-item {
  padding: 8px 10px;
  border-radius: 6px;
  cursor: pointer;
  margin-bottom: 6px;
  font-size: 13px;
}
.biz-list-item:hover { background: #eef2ff; }
.biz-list-item.active { background: #dbeafe; color: #1d4ed8; }
.biz-form-col {
  flex: 1;
  padding: 14px 20px;
  overflow-y: auto;
}
.form-grid-2 { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }
.form-grid-3 { display: grid; grid-template-columns: 1fr 1fr 1fr; gap: 10px; }
.form-grid-4 { display: grid; grid-template-columns: repeat(4, 1fr); gap: 10px; }
.scope-checkboxes {
  padding: 6px 10px;
  border: 1px solid #e5e7eb;
  border-radius: 6px;
  background: #f9fafb;
}
.modal-ftr {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
  padding-top: 10px;
  border-top: 1px solid #e5e7eb;
}
</style>
