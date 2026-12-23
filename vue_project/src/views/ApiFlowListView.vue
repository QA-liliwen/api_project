<template>
  <div class="flow-home-page">
    <!-- 顶部居中大标题区 -->
    <div class="page-hero">
      <div class="hero-center">
        <h2 class="hero-title">接口流工厂</h2>
        <p class="hero-subtitle">多接口串联编排、自动鉴权与一键造数工作台</p>
      </div>
      <div class="hero-actions">
        <button class="ghost-btn ghost-primary fw-semibold" @click="open_create">+ 新增工具</button>
        <button class="ghost-btn" @click="open_globals">全局变量</button>
        <a href="/request_help/" class="ghost-btn text-decoration-none">使用教程</a>
      </div>
    </div>

    <!-- 左右分栏主体（80% 居中） -->
    <div class="flow-split-body">
      <!-- 左侧：工具列表 -->
      <div class="left-pane panel-card">
        <div class="panel-top">
          <div class="d-flex align-items-center gap-2 flex-grow-1">
            <input
              type="text"
              class="form-control form-control-sm soft-search"
              placeholder="搜索工具名称或描述..."
              v-model="keyword"
              @input="load_tools"
            >
            <select
              v-if="categories.length > 0"
              class="form-select form-select-sm soft-search"
              style="width: 118px"
              v-model="selected_category"
              @change="load_tools"
            >
              <option value="">全部分类</option>
              <option v-for="c in categories" :key="c" :value="c">{{ c }}</option>
            </select>
          </div>
          <span class="count-badge">共 {{ tools.length }} 个</span>
        </div>

        <div class="table-wrap">
          <table class="table table-hover align-middle flow-table mb-0">
            <thead>
              <tr>
                <th style="width: 32%" class="text-center">工具名称</th>
                <th class="text-center">描述</th>
                <th style="width: 162px" class="text-center">操作</th>
              </tr>
            </thead>
            <tbody>
              <tr
                v-for="item in tools"
                :key="item.id"
                :class="{'row-active': running_tool && running_tool.id === item.id}"
              >
                <td class="text-center">
                  <div class="tool-name-cell">{{ item.name }}</div>
                  <span v-if="item.category" class="cat-tag">{{ item.category }}</span>
                </td>
                <td class="text-start tool-des-cell">{{ item.des || '-' }}</td>
                <td class="text-center">
                  <div class="row-actions">
                    <button class="btn-action-green btn-action-xs" @click="open_run(item)">执行</button>
                    <button class="btn-action-blue btn-action-xs" @click="$router.push('/api_flow/' + item.id + '/edit/')">编辑</button>
                    <button class="btn-action-red btn-action-xs" @click="delete_tool(item)">删除</button>
                  </div>
                </td>
              </tr>
              <tr v-if="!loading && tools.length === 0">
                <td colspan="3" class="text-muted py-5 text-center">暂无工具，点击右上角「+ 新增工具」开始创建</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>

      <!-- 右侧：执行区（拉满视口高度 + 滚动时固定位置） -->
      <div class="right-pane">
        <div v-if="running_tool" class="panel-card run-frame-box">
          <div class="run-frame-header">
            <div class="text-start">
              <div class="fw-semibold text-dark" style="font-size: 15px">{{ running_tool.name }}</div>
              <div v-if="running_tool.des" class="text-muted small mt-1">{{ running_tool.des }}</div>
            </div>
            <div class="d-flex align-items-center gap-1 flex-shrink-0">
              <button class="ghost-btn" @click="$router.push('/api_flow/' + running_tool.id + '/edit/')">去编辑</button>
              <button class="ghost-btn" @click="$router.push('/api_flow/' + running_tool.id + '/run/')">独立页</button>
              <button class="ghost-btn ghost-danger" title="关闭运行区" @click="running_tool = null">✕</button>
            </div>
          </div>
          <div class="run-frame-body">
            <FlowRunPanel :tool-id="running_tool.id"></FlowRunPanel>
          </div>
        </div>
        <div v-else class="right-empty">
          <div class="empty-title">准备就绪</div>
          <div class="empty-desc">点击左侧工具的「执行」，即可在此直接配置参数并构造数据</div>
        </div>
      </div>
    </div>

    <!-- 新建工具弹窗 -->
    <div v-if="show_create_modal" class="modal-mask" @click.self="show_create_modal = false">
      <div class="modal-box" style="width: 440px">
        <div class="modal-head">
          <h6 class="mb-0">新增工具</h6>
          <button type="button" class="ghost-btn" @click="show_create_modal = false">✕</button>
        </div>
        <div class="modal-body-box text-start">
          <div class="mb-3">
            <label class="form-label small fw-semibold">工具名称 <span class="text-danger">*</span></label>
            <input type="text" class="form-control form-control-sm" v-model="create_form.name" placeholder="请输入工具名称">
          </div>
          <div class="mb-3">
            <label class="form-label small fw-semibold">分类（可选）</label>
            <input type="text" class="form-control form-control-sm" v-model="create_form.category" placeholder="如：习题 / 校务">
          </div>
          <div>
            <label class="form-label small fw-semibold">工具描述</label>
            <textarea class="form-control form-control-sm" rows="3" v-model="create_form.des" placeholder="简述用途..."></textarea>
          </div>
        </div>
        <div class="modal-foot">
          <button class="ghost-btn" @click="show_create_modal = false">取消</button>
          <button class="btn-action-green" @click="submit_create">保存并编辑</button>
        </div>
      </div>
    </div>

    <!-- 全局变量管理弹窗 -->
    <div v-if="show_globals_modal" class="modal-mask" @click.self="show_globals_modal = false">
      <div class="modal-box" style="width: 760px; max-width: 92vw">
        <div class="modal-head">
          <h6 class="mb-0">全局变量管理（步骤中用 <code>#变量名#</code> 引用）</h6>
          <button type="button" class="ghost-btn" @click="show_globals_modal = false">✕</button>
        </div>
        <div class="modal-body-box text-start" style="max-height: 70vh; overflow-y: auto">
          <table class="table table-sm table-bordered align-middle mb-2 clean-edit-table">
            <thead>
              <tr>
                <th style="width: 150px" class="text-center">变量名</th>
                <th class="text-center">变量值</th>
                <th style="width: 160px" class="text-center">说明</th>
                <th style="width: 120px" class="text-center">操作</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="(g, idx) in globals_list" :key="g._key || g.id">
                <td><input type="text" class="cell-input font-monospace" v-model="g.name" placeholder="变量名"></td>
                <td><input type="text" class="cell-input font-monospace" v-model="g.code" placeholder="变量值"></td>
                <td><input type="text" class="cell-input" v-model="g.description" placeholder="说明（可选）"></td>
                <td class="text-center">
                  <div class="row-actions">
                    <button class="btn-action-green btn-action-xs" @click="save_global(g)">保存</button>
                    <button class="btn-action-red btn-action-xs" @click="delete_global(g, idx)">删除</button>
                  </div>
                </td>
              </tr>
              <tr v-if="globals_list.length === 0">
                <td colspan="4" class="text-center text-muted py-3">暂无全局变量，点击下方「+ 新增一行」添加</td>
              </tr>
            </tbody>
          </table>
          <div class="text-start">
            <button class="ghost-btn ghost-primary fw-semibold" @click="append_global_row">+ 新增一行</button>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script>
import axios from 'axios'
import FlowRunPanel from '../components/api_flow/FlowRunPanel.vue'

export default {
  name: 'ApiFlowListView',
  components: { FlowRunPanel },
  data() {
    return {
      loading: false,
      tools: [],
      categories: [],
      keyword: '',
      selected_category: '',
      show_create_modal: false,
      create_form: { name: '', category: '', des: '' },
      running_tool: null,
      show_globals_modal: false,
      globals_list: [],
      temp_row_seq: 1
    }
  },
  mounted() {
    this.load_tools()
  },
  methods: {
    load_tools() {
      this.loading = true
      axios.get('/api/flow/tools/', {
        params: {
          keyword: this.keyword,
          category: this.selected_category
        }
      }).then(res => {
        if (res.data.code === 0) {
          this.tools = res.data.data.tools || []
          this.categories = res.data.data.categories || []
        }
      }).finally(() => {
        this.loading = false
      })
    },
    open_create() {
      this.create_form = { name: '', category: '', des: '' }
      this.show_create_modal = true
    },
    submit_create() {
      if (!this.create_form.name.trim()) {
        alert('请填写工具名称')
        return
      }
      axios.post('/api/flow/tools/create/', this.create_form).then(res => {
        if (res.data.code === 0) {
          this.show_create_modal = false
          this.$router.push('/api_flow/' + res.data.data.id + '/edit/')
        } else {
          alert(res.data.msg || '创建失败')
        }
      })
    },
    open_run(item) {
      this.running_tool = item
    },
    delete_tool(item) {
      if (!confirm(`确认删除工具「${item.name}」吗？`)) return
      axios.post(`/api/flow/tools/${item.id}/delete/`).then(res => {
        if (res.data.code === 0) {
          if (this.running_tool && this.running_tool.id === item.id) {
            this.running_tool = null
          }
          this.load_tools()
        } else {
          alert(res.data.msg || '删除失败')
        }
      })
    },
    open_globals() {
      this.show_globals_modal = true
      this.load_globals()
    },
    load_globals() {
      axios.get('/api/flow/globals/').then(res => {
        if (res.data.code === 0) {
          this.globals_list = res.data.data.globals || []
        }
      })
    },
    append_global_row() {
      this.globals_list.push({
        id: null,
        _key: 'new_' + (this.temp_row_seq++),
        name: '',
        code: '',
        description: ''
      })
    },
    save_global(row) {
      if (!row.name || !row.name.trim()) {
        alert('变量名不能为空')
        return
      }
      axios.post('/api/flow/globals/save/', {
        id: row.id || null,
        name: row.name,
        code: row.code,
        description: row.description
      }).then(res => {
        if (res.data.code === 0) {
          this.load_globals()
        } else {
          alert(res.data.msg || '保存失败')
        }
      })
    },
    delete_global(row, idx) {
      if (!row.id) {
        this.globals_list.splice(idx, 1)
        return
      }
      if (!confirm(`确认删除全局变量 #${row.name}# 吗？`)) return
      axios.post('/api/flow/globals/delete/', { id: row.id }).then(res => {
        if (res.data.code === 0) {
          this.load_globals()
        } else {
          alert(res.data.msg || '删除失败')
        }
      })
    }
  }
}
</script>

<style scoped>
.flow-home-page {
  box-sizing: border-box;
  background: #f5f7fa;
  min-height: calc(100vh - 52px);
  padding: 22px 10% 32px;
}

/* 顶部居中大标题区 */
.page-hero {
  position: relative;
  text-align: center;
  padding-bottom: 16px;
  margin-bottom: 18px;
  border-bottom: 1px solid #e5e7eb;
}
.hero-title {
  margin: 0;
  font-size: var(--fs-hero, 32px);
  font-weight: 600;
  color: #1f2937;
  letter-spacing: 0.5px;
}
.hero-subtitle {
  margin: 6px 0 0;
  font-size: var(--fs-subtitle, 15px);
  color: #6b7280;
}
.hero-actions {
  position: absolute;
  right: 0;
  bottom: 14px;
  display: flex;
  align-items: center;
  gap: 4px;
}

/* 左右分栏主体 */
.flow-split-body {
  display: flex;
  align-items: flex-start;
  gap: 20px;
}
.left-pane {
  width: 44%;
  min-width: 380px;
  flex-shrink: 0;
}
.right-pane {
  flex: 1;
  min-width: 0;
  position: sticky;
  top: 16px;
}

/* 统一卡片容器 */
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
  max-width: 220px;
  background-color: #fff;
  border-color: #e2e6ec;
}
.count-badge {
  font-size: 13px;
  color: #8492a6;
  flex-shrink: 0;
}
.flow-table {
  font-size: var(--fs-body, 15px);
}
.flow-table > :not(:first-child) {
  border-top: 1px solid #e5e7eb;
}
.flow-table thead th {
  font-size: var(--fs-body, 15px);
  font-weight: 600;
  color: #374151;
  background-color: #fafbfc;
  border-bottom: 1px solid #e5e7eb;
  padding: 11px 10px;
}
.flow-table tbody td {
  font-size: var(--fs-body, 15px);
  padding: 12px 10px;
  border-bottom-color: #f3f5f8;
}
.tool-name-cell {
  color: #1f2937;
  font-weight: 500;
}
.tool-des-cell {
  color: #4b5563;
  font-weight: 400;
}
.cat-tag {
  display: inline-block;
  margin-top: 3px;
  font-size: 12px;
  color: #6b7280;
  background: #f3f4f6;
  padding: 1px 6px;
  border-radius: 3px;
}
.row-active {
  background-color: #f3f7ff !important;
}
.row-actions {
  display: inline-flex;
  align-items: center;
  flex-wrap: nowrap;
  white-space: nowrap;
  gap: 5px;
}
.row-actions .ghost-btn {
  padding: 3px 6px;
  font-size: var(--fs-table-sm, 14px);
  white-space: nowrap;
}

/* 简约无框 hover 按钮 */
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
.ghost-success {
  color: #198754;
}
.ghost-success:hover {
  background-color: #eaf7f0;
  color: #146c43;
}
.ghost-danger {
  color: #dc3545;
}
.ghost-danger:hover {
  background-color: #fdecec;
  color: #b02a37;
}

/* 右侧执行区：高度适中 + 滚动固定 */
.run-frame-box {
  height: calc(100vh - 260px);
  min-height: 440px;
  display: flex;
  flex-direction: column;
}
.run-frame-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 12px 18px;
  background: #fafbfc;
  border-bottom: 1px solid #eff1f4;
  flex-shrink: 0;
}
.run-frame-body {
  padding: 18px;
  flex: 1;
  overflow-y: auto;
}
.right-empty {
  height: calc(100vh - 260px);
  min-height: 440px;
  border: 1px dashed #d1d5db;
  border-radius: 10px;
  background: #fff;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 8px;
}
.empty-title {
  font-size: 16px;
  font-weight: 500;
  color: #6b7280;
}
.empty-desc {
  font-size: 13px;
  color: #9ca3af;
}

/* 弹窗 */
.modal-mask {
  position: fixed;
  inset: 0;
  background: rgba(15, 23, 42, 0.35);
  z-index: 1050;
  display: flex;
  align-items: center;
  justify-content: center;
}
.modal-box {
  background: #fff;
  border-radius: 8px;
  box-shadow: 0 10px 32px rgba(15, 23, 42, 0.16);
  overflow: hidden;
}
.modal-head {
  padding: 12px 18px;
  border-bottom: 1px solid #eff1f4;
  display: flex;
  align-items: center;
  justify-content: space-between;
}
.modal-body-box {
  padding: 18px;
}
.modal-foot {
  padding: 10px 18px;
  border-top: 1px solid #eff1f4;
  display: flex;
  justify-content: flex-end;
  gap: 4px;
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
  font-size: var(--fs-meta, 13px);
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
</style>
