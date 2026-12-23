<template>
  <div class="flow-run-page">
    <div class="page-hero">
      <div class="hero-center">
        <h2 class="hero-title">接口流工厂 · 执行工作台</h2>
        <p class="hero-subtitle">选择环境并填写参数，一键执行接口流造数</p>
      </div>
      <div class="hero-actions">
        <button class="ghost-btn" @click="$router.push('/api_flow/')">← 返回列表</button>
        <button class="ghost-btn" @click="copy_link">复制分享链接</button>
        <button class="ghost-btn ghost-primary fw-semibold" @click="$router.push('/api_flow/' + tool_id + '/edit/')">编辑该工具</button>
      </div>
    </div>
    <div class="run-box">
      <FlowRunPanel :tool-id="tool_id"></FlowRunPanel>
    </div>
  </div>
</template>

<script>
import FlowRunPanel from '../components/api_flow/FlowRunPanel.vue'

export default {
  name: 'ApiFlowRunView',
  components: { FlowRunPanel },
  computed: {
    tool_id() {
      return this.$route.params.id
    }
  },
  methods: {
    copy_link() {
      const url = window.location.href
      if (this.$copyText) {
        this.$copyText(url).then(() => alert('已复制链接：\n' + url))
      } else if (navigator.clipboard) {
        navigator.clipboard.writeText(url).then(() => alert('已复制链接：\n' + url))
      }
    }
  }
}
</script>

<style scoped>
.flow-run-page {
  box-sizing: border-box;
  background: #f5f7fa;
  min-height: calc(100vh - 52px);
  padding: 22px 10% 40px;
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
.run-box {
  border: 1px solid #eaedf1;
  border-radius: 10px;
  padding: 20px;
  background: #fff;
  box-shadow: 0 2px 12px rgba(15, 23, 42, 0.04);
  min-height: calc(100vh - 210px);
  display: flex;
  flex-direction: column;
}
.ghost-btn {
  border: none;
  background: transparent;
  color: #555;
  font-size: 13px;
  padding: 5px 10px;
  border-radius: 5px;
  cursor: pointer;
  transition: background-color 0.15s ease, color 0.15s ease;
}
.ghost-btn:hover {
  background-color: #f1f3f5;
  color: #1f2937;
}
.ghost-primary { color: #0d6efd; }
.ghost-primary:hover { background-color: #eef5ff; }
</style>
