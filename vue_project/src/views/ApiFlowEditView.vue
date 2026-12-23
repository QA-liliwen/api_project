<template>
  <div class="flow-edit-page">
    <div v-if="loading" class="text-center text-muted py-5">加载工具配置中...</div>
    <div v-else-if="!tool" class="text-center text-danger py-5">{{ load_error || '工具不存在' }}</div>
    <div v-else class="edit-layout">
      <!-- 左侧栏：拆成上下两张独立白卡片（以「保存基础信息」按钮以下为界） -->
      <div class="left-sidebar">
        <!-- 卡片 1：返回导航 + 工具基础信息 -->
        <div class="side-card">
          <div class="side-top-bar">
            <button class="ghost-btn" @click="$router.push('/api_flow/')">← 返回列表</button>
            <a href="/request_help/" class="ghost-btn text-decoration-none">教程</a>
            <button
              class="ghost-btn ghost-primary"
              :class="{'side-btn-active': active_panel === 'run'}"
              @click="active_panel = 'run'"
            >
              运行调试
            </button>
          </div>

          <div class="side-block text-start">
            <div class="mb-2">
              <label class="side-lbl mb-1">工具名称</label>
              <input type="text" class="form-control form-control-sm" v-model="tool.name">
            </div>
            <div class="mb-2">
              <label class="side-lbl mb-1">分类</label>
              <input type="text" class="form-control form-control-sm" v-model="tool.category" placeholder="如：习题 / 校务">
            </div>
            <div class="mb-2">
              <label class="side-lbl mb-1">描述</label>
              <textarea class="form-control form-control-sm" rows="2" v-model="tool.des"></textarea>
            </div>
            <button class="btn-action-green w-100" :disabled="saving_tool" @click="save_tool_meta">
              {{ saving_tool ? '保存中...' : '保存基础信息' }}
            </button>
          </div>
        </div>

        <!-- 卡片 2：功能切换 + 接口步骤列表 -->
        <div class="side-card">
          <div class="list-group text-start">
            <a
              href="#"
              class="list-group-item list-group-item-action side-item"
              :class="{'side-item-active': active_panel === 'inputs'}"
              @click.prevent="active_panel = 'inputs'"
            >
              表单入参配置 <span class="text-muted">({{ (tool.all_inputs || []).length }})</span>
            </a>
          </div>

          <div class="side-divider"></div>

          <div class="d-flex justify-content-between align-items-center px-2 mb-1">
            <span class="side-lbl fw-semibold">接口步骤（{{ steps.length }}）</span>
            <button class="ghost-btn ghost-primary py-0" @click="add_step">+ 新增</button>
          </div>
          <div class="list-group text-start">
            <a
              v-for="(s, idx) in steps"
              :key="s.id"
              href="#"
              class="list-group-item list-group-item-action side-item d-flex align-items-center justify-content-between"
              :class="{'side-item-active': active_panel === 'step' && current_step_id === s.id, 'step-disabled': !s.ifdo}"
              @click.prevent="select_step(s.id)"
            >
              <div class="text-truncate me-1">
                <span class="method-tag me-1" :class="'m-' + (s.request_method || 'GET').toLowerCase()">
                  {{ s.request_method }}
                </span>
                <span>{{ s.name || '未命名步骤' }}</span>
              </div>
              <div class="step-sort-btns flex-shrink-0" @click.stop.prevent>
                <button class="ghost-btn py-0 px-1" :disabled="idx === 0" title="上移" @click="move_step(idx, -1)">↑</button>
                <button class="ghost-btn py-0 px-1" :disabled="idx === steps.length - 1" title="下移" @click="move_step(idx, 1)">↓</button>
              </div>
            </a>
            <div v-if="steps.length === 0" class="text-muted small text-center py-3">
              暂无步骤，点击右上角「+ 新增」
            </div>
          </div>
        </div>
      </div>

      <!-- 右侧工作区 -->
      <div class="right-workspace">
        <div v-if="active_panel === 'inputs'" class="work-panel">
          <div class="work-header">表单入参配置</div>
          <div class="work-body">
            <FlowInputsEditor
              :inputs="tool.all_inputs"
              :saving="saving_tool"
              @save="save_inputs"
            ></FlowInputsEditor>
          </div>
        </div>

        <div v-else-if="active_panel === 'step' && current_step" class="work-panel">
          <div class="work-header">
            <span class="step-edit-title">
              步骤编辑：{{ current_step.name }}
              <span class="step-meta-tip">order={{ current_step.order }} · ID={{ current_step.id }}</span>
            </span>
          </div>
          <div class="work-body">
            <FlowStepEditor
              :step="current_step"
              :vars-version="vars_version"
              :saving="saving_step"
              @save="save_step"
              @delete="delete_step"
            ></FlowStepEditor>
          </div>
        </div>

        <div v-else-if="active_panel === 'run'" class="work-panel run-work-panel">
          <div class="work-header d-flex justify-content-between align-items-center">
            <span>运行调试</span>
            <button class="ghost-btn ghost-primary py-0 fw-normal" @click="$router.push('/api_flow/' + tool.id + '/run/')">独立页打开</button>
          </div>
          <div class="work-body flex-grow-1 d-flex flex-column">
            <FlowRunPanel class="flex-grow-1" :tool-id="tool.id" :tool-data="tool"></FlowRunPanel>
          </div>
        </div>

        <div v-else class="work-panel">
          <div class="work-body text-muted py-5">请在左侧选择入参配置或接口步骤</div>
        </div>
      </div>
    </div>
  </div>
</template>

<script>
import axios from 'axios'
import FlowInputsEditor from '../components/api_flow/FlowInputsEditor.vue'
import FlowStepEditor from '../components/api_flow/FlowStepEditor.vue'
import FlowRunPanel from '../components/api_flow/FlowRunPanel.vue'

export default {
  name: 'ApiFlowEditView',
  components: {
    FlowInputsEditor,
    FlowStepEditor,
    FlowRunPanel
  },
  data() {
    return {
      loading: false,
      load_error: '',
      tool: null,
      steps: [],
      active_panel: 'inputs',
      current_step_id: null,
      saving_tool: false,
      saving_step: false,
      vars_version: 0
    }
  },
  computed: {
    tool_id() {
      return this.$route.params.id
    },
    current_step() {
      return this.steps.find(s => s.id === this.current_step_id) || null
    }
  },
  watch: {
    tool_id() {
      this.load_detail()
    }
  },
  mounted() {
    this.load_detail()
  },
  methods: {
    load_detail(keep_step_id = null) {
      this.loading = true
      this.load_error = ''
      axios.get(`/api/flow/tools/${this.tool_id}/`).then(res => {
        if (res.data.code === 0) {
          this.tool = res.data.data.tool
          this.steps = res.data.data.steps || []
          if (keep_step_id) {
            this.current_step_id = keep_step_id
            this.active_panel = 'step'
          }
        } else {
          this.tool = null
          this.load_error = res.data.msg || '加载失败'
        }
      }).catch(() => {
        this.tool = null
        this.load_error = '加载工具详情失败'
      }).finally(() => {
        this.loading = false
      })
    },
    select_step(step_id) {
      this.current_step_id = step_id
      this.active_panel = 'step'
    },
    save_tool_meta() {
      this.saving_tool = true
      axios.post(`/api/flow/tools/${this.tool.id}/save/`, {
        name: this.tool.name,
        category: this.tool.category,
        des: this.tool.des
      }).then(res => {
        if (res.data.code === 0) {
          alert('基础信息保存成功')
        } else {
          alert(res.data.msg || '保存失败')
        }
      }).catch(() => {
        alert('保存基础信息请求失败，请检查服务状态')
      }).finally(() => {
        this.saving_tool = false
      })
    },
    save_inputs(all_inputs) {
      this.saving_tool = true
      axios.post(`/api/flow/tools/${this.tool.id}/save/`, {
        all_inputs: all_inputs
      }).then(res => {
        if (res.data.code === 0) {
          this.tool.all_inputs = res.data.data.all_inputs
          this.vars_version++
          alert('入参配置已保存')
        } else {
          alert(res.data.msg || '保存失败')
        }
      }).catch(() => {
        alert('保存入参配置请求失败，请检查服务状态')
      }).finally(() => {
        this.saving_tool = false
      })
    },
    add_step() {
      axios.post(`/api/flow/tools/${this.tool.id}/steps/add/`, { name: '新步骤' }).then(res => {
        if (res.data.code === 0) {
          const step = res.data.data.step
          this.steps.push(step)
          this.select_step(step.id)
        } else {
          alert(res.data.msg || '新增步骤失败')
        }
      }).catch(() => {
        alert('新增步骤请求失败')
      })
    },
    save_step(step_form) {
      this.saving_step = true
      axios.post(`/api/flow/steps/${step_form.id}/save/`, step_form).then(res => {
        if (res.data.code === 0) {
          const updated = res.data.data.step
          const idx = this.steps.findIndex(s => s.id === updated.id)
          if (idx >= 0) {
            this.$set(this.steps, idx, updated)
          }
          this.steps.sort((a, b) => (a.order - b.order) || (a.id - b.id))
          this.vars_version++
          alert('步骤保存成功')
        } else {
          alert(res.data.msg || '保存失败')
        }
      }).catch(() => {
        alert('保存步骤请求失败，请检查服务状态')
      }).finally(() => {
        this.saving_step = false
      })
    },
    delete_step(step_id) {
      if (!confirm('确认删除该步骤吗？')) return
      axios.post(`/api/flow/steps/${step_id}/delete/`).then(res => {
        if (res.data.code === 0) {
          this.steps = this.steps.filter(s => s.id !== step_id)
          this.vars_version++
          if (this.current_step_id === step_id) {
            this.current_step_id = this.steps.length > 0 ? this.steps[0].id : null
            this.active_panel = this.current_step_id ? 'step' : 'inputs'
          }
        } else {
          alert(res.data.msg || '删除失败')
        }
      }).catch(() => {
        alert('删除步骤请求失败')
      })
    },
    move_step(idx, delta) {
      const target = idx + delta
      if (target < 0 || target >= this.steps.length) return
      const moved = this.steps.splice(idx, 1)[0]
      this.steps.splice(target, 0, moved)
      const step_ids = this.steps.map(s => s.id)
      this.steps.forEach((s, i) => { s.order = (i + 1) * 10 })
      axios.post(`/api/flow/tools/${this.tool.id}/steps/reorder/`, { step_ids }).then(() => {
        this.vars_version++
      }).catch(() => {
        alert('调整顺序请求失败')
      })
    }
  }
}
</script>

<style scoped>
.flow-edit-page {
  box-sizing: border-box;
  background: #f5f7fa;
  min-height: calc(100vh - 52px);
  padding: 20px 10% 36px;
}
.edit-layout {
  display: flex;
  gap: 20px;
  align-items: flex-start;
}
.left-sidebar {
  width: 265px;
  flex-shrink: 0;
  display: flex;
  flex-direction: column;
  gap: 14px;
}
.side-card {
  padding: 12px;
  background: #fff;
  border: 1px solid #e5e7eb;
  border-radius: 10px;
}
.side-top-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 10px;
}
.side-block {
  padding: 6px 4px;
}
.side-lbl {
  display: inline-block;
  font-size: var(--fs-table-sm, 14px);
  color: #6b7280;
}
.side-divider {
  height: 1px;
  background: #eceef0;
  margin: 12px 0;
}
/* 与 SideMenu.vue L15-L17 一致的无边框 hover 列表项 */
.side-item {
  font-size: var(--fs-body, 15px);
  border: none;
  border-radius: 4px;
  padding: 8px 10px;
  color: #333;
  background: transparent;
}
.side-item:hover {
  background-color: #f1f3f5;
  color: #111;
}
.side-item-active,
.side-item-active:hover {
  background-color: #eef5ff;
  color: #0d6efd;
  font-weight: 500;
}
.step-disabled {
  opacity: 0.5;
}
.step-sort-btns {
  opacity: 0.35;
  transition: opacity 0.15s ease;
}
.side-item:hover .step-sort-btns {
  opacity: 1;
}
.method-tag {
  font-size: 11px;
  font-weight: 600;
  font-family: monospace;
}
.m-get { color: #198754; }
.m-post { color: #0d6efd; }
.m-put, .m-patch { color: #b58105; }
.m-delete { color: #dc3545; }

.right-workspace {
  flex: 1;
  min-width: 0;
}
.work-panel {
  border: 1px solid #e5e7eb;
  border-radius: 10px;
  background: #fff;
  box-shadow: 0 2px 10px rgba(15, 23, 42, 0.04);
  min-height: calc(100vh - 108px);
  overflow: hidden;
}
.run-work-panel {
  display: flex;
  flex-direction: column;
}
.work-header {
  padding: 11px 16px;
  font-weight: 600;
  font-size: var(--fs-section, 17px);
  text-align: left;
  border-bottom: 1px solid #eceef0;
  background: #fafafa;
}
.step-edit-title {
  display: inline-flex;
  align-items: center;
  gap: 10px;
}
.step-meta-tip {
  font-size: 12px;
  font-weight: 400;
  color: #8492a6;
  opacity: 0;
  transition: opacity 0.15s ease;
  pointer-events: none;
}
.step-edit-title:hover .step-meta-tip {
  opacity: 1;
}
.work-body {
  padding: 16px;
}
.ghost-btn {
  border: none;
  background: transparent;
  color: #555;
  font-size: var(--fs-btn, 15px);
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
.ghost-primary {
  color: #0d6efd;
}
.ghost-primary:hover:not(:disabled),
.side-btn-active {
  background-color: #eef5ff;
  font-weight: 500;
}
.ghost-success {
  color: #198754;
}
.ghost-success:hover:not(:disabled) {
  background-color: #eaf7f0;
}
</style>
