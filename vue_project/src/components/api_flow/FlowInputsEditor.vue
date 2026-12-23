<template>
  <div class="text-start">
    <div class="d-flex align-items-center justify-content-between mb-3 flex-wrap gap-2">
      <div class="d-flex align-items-center gap-1 flex-wrap">
        <button class="ghost-btn ghost-primary" @click="add_input('text')">+ 文本输入</button>
        <button class="ghost-btn ghost-primary" @click="add_input('account')">+ 账号自动鉴权</button>
        <button class="ghost-btn ghost-primary" @click="add_input('radio')">+ 单选</button>
        <button class="ghost-btn ghost-primary" @click="add_input('checkbox')">+ 多选</button>
        <button class="ghost-btn ghost-primary" @click="add_input('select')">+ 下拉</button>
      </div>
      <div class="d-flex align-items-center gap-1">
        <button class="ghost-btn" @click="toggle_raw_mode">
          {{ raw_mode ? '切回可视化' : '原始 JSON' }}
        </button>
        <button class="btn-action-green" :disabled="saving" @click="save_inputs">
          {{ saving ? '保存中...' : '保存入参配置' }}
        </button>
      </div>
    </div>

    <div v-if="raw_mode">
      <textarea
        class="form-control font-monospace"
        rows="16"
        style="font-size: 13px"
        v-model="raw_json"
      ></textarea>
      <div class="form-text">修改后直接点击右上角「保存入参配置」即可生效。</div>
    </div>

    <template v-else>
      <div v-if="local_inputs.length === 0" class="text-muted small py-4 text-center border rounded bg-light">
        暂无表单入参，点击上方按钮添加控件（留空表示无需输入即可直接执行）
      </div>

      <div v-for="(inp, idx) in local_inputs" :key="idx" class="input-card mb-3">
        <div class="input-card-head">
          <div class="d-flex align-items-center gap-2">
            <span class="type-pill">{{ type_label(inp.type) }}</span>
            <code class="small">{{ '{#' + (inp.par_name || '自动生成') + '#}' }}</code>
            <span v-if="inp.type === 'account'" class="small text-muted">
              → 自动注入 <code>{{ '{#' + (inp.par_name || 'acc') + '.token#}' }}</code> / <code>{#token#}</code>
            </span>
          </div>
          <div class="d-flex align-items-center gap-1">
            <button class="ghost-btn py-0" :disabled="idx === 0" @click="move_item(idx, -1)">↑</button>
            <button class="ghost-btn py-0" :disabled="idx === local_inputs.length - 1" @click="move_item(idx, 1)">↓</button>
            <button class="btn-action-red-plain btn-action-xs" @click="remove_item(idx)">删除</button>
          </div>
        </div>

        <div class="p-3 form-uniform">
          <div class="row g-2 mb-2">
            <div class="col-md-4">
              <label class="field-lbl mb-1">显示名称（des）</label>
              <input type="text" class="form-control form-control-sm" v-model="inp.des" placeholder="例如：测验标题">
            </div>
            <div class="col-md-4">
              <label class="field-lbl mb-1">变量名（par_name，留空自动生成）</label>
              <input type="text" class="form-control form-control-sm font-monospace" v-model="inp.par_name" placeholder="例如：exam_name">
            </div>
            <div class="col-md-4" v-if="inp.type === 'text' || inp.type === 'account'">
              <label class="field-lbl mb-1">默认值（default_value）</label>
              <input type="text" class="form-control form-control-sm" v-model="inp.default_value" placeholder="支持 #timestamp#">
            </div>
          </div>

          <div v-if="inp.type === 'text'" class="row g-2 align-items-center">
            <div class="col-md-8">
              <label class="field-lbl mb-1">提示文案（help_text）</label>
              <input type="text" class="form-control form-control-sm" v-model="inp.help_text" placeholder="输入框提示文案">
            </div>
            <div class="col-md-4 pt-3">
              <label class="form-check-label field-lbl text-dark">
                <input type="checkbox" class="form-check-input me-1" v-model="inp.need_user">
                必填高亮标记
              </label>
            </div>
          </div>

          <div v-else-if="inp.type === 'account'" class="row g-2 align-items-center">
            <div class="col-md-4">
              <label class="field-lbl mb-1">登录端（system）</label>
              <select class="form-select form-select-sm" v-model="inp.system">
                <option value="oss">OSS（后台端）</option>
                <option value="app">APP（学生/移动端）</option>
                <option value="both">BOTH（双端同时登录）</option>
              </select>
            </div>
            <div class="col-md-5">
              <label class="field-lbl mb-1">提示文案（help_text）</label>
              <input type="text" class="form-control form-control-sm" v-model="inp.help_text" placeholder="例如：输入老师账号">
            </div>
            <div class="col-md-3 pt-3">
              <label class="form-check-label field-lbl text-dark">
                <input type="checkbox" class="form-check-input me-1" v-model="inp.is_trustee">
                托管账号
              </label>
            </div>
          </div>

          <div v-else>
            <div class="d-flex align-items-center justify-content-between mb-1">
              <span class="field-lbl">选项列表</span>
              <button class="ghost-btn ghost-primary py-0" @click="add_option(inp)">+ 添加选项</button>
            </div>
            <table class="table table-sm table-bordered mb-0 align-middle clean-edit-table">
              <thead>
                <tr>
                  <th>选项文案（des）</th>
                  <th>提交值（value）</th>
                  <th v-if="inp.type === 'radio'" style="width: 130px">过滤步骤ID</th>
                  <th style="width: 80px" class="text-center">默认选中</th>
                  <th style="width: 46px"></th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="(opt, oi) in inp.data || []" :key="oi">
                  <td><input type="text" class="cell-input" v-model="opt.des" placeholder="选项文案"></td>
                  <td><input type="text" class="cell-input font-monospace" v-model="opt.value" placeholder="值"></td>
                  <td v-if="inp.type === 'radio'">
                    <input type="text" class="cell-input" v-model="opt.filter_id" placeholder="可选">
                  </td>
                  <td class="text-center">
                    <input
                      type="checkbox"
                      class="form-check-input"
                      v-model="opt.chose"
                      @change="on_option_chose_change(inp, oi)"
                    >
                  </td>
                  <td class="text-center">
                    <button class="btn-action-red-plain btn-action-xs" @click="inp.data.splice(oi, 1)">删</button>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </template>
  </div>
</template>

<script>
export default {
  name: 'FlowInputsEditor',
  props: {
    inputs: {
      type: Array,
      default: () => []
    },
    saving: {
      type: Boolean,
      default: false
    }
  },
  data() {
    return {
      local_inputs: [],
      raw_mode: false,
      raw_json: '[]'
    }
  },
  watch: {
    inputs: {
      immediate: true,
      deep: true,
      handler(val) {
        this.local_inputs = JSON.parse(JSON.stringify(Array.isArray(val) ? val : []))
        if (this.raw_mode) {
          this.raw_json = JSON.stringify(this.local_inputs, null, 2)
        }
      }
    }
  },
  methods: {
    type_label(t) {
      const map = {
        text: '文本输入',
        account: '账号鉴权',
        radio: '单选框',
        checkbox: '多选框',
        select: '下拉框'
      }
      return map[t] || t
    },
    add_input(type) {
      if (this.raw_mode) this.toggle_raw_mode()
      if (type === 'text') {
        this.local_inputs.push({
          type: 'text', des: '新参数', par_name: '', default_value: '', help_text: '请输入...', need_user: false
        })
      } else if (type === 'account') {
        const used = new Set(this.local_inputs.map(i => i.par_name))
        let pname = 'account'
        let idx = 2
        while (used.has(pname)) {
          pname = 'account_' + idx
          idx++
        }
        this.local_inputs.push({
          type: 'account', des: '测试账号', par_name: pname, system: 'oss', is_trustee: false, default_value: '', help_text: '输入用户名自动换 Token'
        })
      } else if (type === 'radio') {
        this.local_inputs.push({
          type: 'radio', des: '单选项', par_name: '',
          data: [
            { des: '选项1', value: '1', chose: true, filter_id: '' },
            { des: '选项2', value: '2', chose: false, filter_id: '' }
          ]
        })
      } else {
        this.local_inputs.push({
          type: type, des: type === 'checkbox' ? '多选项' : '下拉项', par_name: '',
          data: [
            { des: '选项1', value: '1', chose: true },
            { des: '选项2', value: '2', chose: false }
          ]
        })
      }
    },
    add_option(inp) {
      if (!Array.isArray(inp.data)) this.$set(inp, 'data', [])
      const item = { des: '', value: '', chose: false }
      if (inp.type === 'radio') item.filter_id = ''
      inp.data.push(item)
    },
    on_option_chose_change(inp, selectedIdx) {
      // 单选和下拉只允许一个默认选中项
      if ((inp.type === 'radio' || inp.type === 'select') && inp.data[selectedIdx] && inp.data[selectedIdx].chose) {
        inp.data.forEach((o, i) => {
          if (i !== selectedIdx) o.chose = false
        })
      }
    },
    move_item(idx, delta) {
      const target = idx + delta
      if (target < 0 || target >= this.local_inputs.length) return
      const item = this.local_inputs.splice(idx, 1)[0]
      this.local_inputs.splice(target, 0, item)
    },
    remove_item(idx) {
      this.local_inputs.splice(idx, 1)
    },
    toggle_raw_mode() {
      if (!this.raw_mode) {
        this.raw_json = JSON.stringify(this.local_inputs, null, 2)
        this.raw_mode = true
      } else {
        try {
          const parsed = JSON.parse(this.raw_json)
          if (!Array.isArray(parsed)) {
            alert('入参配置必须是 JSON 数组')
            return
          }
          this.local_inputs = parsed
          this.raw_mode = false
        } catch (e) {
          alert('JSON 格式错误：' + e.message)
        }
      }
    },
    save_inputs() {
      let payload = this.local_inputs
      if (this.raw_mode) {
        try {
          payload = JSON.parse(this.raw_json)
          if (!Array.isArray(payload)) {
            alert('入参配置必须是 JSON 数组')
            return
          }
          this.local_inputs = payload
        } catch (e) {
          alert('JSON 格式错误：' + e.message)
          return
        }
      }
      this.$emit('save', payload)
    }
  }
}
</script>

<style scoped>
.input-card {
  border: 1px solid #eceef0;
  border-radius: 5px;
  overflow: hidden;
  background: #fff;
}
.clean-edit-table {
  font-size: var(--fs-table-sm, 14px);
  background: #fff;
  border-color: #e5e7eb;
}
.field-lbl {
  display: inline-block;
  font-size: var(--fs-table-sm, 14px);
  color: #6b7280;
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
.cell-input {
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
.cell-input:hover {
  background: #f8fafc;
}
.cell-input:focus {
  border-color: #86b7fe;
  background: #fff;
  box-shadow: 0 0 0 2px rgba(13, 110, 253, 0.12);
}
.input-card-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 6px 12px;
  background: #fafafa;
  border-bottom: 1px solid #eceef0;
}
.type-pill {
  font-size: 12px;
  color: #555;
  background: #eef0f3;
  padding: 1px 7px;
  border-radius: 3px;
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
.ghost-btn:disabled {
  opacity: 0.35;
  cursor: not-allowed;
}
.ghost-primary { color: #0d6efd; }
.ghost-primary:hover:not(:disabled) { background-color: #eef5ff; }
.ghost-success { color: #198754; }
.ghost-success:hover:not(:disabled) { background-color: #eaf7f0; }
.ghost-danger { color: #dc3545; }
.ghost-danger:hover:not(:disabled) { background-color: #fdecec; }
</style>
