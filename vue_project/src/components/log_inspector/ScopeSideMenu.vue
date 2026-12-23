<template>
  <aside class="scope-side-menu">
    <div class="side-header">
      <span class="side-title">巡检类型</span>
      <button type="button" class="toggle-all-btn" @click="toggleAllScopes">
        {{ isAllChecked ? '取消全选' : '全选' }}
      </button>
    </div>
    <ul class="scope-list">
      <li
        v-for="item in menuItems"
        :key="item.scope_type"
        class="scope-item"
        :class="{ active: activeScope === item.scope_type }"
        @click="$emit('select', item.scope_type)"
      >
        <span class="scope-left">
          <input
            type="checkbox"
            class="scope-checkbox"
            :checked="checkedScopes.includes(item.scope_type)"
            :title="'巡检时包含 ' + item.label"
            @click.stop="$emit('toggle-scope', item.scope_type)"
          />
          <span class="status-dot" :class="'dot-' + item.status" :title="item.statusText"></span>
          <span class="scope-label">{{ item.label }}</span>
        </span>
        <span class="scope-badge" :class="{ 'has-items': item.count > 0 }">
          {{ item.count }}
        </span>
      </li>
    </ul>

    <div class="side-divider"></div>

    <div
      class="scope-item overview-item"
      :class="{ active: activeScope === 'overview' }"
      @click="$emit('select', 'overview')"
    >
      <span class="scope-left">
        <span class="overview-icon">📊</span>
        <span class="scope-label">巡检概览与趋势</span>
      </span>
    </div>

    <div v-if="runStatus === 'running'" class="running-tip">
      <span class="spinner-border spinner-border-sm me-1" role="status"></span>
      巡检执行中，自动刷新…
    </div>
  </aside>
</template>

<script>
const STATUS_TEXT = {
  ok: '已完成',
  running: '执行中',
  partial: '部分完成',
  error: '执行失败',
  skipped: '已跳过',
  pending: '等待中'
}

export default {
  name: 'ScopeSideMenu',
  props: {
    scopeRegistry: { type: Array, default: () => [] },
    enabledScopes: { type: Array, default: () => [] },
    sectionStatuses: { type: Object, default: () => ({}) },
    scopeCounts: { type: Object, default: () => ({}) },
    reviewStatusFilter: { type: String, default: 'pending' },
    activeScope: { type: String, default: 'error' },
    checkedScopes: { type: Array, default: () => [] },
    runStatus: { type: String, default: '' }
  },
  computed: {
    isAllChecked() {
      return this.menuItems.length > 0 && this.menuItems.every(i => this.checkedScopes.includes(i.scope_type))
    },
    menuItems() {
      const regMap = {}
      this.scopeRegistry.forEach(item => {
        regMap[item.scope_type] = item
      })
      const scopes = (this.enabledScopes && this.enabledScopes.length)
        ? this.enabledScopes
        : this.scopeRegistry.map(r => r.scope_type)

      return scopes.map(scope => {
        const meta = regMap[scope] || { scope_type: scope, label: scope }
        const sec = this.sectionStatuses[scope] || {}
        const counts = this.scopeCounts[scope] || {}
        let displayCount = 0
        if (this.reviewStatusFilter === 'pending') {
          displayCount = counts.pending || 0
        } else if (this.reviewStatusFilter === 'submitted') {
          displayCount = counts.submitted || 0
        } else if (this.reviewStatusFilter === 'ignored') {
          displayCount = counts.ignored || 0
        } else {
          displayCount = counts.total || sec.count || 0
        }
        const status = sec.status || 'pending'
        return {
          scope_type: scope,
          label: meta.label,
          status,
          statusText: STATUS_TEXT[status] || status,
          count: displayCount
        }
      })
    }
  },
  methods: {
    toggleAllScopes() {
      if (this.isAllChecked) {
        this.$emit('update-checked-scopes', [])
      } else {
        this.$emit('update-checked-scopes', this.menuItems.map(i => i.scope_type))
      }
    }
  }
}
</script>

<style scoped>
.scope-side-menu {
  width: 215px;
  flex-shrink: 0;
  background: #fff;
  border: 1px solid #e5e7eb;
  border-radius: 10px;
  padding: 12px 10px;
  align-self: flex-start;
  position: sticky;
  top: 12px;
}
.side-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 4px 10px 8px;
}
.side-title {
  font-size: 12px;
  font-weight: 700;
  color: #6b7280;
  letter-spacing: 0.5px;
}
.toggle-all-btn {
  border: none;
  background: transparent;
  color: #1a73e8;
  font-size: 12px;
  padding: 0;
  cursor: pointer;
}
.toggle-all-btn:hover {
  text-decoration: underline;
}
.scope-checkbox {
  width: 15px;
  height: 15px;
  accent-color: #1a73e8;
  flex-shrink: 0;
  cursor: pointer;
}
.scope-list {
  list-style: none;
  margin: 0;
  padding: 0;
}
.scope-item {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 9px 10px;
  border-radius: 8px;
  cursor: pointer;
  font-size: 14px;
  color: #374151;
  margin-bottom: 4px;
  transition: background 0.15s ease;
}
.scope-item:hover {
  background: #f3f4f6;
}
.scope-item.active {
  background: #e8f0fe;
  color: #1a73e8;
  font-weight: 600;
}
.scope-left {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
}
.scope-label {
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.status-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  flex-shrink: 0;
}
.dot-ok { background: #16a34a; }
.dot-running { background: #2563eb; animation: pulse 1.2s infinite; }
.dot-partial { background: #ea580c; }
.dot-error { background: #dc2626; }
.dot-pending, .dot-skipped { background: #9ca3af; }
@keyframes pulse {
  0%, 100% { opacity: 1; }
  50% { opacity: 0.35; }
}
.scope-badge {
  font-size: 12px;
  padding: 1px 7px;
  border-radius: 999px;
  background: #f3f4f6;
  color: #6b7280;
  font-weight: 600;
}
.scope-badge.has-items {
  background: #dbeafe;
  color: #1d4ed8;
}
.scope-item.active .scope-badge.has-items {
  background: #1a73e8;
  color: #fff;
}
.side-divider {
  height: 1px;
  background: #e5e7eb;
  margin: 10px 4px;
}
.overview-icon {
  font-size: 14px;
}
.running-tip {
  margin-top: 12px;
  padding: 8px 10px;
  font-size: 12px;
  color: #1d4ed8;
  background: #eff6ff;
  border-radius: 6px;
  display: flex;
  align-items: center;
}
</style>
