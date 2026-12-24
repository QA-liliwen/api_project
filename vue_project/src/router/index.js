import Vue from 'vue'
import VueRouter from 'vue-router'
import HomeView from '../views/HomeView.vue'
import InterfaceView from '../views/InterfaceView.vue'
import RunResultView from '../views/RunResultView.vue'
import ToolsView from '../views/ToolsView.vue'
import LogInspectorView from '../views/LogInspectorView.vue'
import ApiFlowListView from '../views/ApiFlowListView.vue'
import ApiFlowEditView from '../views/ApiFlowEditView.vue'
import ApiFlowRunView from '../views/ApiFlowRunView.vue'
import ScheduleView from '../views/ScheduleView.vue'

Vue.use(VueRouter)

const routes = [
  {
    path: '/api_list/:tag_id/',
    name: 'home',
    component: HomeView
  },
  {
    path: '/interfaces/',
    name: 'interfaces',
    component: InterfaceView
  },
  {
    path: '/run_results/',
    name: 'run_results',
    component: RunResultView
  },
  {
    path: '/tools/:tool_key/',
    name: 'tools',
    component: ToolsView
  },
  {
    path: '/tools/',
    name: 'tools_index',
    component: ToolsView
  },
  {
    path: '/log_inspector/',
    name: 'log_inspector',
    component: LogInspectorView
  },
  {
    path: '/log_inspector/:business_id/:scope_key?/',
    name: 'log_inspector_detail',
    component: LogInspectorView
  },
  {
    path: '/api_flow/',
    name: 'api_flow_list',
    component: ApiFlowListView
  },
  {
    path: '/api_flow/:id/edit/',
    name: 'api_flow_edit',
    component: ApiFlowEditView
  },
  {
    path: '/api_flow/:id/run/',
    name: 'api_flow_run',
    component: ApiFlowRunView
  },
  {
    path: '/schedules/',
    name: 'schedules',
    component: ScheduleView
  },
  {
    path: '/api_list/',
    redirect: '/api_list/1/'
  }
]

const router = new VueRouter({
  mode: 'history',
  routes
})

export default router