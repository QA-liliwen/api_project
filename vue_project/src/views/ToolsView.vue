<template>
  <div class="tools-page-wrap">
    <!-- 顶部居中大气主标题 + 简明副标题（动态覆盖工具集合所有子页） -->
    <div class="page-hero">
      <h2 class="hero-title">{{ current_tool ? current_tool.name : '工具集合' }}</h2>
      <p class="hero-subtitle">
        {{ (current_tool && current_tool.description) ? current_tool.description : '研发与测试日常高频辅助工具工作台' }}
      </p>
    </div>

    <div class="tools-body">
      <ToolSideMenu @upTools="on_tools"></ToolSideMenu>
      <div class="tool-content-card">
        <component v-if="tool_component" :is="tool_component" :key="tool_key"></component>
        <div v-else-if="tool_key" class="text-muted py-4 text-center">该工具前端开发中</div>
        <div v-else class="text-muted py-4 text-center">请从左侧选择工具</div>
      </div>
    </div>
  </div>
</template>

<script>
import ToolSideMenu from '../components/ToolSideMenu.vue'
import TOOL_COMPONENTS from '../components/tools/index.js'

export default {
  name: 'ToolsView',
  components: {
    ToolSideMenu,
    // 映射表里的工具组件按 tool_key 作为组件名注册，异步加载
    ...TOOL_COMPONENTS
  },
  data(){
    return{
      groups: [],
    }
  },
  computed:{
    tool_key(){
      return this.$route.params.tool_key || ''
    },
    // 映射表里没有该 key 时返回空，由模板渲染占位提示
    tool_component(){
      return TOOL_COMPONENTS[this.tool_key] ? this.tool_key : ''
    },
    // 工具的名称与说明来自数据库，由左侧菜单加载后回传
    current_tool(){
      for (const group of this.groups) {
        for (const tool of group.tools) {
          if (tool.tool_key === this.tool_key) {
            return tool;
          }
        }
      }
      return null;
    }
  },
  methods:{
    on_tools(groups){
      this.groups = groups;
    }
  }
}
</script>

<style scoped>
  .tools-page-wrap{
    box-sizing: border-box;
    background: #f5f7fa;
    min-height: calc(100vh - 52px);
    padding: 22px 10% 44px;
  }
  .page-hero{
    text-align: center;
    padding-bottom: 16px;
    margin-bottom: 20px;
    border-bottom: 1px solid #e5e7eb;
  }
  .hero-title{
    margin: 0;
    font-size: var(--fs-hero, 32px);
    font-weight: 600;
    color: #1f2937;
    letter-spacing: 0.5px;
  }
  .hero-subtitle{
    margin: 6px 0 0;
    font-size: var(--fs-subtitle, 15px);
    color: #6b7280;
  }
  .tools-body{
    display: flex;
    align-items: flex-start;
    gap: 20px;
  }
  .tool-content-card{
    flex: 1;
    min-width: 0;
    background: #fff;
    border: 1px solid #e5e7eb;
    border-radius: 10px;
    box-shadow: 0 2px 10px rgba(15, 23, 42, 0.04);
    padding: 22px 24px;
    min-height: 460px;
  }
</style>
