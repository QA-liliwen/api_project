<template>
  <div class="log-inspector-page">
    <!-- 顶部居中大气主标题 + 简明副标题 -->
    <div class="page-hero">
      <h2 class="hero-title">日志巡检平台</h2>
      <p class="hero-subtitle">SLS 线上日志自动巡检、异常聚合分析与一键 TAPD 提单工作台</p>
    </div>

    <!-- 一级菜单：业务名平铺横向 Pill 条 -->
    <div class="business-bar">
      <div class="business-pills">
        <button
          v-for="biz in businesses"
          :key="biz.id"
          type="button"
          class="biz-pill"
          :class="{ active: activeBusinessId === biz.id }"
          @click="selectBusiness(biz)"
        >
          <span>{{ biz.name }}</span>
        </button>
        <span v-if="!businesses.length && !loadingBusinesses" class="text-muted small">
          暂无业务配置，请点击右侧「+ 管理业务」新建
        </span>
      </div>
      <button type="button" class="btn btn-sm btn-outline-primary flex-shrink-0" @click="configModalVisible = true">
        + 管理业务
      </button>
    </div>

    <!-- 主体：左侧二级类型菜单 + 右侧巡检控制与审核区 -->
    <div v-if="activeBusiness" class="workspace-body">
      <ScopeSideMenu
        :scope-registry="scopeRegistry"
        :enabled-scopes="activeBusiness.enabled_scopes"
        :section-statuses="runDetail ? runDetail.section_statuses : {}"
        :scope-counts="runDetail ? runDetail.scope_counts : {}"
        :review-status-filter="reviewStatusFilter"
        :active-scope="activeScope"
        :checked-scopes="checkedScopes"
        :run-status="runDetail ? runDetail.status : ''"
        @select="selectScope"
        @toggle-scope="toggleCheckedScope"
        @update-checked-scopes="checkedScopes = $event"
      />

      <main class="main-panel">
        <!-- 巡检控制条 -->
        <div class="control-bar">
          <!-- 学科切换按钮行 -->
          <div v-if="subjects.length" class="subject-row">
            <span class="ctrl-label">学科范围：</span>
            <div class="subject-pills">
              <button
                v-for="subj in subjects"
                :key="subj.key"
                type="button"
                class="subject-btn"
                :class="{ active: activeSubject === subj.key }"
                @click="selectSubject(subj.key)"
              >
                {{ subj.label }}
                <span v-if="subj.envs && subj.envs.length" class="subj-env">({{ subj.envs.join('/') }})</span>
              </button>
            </div>
          </div>

          <div class="control-row">
            <div class="control-group">
              <span class="ctrl-label">巡检批次：</span>
              <select
                v-model="activeRunId"
                class="form-select form-select-sm run-select"
                :disabled="!runs.length"
                @change="onRunChange"
              >
                <option v-if="!runs.length" :value="null">暂无巡检记录</option>
                <option v-for="(r, idx) in runs" :key="r.id" :value="r.id">
                  #{{ r.id }} · [{{ (r.subject && r.subject.label) || '全学科' }}] · {{ r.started_at }} [{{ r.status }}]{{ idx === 0 ? ' (最新)' : '' }}
                </option>
              </select>
              <span class="ctrl-label ms-2">巡检范围：</span>
              <select v-model.number="windowHours" class="form-select form-select-sm range-select">
                <option :value="1">一小时</option>
                <option :value="24">一天</option>
                <option :value="72">三天</option>
                <option :value="168">一周</option>
              </select>
              <button
                type="button"
                class="btn-action-green btn-action-sm"
                :disabled="triggering || !checkedScopes.length || (runDetail && runDetail.status === 'running')"
                @click="triggerInspection"
              >
                {{ triggering ? '触发中…' : (runDetail && runDetail.status === 'running' ? '巡检中…' : `立即巡检 (${checkedScopes.length})`) }}
              </button>
            </div>

            <div class="control-group">
              <span class="ctrl-label">状态筛选：</span>
              <select v-model="reviewStatusFilter" class="form-select form-select-sm status-select" @change="loadCandidates">
                <option value="pending">待处理</option>
                <option value="all">全部</option>
                <option value="submitted">已提单</option>
                <option value="ignored">已忽略</option>
              </select>
            </div>
          </div>

          <div class="control-meta">
            <span>日志库：<code>{{ activeBusiness.sls_project }} / {{ activeBusiness.sls_logstore }}</code></span>
            <span>｜ 默认开发：{{ activeBusiness.default_dev_owner || '未设' }}</span>
            <span>｜ 默认测试：{{ activeBusiness.default_qa_owner || '未设' }}</span>
            <span>｜ TAPD 工作区：{{ activeBusiness.tapd_workspace_id || '未设' }}</span>
            <span v-if="runDetail">｜ 窗口：{{ runDetail.window_start }} ~ {{ runDetail.window_end }}</span>
          </div>
        </div>

        <!-- 巡检失败/部分异常提示条 -->
        <div
          v-if="runDetail && runDetail.error_message"
          class="alert py-2 px-3 small mb-2"
          :class="runDetail.status === 'failed' ? 'alert-danger' : 'alert-warning'"
        >
          <strong>{{ runDetail.status === 'failed' ? '巡检失败：' : '部分巡检异常：' }}</strong>{{ runDetail.error_message }}
        </div>

        <!-- 巡检概览面板 -->
        <InspectionOverviewPanel
          v-if="activeScope === 'overview'"
          :run-detail="runDetail"
          :scope-registry="scopeRegistry"
        />

        <!-- 中间 Bug 审核区 -->
        <template v-else>
          <!-- 吸顶操作栏 -->
          <div class="sticky-action-bar">
            <span class="selected-counter">已选 {{ selectedIds.length }} 项</span>
            <button type="button" class="btn btn-sm btn-light border" @click="selectAllCurrent">全选本类</button>
            <button type="button" class="btn btn-sm btn-light border" @click="clearSelection">清空</button>
            <span class="text-muted small ms-1">
              {{ selectedIds.length ? '点击右侧按钮二次确认后提交到 TAPD' : '勾选卡片可展开编辑并提单' }}
            </span>
            <button
              type="button"
              class="btn-action-green btn-action-sm ms-auto"
              :disabled="!selectedIds.length || submittingTapd"
              @click="openConfirmModal"
            >
              {{ submittingTapd ? '提单中…' : '确认提单到 TAPD' }}
            </button>
          </div>

          <!-- 提单结果提示 -->
          <div v-if="submitBanner" class="alert py-2 px-3 small" :class="submitBanner.ok ? 'alert-success' : 'alert-danger'">
            {{ submitBanner.text }}
          </div>

          <!-- 候选卡片列表 -->
          <div v-if="loadingCandidates" class="empty-box">正在加载候选 Bug…</div>
          <div v-else-if="!activeRunId" class="empty-box">
            当前业务还没有巡检批次，点击上方「立即巡检」开始首次巡检。
          </div>
          <div v-else-if="!candidates.length" class="empty-box">
            当前筛选条件下无候选 Bug。
          </div>
          <div v-else>
            <BugCandidateCard
              v-for="cand in candidates"
              :key="cand.id"
              :ref="'card_' + cand.id"
              :candidate="cand"
              :business="activeBusiness"
              :tapd-options="tapdOptions"
              :checked="selectedIds.includes(cand.id)"
              @toggle="toggleSelect"
              @ignore="onIgnoreCandidate"
              @clear-submit="onClearSubmitRecord"
            />
          </div>
        </template>
      </main>
    </div>

    <!-- 业务配置弹窗 -->
    <BusinessConfigModal
      :visible="configModalVisible"
      :businesses="businesses"
      :scope-registry="scopeRegistry"
      :defaults="defaults"
      @close="configModalVisible = false"
      @saved="onBusinessSaved"
      @deleted="onBusinessDeleted"
    />

    <!-- TAPD 提单二次确认弹窗 -->
    <div v-if="confirmModalVisible" class="confirm-mask" @click.self="confirmModalVisible = false">
      <div class="confirm-box">
        <h5 class="mb-2">确认提单到 TAPD</h5>
        <p class="small text-muted mb-2">
          即将把选中的 <strong>{{ pendingBugs.length }}</strong> 条提交到 TAPD
          （工作区 {{ activeBusiness.tapd_workspace_id || '未配置' }}
          <span v-if="activeBusiness.tapd_iteration_name">，迭代 {{ activeBusiness.tapd_iteration_name }}</span>），
          提交后不可自动撤销。
        </p>
        <div class="confirm-list">
          <div v-for="b in pendingBugs" :key="b.candidate_id" class="confirm-list-item">
            • <strong>{{ b.candidate_code }}</strong> · {{ b.title }}
            <span class="text-muted">[{{ b.priority_label }} ｜ 测试/创建：{{ b.tester || '默认' }} → 处理人：{{ b.current_owner || '未填' }}]</span>
          </div>
        </div>
        <div class="d-flex justify-content-end gap-2 mt-3">
          <button type="button" class="btn btn-sm btn-secondary" @click="confirmModalVisible = false">取消</button>
          <button type="button" class="btn-action-green btn-action-sm" @click="doSubmitTapd">确认提交</button>
        </div>
      </div>
    </div>
  </div>
</template>

<script>
import api from '../api'
import ScopeSideMenu from '../components/log_inspector/ScopeSideMenu.vue'
import BugCandidateCard from '../components/log_inspector/BugCandidateCard.vue'
import InspectionOverviewPanel from '../components/log_inspector/InspectionOverviewPanel.vue'
import BusinessConfigModal from '../components/log_inspector/BusinessConfigModal.vue'

export default {
  name: 'LogInspectorView',
  components: {
    ScopeSideMenu,
    BugCandidateCard,
    InspectionOverviewPanel,
    BusinessConfigModal
  },
  data() {
    return {
      loadingBusinesses: false,
      businesses: [],
      scopeRegistry: [],
      subjects: [],
      tapdOptions: { testers: ['吴燕', '李力文'], owners: ['宛超'] },
      defaults: {},
      activeBusinessId: null,
      activeScope: 'error',
      activeSubject: 'all',
      checkedScopes: [],
      windowHours: 168,
      runs: [],
      activeRunId: null,
      runDetail: null,
      reviewStatusFilter: 'pending',
      candidates: [],
      loadingCandidates: false,
      selectedIds: [],
      triggering: false,
      pollTimer: null,
      configModalVisible: false,
      confirmModalVisible: false,
      pendingBugs: [],
      submittingTapd: false,
      submitBanner: null
    }
  },
  computed: {
    activeBusiness() {
      return this.businesses.find(b => b.id === this.activeBusinessId) || null
    }
  },
  mounted() {
    this.loadBusinesses()
  },
  beforeDestroy() {
    this.stopPolling()
  },
  methods: {
    async loadBusinesses(preferBizId = null) {
      this.loadingBusinesses = true
      try {
        const res = await api.get('/api/log_inspector/businesses/')
        const d = res.data.data || {}
        this.businesses = d.businesses || []
        this.scopeRegistry = d.scope_registry || []
        this.subjects = d.subjects || []
        this.tapdOptions = d.tapd_options || { testers: ['吴燕', '李力文'], owners: ['宛超'] }
        this.defaults = d.defaults || {}

        const queryBiz = preferBizId || Number(this.$route.query.business || this.$route.params.business_id || 0)
        const target = this.businesses.find(b => b.id === queryBiz) || this.businesses[0]
        if (target) {
          await this.selectBusiness(target)
        } else {
          this.activeBusinessId = null
          this.runs = []
          this.activeRunId = null
          this.runDetail = null
          this.candidates = []
        }
      } finally {
        this.loadingBusinesses = false
      }
    },
    async selectBusiness(biz) {
      this.stopPolling()
      this.activeBusinessId = biz.id
      this.selectedIds = []
      this.submitBanner = null
      const enabled = (biz.enabled_scopes && biz.enabled_scopes.length)
        ? [...biz.enabled_scopes]
        : this.scopeRegistry.map(r => r.scope_type)
      this.checkedScopes = [...enabled]
      if (this.activeScope !== 'overview' && enabled.length && !enabled.includes(this.activeScope)) {
        this.activeScope = enabled[0]
      }
      await this.loadRuns(biz.id)
    },
    async loadRuns(businessId, preferRunId = null) {
      const res = await api.get('/api/log_inspector/runs/', { params: { business_id: businessId, limit: 20 } })
      this.runs = (res.data.data && res.data.data.runs) || []
      if (preferRunId && this.runs.some(r => r.id === preferRunId)) {
        this.activeRunId = preferRunId
      } else {
        this.activeRunId = this.runs.length ? this.runs[0].id : null
      }
      if (this.activeRunId) {
        await this.loadRunDetail(this.activeRunId)
        await this.loadCandidates()
      } else {
        this.runDetail = null
        this.candidates = []
      }
    },
    async onRunChange() {
      this.stopPolling()
      this.selectedIds = []
      this.submitBanner = null
      if (this.activeRunId) {
        await this.loadRunDetail(this.activeRunId)
        await this.loadCandidates()
      }
    },
    async loadRunDetail(runId) {
      const res = await api.get('/api/log_inspector/runs/detail/', { params: { run_id: runId } })
      this.runDetail = res.data.data || null
      if (this.runDetail && this.runDetail.status === 'running') {
        this.startPolling(runId)
      } else {
        this.stopPolling()
      }
    },
    startPolling(runId) {
      if (this.pollTimer) return
      this.pollTimer = setInterval(async () => {
        if (this.activeRunId !== runId) {
          this.stopPolling()
          return
        }
        try {
          const res = await api.get('/api/log_inspector/runs/detail/', { params: { run_id: runId } })
          this.runDetail = res.data.data || null
          await this.loadCandidates(true)
          if (!this.runDetail || this.runDetail.status !== 'running') {
            this.stopPolling()
            this.loadRuns(this.activeBusinessId, runId)
          }
        } catch (e) {
          this.stopPolling()
        }
      }, 3000)
    },
    stopPolling() {
      if (this.pollTimer) {
        clearInterval(this.pollTimer)
        this.pollTimer = null
      }
    },
    async selectSubject(subjKey) {
      this.activeSubject = subjKey
      this.selectedIds = []
      this.submitBanner = null
      // 优先切到该学科最近一次专属巡检批次；若没有则沿用全学科最新批次并按学科即时筛选
      const matchedRun = this.runs.find(r => r.subject && r.subject.key === subjKey)
      if (matchedRun && matchedRun.id !== this.activeRunId) {
        this.activeRunId = matchedRun.id
        await this.loadRunDetail(this.activeRunId)
      }
      await this.loadCandidates()
    },
    selectScope(scope) {
      this.activeScope = scope
      this.selectedIds = []
      this.submitBanner = null
      if (scope !== 'overview') {
        this.loadCandidates()
      }
    },
    async loadCandidates(silent = false) {
      if (!this.activeRunId || this.activeScope === 'overview') return
      if (!silent) this.loadingCandidates = true
      try {
        const res = await api.get('/api/log_inspector/candidates/', {
          params: {
            run_id: this.activeRunId,
            scope_type: this.activeScope,
            review_status: this.reviewStatusFilter,
            subject: this.activeSubject
          }
        })
        this.candidates = (res.data.data && res.data.data.candidates) || []
      } finally {
        if (!silent) this.loadingCandidates = false
      }
    },
    toggleCheckedScope(scope) {
      const idx = this.checkedScopes.indexOf(scope)
      if (idx >= 0) {
        this.checkedScopes.splice(idx, 1)
      } else {
        this.checkedScopes.push(scope)
      }
    },
    async triggerInspection() {
      if (!this.activeBusiness || !this.checkedScopes.length) return
      this.triggering = true
      try {
        const res = await api.post('/api/log_inspector/runs/trigger/', {
          business_id: this.activeBusiness.id,
          window_hours: this.windowHours,
          scopes: this.checkedScopes,
          subject: this.activeSubject
        })
        const runId = res.data.data && res.data.data.run_id
        if (runId) {
          await this.loadRuns(this.activeBusiness.id, runId)
        }
      } finally {
        this.triggering = false
      }
    },
    toggleSelect(candId) {
      const idx = this.selectedIds.indexOf(candId)
      if (idx >= 0) {
        this.selectedIds.splice(idx, 1)
      } else {
        this.selectedIds.push(candId)
      }
    },
    selectAllCurrent() {
      this.selectedIds = this.candidates
        .filter(c => c.review_status !== 'submitted')
        .map(c => c.id)
    },
    clearSelection() {
      this.selectedIds = []
    },
    async onIgnoreCandidate(payload) {
      await api.post('/api/log_inspector/candidates/ignore/', payload)
      this.selectedIds = this.selectedIds.filter(id => id !== payload.id)
      await this.loadRunDetail(this.activeRunId)
      await this.loadCandidates()
    },
    async onClearSubmitRecord(payload) {
      await api.post('/api/log_inspector/candidates/clear_submit/', payload)
      this.selectedIds = this.selectedIds.filter(id => id !== payload.id)
      await this.loadRunDetail(this.activeRunId)
      await this.loadCandidates()
    },
    openConfirmModal() {
      const bugs = []
      for (const id of this.selectedIds) {
        const refArr = this.$refs['card_' + id]
        const cardComp = Array.isArray(refArr) ? refArr[0] : refArr
        if (cardComp && cardComp.buildTapdPayload) {
          const item = cardComp.buildTapdPayload()
          if (!item.title) {
            alert(`候选 ${item.candidate_code} 标题不能为空`)
            return
          }
          bugs.push(item)
        }
      }
      if (!bugs.length) return
      this.pendingBugs = bugs
      this.confirmModalVisible = true
    },
    async doSubmitTapd() {
      const bugs = this.pendingBugs
      this.confirmModalVisible = false
      this.submittingTapd = true
      this.submitBanner = null
      try {
        const res = await api.post('/api/log_inspector/candidates/submit_tapd/', {
          workspace_id: this.activeBusiness.tapd_workspace_id,
          bugs
        })
        const data = res.data.data || {}
        const results = data.results || []
        const okList = results.filter(r => r.ok)
        const badList = results.filter(r => !r.ok)
        let msg = `成功提交 ${okList.length} 条`
        if (okList.length) {
          msg += '：' + okList.map(x => `${x.candidate_code || x.candidate_id} → #${x.bug_id}`).join('、')
        }
        if (badList.length) {
          msg += `；失败 ${badList.length} 条：` + badList.map(x => `${x.candidate_code || x.candidate_id}(${x.error})`).join('、')
        }
        this.submitBanner = { ok: badList.length === 0, text: msg }
        this.selectedIds = []
        await this.loadRunDetail(this.activeRunId)
        await this.loadCandidates()
      } finally {
        this.submittingTapd = false
      }
    },
    async onBusinessSaved(savedBiz) {
      this.configModalVisible = false
      await this.loadBusinesses(savedBiz && savedBiz.id)
    },
    async onBusinessDeleted() {
      this.configModalVisible = false
      await this.loadBusinesses()
    }
  }
}
</script>

<style scoped>
.log-inspector-page {
  box-sizing: border-box;
  text-align: left;
  background: #f5f7fa;
  min-height: calc(100vh - 52px);
  padding: 22px 10% 60px;
}
.page-hero {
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
@media (max-width: 992px) {
  .log-inspector-page {
    padding: 14px 16px 60px;
  }
}
.business-bar {
  background: #fff;
  border: 1px solid #e5e7eb;
  border-radius: 10px;
  padding: 10px 14px;
  margin-bottom: 14px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}
.business-pills {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  align-items: center;
}
.biz-pill {
  border: 1px solid #d1d5db;
  background: #f9fafb;
  color: #374151;
  border-radius: 999px;
  padding: 5px 14px;
  font-size: 13px;
  font-weight: 500;
  cursor: pointer;
  transition: all 0.15s ease;
}
.biz-pill:hover {
  border-color: #1a73e8;
  color: #1a73e8;
}
.biz-pill.active {
  background: #1a73e8;
  border-color: #1a73e8;
  color: #fff;
  font-weight: 600;
}
.pill-qa {
  font-size: 12px;
  opacity: 0.85;
  margin-left: 4px;
}
.workspace-body {
  display: flex;
  gap: 14px;
  align-items: flex-start;
}
.main-panel {
  flex: 1;
  min-width: 0;
}
.control-bar {
  background: #fff;
  border: 1px solid #e5e7eb;
  border-radius: 10px;
  padding: 12px 16px;
  margin-bottom: 12px;
}
.subject-row {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
  padding-bottom: 10px;
  margin-bottom: 10px;
  border-bottom: 1px solid #f3f4f6;
}
.subject-pills {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}
.subject-btn {
  border: 1px solid #d1d5db;
  background: #f9fafb;
  color: #374151;
  border-radius: 6px;
  height: 31px;
  padding: 0 11px;
  font-size: 14px;
  line-height: 29px;
  cursor: pointer;
  transition: all 0.15s ease;
}
.subject-btn:hover {
  border-color: #1a73e8;
  color: #1a73e8;
}
.subject-btn.active {
  background: #e8f0fe;
  border-color: #1a73e8;
  color: #1a73e8;
  font-weight: 600;
}
.subj-env {
  font-size: 12px;
  opacity: 0.75;
  margin-left: 2px;
}
.control-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  flex-wrap: wrap;
  gap: 10px;
}
.control-group {
  display: flex;
  align-items: center;
  gap: 8px;
}
.ctrl-label {
  font-size: 14px;
  font-weight: 600;
  color: #4b5563;
  white-space: nowrap;
}
.run-select {
  width: 300px;
}
.range-select {
  width: 96px;
}
.status-select {
  width: 110px;
}
.control-meta {
  margin-top: 8px;
  padding-top: 8px;
  border-top: 1px solid #f3f4f6;
  font-size: 12px;
  color: #6b7280;
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}
.sticky-action-bar {
  position: sticky;
  top: 8px;
  z-index: 20;
  background: #fff;
  border: 1px solid #dadce0;
  border-radius: 10px;
  padding: 10px 16px;
  margin-bottom: 12px;
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.06);
}
.selected-counter {
  font-weight: 700;
  color: #1a73e8;
  font-size: 14px;
}
.empty-box {
  background: #fff;
  border: 1px dashed #d1d5db;
  border-radius: 10px;
  padding: 40px 20px;
  text-align: center;
  color: #6b7280;
  font-size: 14px;
}
.confirm-mask {
  position: fixed;
  inset: 0;
  background: rgba(0, 0, 0, 0.45);
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: 1060;
}
.confirm-box {
  background: #fff;
  border-radius: 12px;
  padding: 20px 24px;
  width: 560px;
  max-width: calc(100vw - 32px);
  box-shadow: 0 12px 40px rgba(0, 0, 0, 0.25);
}
.confirm-list {
  background: #f8f9fa;
  border: 1px solid #dadce0;
  border-radius: 6px;
  padding: 10px 12px;
  max-height: 240px;
  overflow-y: auto;
  font-size: 13px;
}
.confirm-list-item {
  padding: 3px 0;
}
</style>
