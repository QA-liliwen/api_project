<template>
  <div class="text-start" v-if="form">
    <!-- 顶部方法 + URL + 简约操作 -->
    <div class="d-flex align-items-center gap-2 mb-3">
      <div class="input-group input-group-sm flex-grow-1">
        <select
          class="form-select fw-bold method-select"
          :class="'method-' + (form.request_method || 'GET').toLowerCase()"
          style="max-width: 112px"
          v-model="form.request_method"
        >
          <option value="GET">GET</option>
          <option value="POST">POST</option>
          <option value="PUT">PUT</option>
          <option value="DELETE">DELETE</option>
          <option value="PATCH">PATCH</option>
          <option value="HEAD">HEAD</option>
          <option value="OPTIONS">OPTIONS</option>
        </select>
        <input
          type="text"
          class="form-control font-monospace"
          v-model="form.request_url"
          placeholder="https://#domain#/qbank/#env#/..."
        >
      </div>
      <label class="inline-check flex-shrink-0 ms-1">
        <input type="checkbox" class="form-check-input me-1" v-model="form.ifdo">
        <span>启用</span>
      </label>
      <button class="btn-action-green flex-shrink-0" :disabled="saving" @click="save">
        {{ saving ? '保存中...' : '保存步骤' }}
      </button>
      <button class="btn-action-red flex-shrink-0" @click="$emit('delete', form.id)">删除</button>
    </div>

    <!-- 基础参数（6 列整齐网格，上下两行严格对齐） -->
    <div class="meta-grid-bar mb-3">
      <label class="grid-field span-2">
        <span class="field-lbl">步骤名称</span>
        <input type="text" class="form-control form-control-sm" v-model="form.name">
      </label>
      <label class="grid-field span-2">
        <span class="field-lbl">请求体类型</span>
        <select class="form-select form-select-sm" v-model="form.request_body_method">
          <option value="none">none</option>
          <option value="raw_json">raw_json</option>
          <option value="x-www-form-urlencoded">x-www-form-urlencoded</option>
          <option value="form-data">form-data</option>
          <option value="raw_text">raw_text</option>
        </select>
      </label>
      <label class="grid-field">
        <span class="field-lbl">过滤ID</span>
        <input type="text" class="form-control form-control-sm" v-model="form.filter_id" placeholder="单选过滤">
      </label>
      <label class="grid-field">
        <span class="field-lbl">顺序</span>
        <input type="number" class="form-control form-control-sm" v-model.number="form.order">
      </label>

      <label class="grid-field">
        <span class="field-lbl">执行次数</span>
        <input type="number" min="1" class="form-control form-control-sm" v-model.number="form.docounts">
      </label>
      <label class="grid-field">
        <span class="field-lbl">重试次数</span>
        <input type="number" min="0" class="form-control form-control-sm" v-model.number="form.retry">
      </label>
      <label class="grid-field">
        <span class="field-lbl">前延迟(s)</span>
        <input type="number" min="0" class="form-control form-control-sm" v-model.number="form.delay_before">
      </label>
      <label class="grid-field">
        <span class="field-lbl">后延迟(s)</span>
        <input type="number" min="0" class="form-control form-control-sm" v-model.number="form.delay_after">
      </label>
      <label class="grid-field">
        <span class="field-lbl">超时(s)</span>
        <input type="number" min="1" class="form-control form-control-sm" v-model.number="form.timeout">
      </label>
      <label class="grid-field">
        <span class="field-lbl" title="相同非 0 分组共享 Cookie">分组</span>
        <input type="number" min="0" class="form-control form-control-sm" v-model.number="form.request_group" title="相同非 0 分组共享 Cookie">
      </label>
    </div>

    <!-- 请求头 + 请求体 + 断言 -->
    <div class="row g-3 mb-3">
      <div class="col-md-5">
        <div class="d-flex justify-content-between align-items-center mb-1">
          <label class="sec-label mb-0">请求头（JSON）</label>
          <button class="ghost-btn ghost-primary py-0" @click="format_json_field('request_headers')">格式化</button>
        </div>
        <textarea
          class="form-control form-control-sm font-monospace"
          rows="6"
          v-model="form.request_headers"
          placeholder='{"XX-Token": "{#token#}"}'
        ></textarea>
      </div>
      <div class="col-md-7">
        <div class="d-flex justify-content-between align-items-center mb-1">
          <label class="sec-label mb-0">请求体（{{ form.request_body_method }}）</label>
          <button
            v-if="form.request_body_method === 'raw_json'"
            class="ghost-btn ghost-primary py-0"
            @click="format_json_field('request_body')"
          >
            格式化
          </button>
        </div>
        <textarea
          class="form-control form-control-sm font-monospace"
          rows="6"
          v-model="form.request_body"
          :disabled="form.request_body_method === 'none'"
          placeholder="填写请求体，支持 #全局# / {#用户#} / [#临时#]"
        ></textarea>
      </div>
    </div>

    <div class="mb-3">
      <label class="sec-label mb-1">响应断言字符串（留空则仅校验 HTTP 2xx）</label>
      <input
        type="text"
        class="form-control form-control-sm font-monospace"
        v-model="form.request_assert_str"
        placeholder='例如："code":0 或 success'
      >
    </div>

    <!-- 提取规则（去掉外层套框，纯白底干净表格 + 单元格点击聚焦才显边框） -->
    <div class="row g-4 mb-3">
      <div class="col-md-6">
        <div class="rule-section">
          <div class="d-flex justify-content-between align-items-center mb-2">
            <span class="sec-label fw-semibold text-dark">步骤提取规则（写入 <code>[#变量名#]</code>）</span>
            <div class="d-flex align-items-center gap-1">
              <a href="/tools/jsonpath_extract/" target="_blank" class="ghost-btn py-0 text-decoration-none" title="新标签打开 JSONPath / 正则调试工具">提取调试 ↗</a>
              <button class="ghost-btn ghost-primary py-0" @click="add_rule('extract_rules')">+ 添加</button>
            </div>
          </div>
          <table class="table table-sm table-bordered mb-0 align-middle clean-edit-table">
            <thead>
              <tr>
                <th style="width: 112px">变量名</th>
                <th style="width: 102px">类型</th>
                <th>表达式</th>
                <th style="width: 42px"></th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="(r, ri) in form.extract_rules" :key="ri">
                <td><input type="text" class="cell-input font-monospace" v-model="r.name" placeholder="grade_id"></td>
                <td>
                  <select class="cell-select" v-model="r.type">
                    <option value="jsonpath">jsonpath</option>
                    <option value="regex">regex</option>
                  </select>
                </td>
                <td><input type="text" class="cell-input font-monospace" v-model="r.expr" placeholder="$.data[0].id"></td>
                <td class="text-center">
                  <button class="btn-action-red-plain btn-action-xs" @click="form.extract_rules.splice(ri, 1)">删</button>
                </td>
              </tr>
              <tr v-if="form.extract_rules.length === 0">
                <td colspan="4" class="text-center text-muted py-2">无步骤提取规则</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>

      <div class="col-md-6">
        <div class="rule-section">
          <div class="d-flex justify-content-between align-items-center mb-2">
            <span class="sec-label fw-semibold text-dark">最终产出提取规则（返回给运行者）</span>
            <div class="d-flex align-items-center gap-1">
              <a href="/tools/jsonpath_extract/" target="_blank" class="ghost-btn py-0 text-decoration-none" title="新标签打开 JSONPath / 正则调试工具">提取调试 ↗</a>
              <button class="ghost-btn ghost-success py-0" @click="add_rule('final_extract_rules')">+ 添加</button>
            </div>
          </div>
          <table class="table table-sm table-bordered mb-0 align-middle clean-edit-table">
            <thead>
              <tr>
                <th style="width: 112px">产出名</th>
                <th style="width: 102px">类型</th>
                <th>表达式</th>
                <th style="width: 42px"></th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="(r, ri) in form.final_extract_rules" :key="ri">
                <td><input type="text" class="cell-input" v-model="r.name" placeholder="测验ID"></td>
                <td>
                  <select class="cell-select" v-model="r.type">
                    <option value="jsonpath">jsonpath</option>
                    <option value="regex">regex</option>
                  </select>
                </td>
                <td><input type="text" class="cell-input font-monospace" v-model="r.expr" placeholder="$.data.examId"></td>
                <td class="text-center">
                  <button class="btn-action-red-plain btn-action-xs" @click="form.final_extract_rules.splice(ri, 1)">删</button>
                </td>
              </tr>
              <tr v-if="form.final_extract_rules.length === 0">
                <td colspan="4" class="text-center text-muted py-2">无最终产出规则</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </div>

    <!-- 当前步骤可用变量（无框 hover 轻标签） -->
    <div class="soft-block">
      <div class="d-flex justify-content-between align-items-center mb-2">
        <span class="fw-semibold">当前步骤可用变量（点击直接复制占位符）</span>
        <span v-if="copied_tip" class="text-success">已复制：{{ copied_tip }}</span>
      </div>
      <div class="mb-1">
        <span class="text-muted me-2">内置只读：</span>
        <button v-for="v in vars.builtin_vars" :key="v.token" class="ghost-btn font-monospace me-1 mb-1" :title="v.desc" @click="copy_var(v.token)">
          {{ v.token }}
        </button>
      </div>
      <div class="mb-1" v-if="vars.user_vars.length > 0">
        <span class="text-muted me-2">用户入参：</span>
        <button v-for="v in vars.user_vars" :key="v.token" class="ghost-btn ghost-primary font-monospace me-1 mb-1" :title="v.desc" @click="copy_var(v.token)">
          {{ v.token }} <span class="text-muted">({{ v.desc }})</span>
        </button>
      </div>
      <div class="mb-1" v-if="vars.temp_vars.length > 0">
        <span class="text-muted me-2">前置步骤：</span>
        <button v-for="v in vars.temp_vars" :key="v.token + v.desc" class="ghost-btn ghost-success font-monospace me-1 mb-1" :title="v.desc" @click="copy_var(v.token)">
          {{ v.token }} <span class="text-muted">({{ v.desc }})</span>
        </button>
      </div>
      <div v-if="vars.global_vars.length > 0">
        <span class="text-muted me-2">全局变量：</span>
        <button v-for="v in vars.global_vars" :key="v.token" class="ghost-btn font-monospace me-1 mb-1" :title="v.desc" @click="copy_var(v.token)">
          {{ v.token }}
        </button>
      </div>
    </div>
  </div>
</template>

<script>
import axios from 'axios'

export default {
  name: 'FlowStepEditor',
  props: {
    step: {
      type: Object,
      default: null
    },
    saving: {
      type: Boolean,
      default: false
    },
    varsVersion: {
      type: Number,
      default: 0
    }
  },
  data() {
    return {
      form: null,
      vars: {
        builtin_vars: [],
        global_vars: [],
        user_vars: [],
        temp_vars: []
      },
      copied_tip: ''
    }
  },
  watch: {
    step: {
      immediate: true,
      handler(val) {
        if (!val) {
          this.form = null
          return
        }
        this.form = JSON.parse(JSON.stringify(val))
        if (!Array.isArray(this.form.extract_rules)) this.form.extract_rules = []
        if (!Array.isArray(this.form.final_extract_rules)) this.form.final_extract_rules = []
        this.load_variables(val.id)
      }
    },
    varsVersion() {
      if (this.form && this.form.id) {
        this.load_variables(this.form.id)
      }
    }
  },
  methods: {
    load_variables(step_id) {
      if (!step_id) return
      axios.get(`/api/flow/steps/${step_id}/variables/`).then(res => {
        if (res.data.code === 0) {
          this.vars = res.data.data
        }
      })
    },
    add_rule(field) {
      this.form[field].push({ name: '', type: 'jsonpath', expr: '' })
    },
    format_json_field(field) {
      const raw = (this.form[field] || '').trim()
      if (!raw) return
      try {
        this.form[field] = JSON.stringify(JSON.parse(raw), null, 2)
      } catch (e) {
        alert('不是合法 JSON，无法格式化：' + e.message)
      }
    },
    save() {
      this.$emit('save', this.form)
    },
    copy_var(token) {
      if (this.$copyText) {
        this.$copyText(token)
      } else if (navigator.clipboard) {
        navigator.clipboard.writeText(token)
      }
      this.copied_tip = token
      setTimeout(() => {
        if (this.copied_tip === token) this.copied_tip = ''
      }, 1500)
    }
  }
}
</script>

<style scoped>
.method-select option {
  background-color: #fff;
  color: #1f2937;
  font-weight: 500;
}
.method-post {
  color: #0d6efd;
  background-color: #eef5ff;
  border-color: #b6d4fe;
}
.method-get {
  color: #198754;
  background-color: #eaf7f0;
  border-color: #badbcc;
}
.method-put,
.method-patch {
  color: #b58105;
  background-color: #fff8e6;
  border-color: #ffe69c;
}
.method-delete {
  color: #dc3545;
  background-color: #fdecec;
  border-color: #f5c2c7;
}
.method-head,
.method-options {
  color: #6f42c1;
  background-color: #f3eeff;
  border-color: #d4c2f8;
}
.meta-grid-bar {
  display: grid;
  grid-template-columns: repeat(6, minmax(0, 1fr));
  gap: 10px 14px;
  padding: 12px 14px;
  background: #fafbfc;
  border-radius: 6px;
}
.grid-field {
  display: flex;
  align-items: center;
  gap: 6px;
  margin: 0;
  min-width: 0;
  font-size: var(--fs-table-sm, 14px);
  color: #6b7280;
}
.grid-field.span-2 {
  grid-column: span 2;
}
.grid-field .field-lbl {
  white-space: nowrap;
  flex-shrink: 0;
}
.grid-field .form-control,
.grid-field .form-select {
  flex: 1;
  min-width: 0;
}
.inline-check {
  display: inline-flex;
  align-items: center;
  margin: 0;
  font-size: var(--fs-table-sm, 14px);
  color: #374151;
  cursor: pointer;
  white-space: nowrap;
}
.sec-label {
  display: inline-block;
  font-size: var(--fs-table-sm, 14px);
  color: #6b7280;
}
.soft-block {
  background: #fafafa;
  border: 1px solid #eceef0;
  border-radius: 5px;
  padding: 10px 12px;
  font-size: var(--fs-table-sm, 14px);
}
.rule-section {
  background: #fff;
}
.clean-edit-table {
  font-size: var(--fs-table-sm, 14px);
  background: #fff;
  border-color: #e5e7eb;
}
.clean-edit-table thead th {
  background: #fafbfc;
  color: #6b7280;
  font-weight: 500;
  font-size: var(--fs-table-sm, 14px);
  padding: 7px 8px;
  border-color: #e5e7eb;
}
.clean-edit-table tbody td {
  padding: 3px 4px;
  border-color: #eceef2;
  background: #fff;
}
.cell-input,
.cell-select {
  width: 100%;
  border: 1px solid transparent;
  background: transparent;
  border-radius: 4px;
  padding: 4px 6px;
  font-size: var(--fs-table-sm, 14px);
  color: #1f2937;
  outline: none;
  transition: border-color 0.15s ease, background-color 0.15s ease, box-shadow 0.15s ease;
}
.cell-input:hover,
.cell-select:hover {
  background: #f8fafc;
}
.cell-input:focus,
.cell-select:focus {
  border-color: #86b7fe;
  background: #fff;
  box-shadow: 0 0 0 2px rgba(13, 110, 253, 0.12);
}
.ghost-btn {
  border: none;
  background: transparent;
  color: #555;
  font-size: var(--fs-table-sm, 14px);
  padding: 4px 8px;
  border-radius: 4px;
  cursor: pointer;
  line-height: 1.4;
  transition: background-color 0.15s ease, color 0.15s ease;
}
.ghost-btn:hover:not(:disabled) {
  background-color: #f1f3f5;
  color: #222;
}
.ghost-primary { color: #0d6efd; }
.ghost-primary:hover:not(:disabled) { background-color: #eef5ff; }
.ghost-success { color: #198754; }
.ghost-success:hover:not(:disabled) { background-color: #eaf7f0; }
.ghost-danger { color: #dc3545; }
.ghost-danger:hover:not(:disabled) { background-color: #fdecec; }
</style>
