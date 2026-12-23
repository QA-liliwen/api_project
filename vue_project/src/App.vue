<template>
  <div id="app">
    <TopMenu></TopMenu>
    <router-view/>
  </div>
</template>

<script>
import TopMenu from './components/TopMenu.vue'

export default {
  name: 'App',
  components: {
    TopMenu
  }
}
</script>

<style>
html {
  overflow-y: scroll;
  scrollbar-gutter: stable;
}
:root {
  --fs-hero: 26px;
  --fs-subtitle: 13px;
  --fs-section: 17px;
  --fs-nav: 15px;
  --fs-side-item: 16px;
  --fs-body: 15px;
  --fs-table-lg: 16px;
  --fs-table-sm: 14px;
  --fs-btn: 15px;
  --fs-meta: 13px;
}
#app {
  font-family: Avenir, Helvetica, Arial, sans-serif;
  -webkit-font-smoothing: antialiased;
  -moz-osx-font-smoothing: grayscale;
  text-align: center;
  color: #2c3e50;
  font-size: var(--fs-body);
}

/* 全站统一主操作按钮（执行 / 开始 / 保存 / 巡检 / 提单：固定绿底） */
.btn-action-green {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 4px;
  background-color: #16a34a;
  border: 1px solid #16a34a;
  color: #fff;
  font-size: var(--fs-table-sm, 14px);
  font-weight: 500;
  line-height: 1.4;
  padding: 6px 14px;
  border-radius: 6px;
  cursor: pointer;
  white-space: nowrap;
  transition: background-color 0.15s ease, border-color 0.15s ease, opacity 0.15s ease;
}
.btn-action-green:hover:not(:disabled) {
  background-color: #15803d;
  border-color: #15803d;
  color: #fff;
}
.btn-action-green:active:not(:disabled) {
  background-color: #166534;
  border-color: #166534;
}
.btn-action-green:disabled {
  opacity: 0.55;
  cursor: not-allowed;
}

/* 全站统一删除按钮（删除 / 删：固定红底） */
.btn-action-red {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 4px;
  background-color: #dc2626;
  border: 1px solid #dc2626;
  color: #fff;
  font-size: var(--fs-table-sm, 14px);
  font-weight: 500;
  line-height: 1.4;
  padding: 6px 14px;
  border-radius: 6px;
  cursor: pointer;
  white-space: nowrap;
  transition: background-color 0.15s ease, border-color 0.15s ease, opacity 0.15s ease;
}
.btn-action-red:hover:not(:disabled) {
  background-color: #b91c1c;
  border-color: #b91c1c;
  color: #fff;
}
.btn-action-red:active:not(:disabled) {
  background-color: #991b1b;
  border-color: #991b1b;
}
.btn-action-red:disabled {
  opacity: 0.55;
  cursor: not-allowed;
}

/* 轻量白底红字删除按钮（用于密集配置表单与行内删除） */
.btn-action-red-plain {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 4px;
  background-color: #fff;
  border: 1px solid transparent;
  color: #dc2626;
  font-size: var(--fs-table-sm, 14px);
  font-weight: 500;
  line-height: 1.4;
  padding: 6px 12px;
  border-radius: 6px;
  cursor: pointer;
  white-space: nowrap;
  transition: background-color 0.15s ease, color 0.15s ease;
}
.btn-action-red-plain:hover:not(:disabled) {
  background-color: #fef2f2;
  color: #b91c1c;
}
.btn-action-red-plain:disabled {
  opacity: 0.55;
  cursor: not-allowed;
}

/* 蓝框编辑按钮（与绿/红按钮同尺寸对齐） */
.btn-action-blue {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 4px;
  background-color: #fff;
  border: 1px solid #2563eb;
  color: #2563eb;
  font-size: var(--fs-table-sm, 14px);
  font-weight: 500;
  line-height: 1.4;
  padding: 6px 14px;
  border-radius: 6px;
  cursor: pointer;
  white-space: nowrap;
  transition: background-color 0.15s ease, border-color 0.15s ease, color 0.15s ease;
}
.btn-action-blue:hover:not(:disabled) {
  background-color: #eff6ff;
  border-color: #1d4ed8;
  color: #1d4ed8;
}
.btn-action-blue:active:not(:disabled) {
  background-color: #dbeafe;
}
.btn-action-blue:disabled {
  opacity: 0.55;
  cursor: not-allowed;
}

.btn-action-sm {
  padding: 4px 10px;
  font-size: var(--fs-table-sm, 14px);
}
.btn-action-xs {
  padding: 2px 8px;
  font-size: var(--fs-meta, 13px);
  border-radius: 4px;
}
.btn-action-lg {
  padding: 8px 16px;
  font-size: var(--fs-side-item, 16px);
}
</style>
