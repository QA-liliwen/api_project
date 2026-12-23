<template>
  <div class="overview-panel">
    <!-- 1. 各段执行状态与耗时 -->
    <div class="panel-card">
      <div class="panel-title">执行耗时与各类型状态</div>
      <div v-if="runDetail" class="meta-strip">
        <span>整体状态：<strong>{{ runDetail.status }}</strong></span>
        <span>｜ 总耗时：<strong>{{ (runDetail.timing && runDetail.timing.total_elapsed_s) || 0 }}s</strong></span>
        <span>｜ 主窗口：{{ runDetail.window_start }} ~ {{ runDetail.window_end }}</span>
      </div>
      <table class="table table-sm table-bordered align-middle mb-0">
        <thead class="table-light">
          <tr>
            <th>巡检类型</th>
            <th>状态</th>
            <th>产出候选数</th>
            <th>耗时 (s)</th>
            <th>备注 / 错误</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="row in sectionRows" :key="row.scope">
            <td>{{ row.label }} ({{ row.scope }})</td>
            <td>
              <span class="badge" :class="badgeClass(row.status)">{{ row.status }}</span>
            </td>
            <td>{{ row.count }}</td>
            <td>{{ row.elapsed_s }}</td>
            <td class="text-danger small">{{ row.error || '-' }}</td>
          </tr>
          <tr v-if="!sectionRows.length">
            <td colspan="5" class="text-center text-muted">暂无执行数据</td>
          </tr>
        </tbody>
      </table>
    </div>

    <!-- 2. reportOpenError 概览与按天趋势 -->
    <div v-if="openErrorData" class="panel-card">
      <div class="panel-title">习题打开异常上报（reportOpenError）概览与趋势</div>
      <div class="kpi-grid">
        <div class="kpi-item">
          <div class="kpi-label">上报总量</div>
          <div class="kpi-val">{{ openStats.total_cnt || 0 }}</div>
        </div>
        <div class="kpi-item">
          <div class="kpi-label">空 RequestBody 占比</div>
          <div class="kpi-val">{{ openStats.empty_rate || 0 }}%</div>
          <div class="kpi-sub">{{ openStats.empty_cnt || 0 }} 条</div>
        </div>
        <div class="kpi-item">
          <div class="kpi-label">去重题目数（近似）</div>
          <div class="kpi-val">{{ openStats.uniq_question_cnt || 0 }}</div>
        </div>
        <div class="kpi-item">
          <div class="kpi-label">多条 items 批量上报</div>
          <div class="kpi-val">{{ openStats.multi_item_rate || 0 }}%</div>
          <div class="kpi-sub">{{ openStats.multi_item_cnt || 0 }} 条</div>
        </div>
      </div>

      <div v-if="dailyData.length" class="chart-wrap">
        <div class="sub-title">按天上报趋势</div>
        <div ref="dailyChart" class="daily-chart"></div>
      </div>

      <div v-if="topQuestions.length" class="mt-3">
        <div class="sub-title">高频报错题目 Top 10</div>
        <table class="table table-sm table-striped table-bordered align-middle mb-0">
          <thead class="table-light">
            <tr>
              <th>questionId</th>
              <th>错误类型（去参）</th>
              <th>errorType</th>
              <th>上报次数</th>
              <th>topic</th>
              <th>最近 traceId</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="(q, idx) in topQuestions" :key="idx">
              <td><code>{{ q.question_id }}</code></td>
              <td class="small">{{ q.err_msg || '(空)' }}</td>
              <td>{{ q.err_type || '-' }}</td>
              <td><strong>{{ q.cnt }}</strong></td>
              <td>{{ q.topic || '-' }}</td>
              <td class="small"><code>{{ q.sample_trace_id || '-' }}</code></td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
  </div>
</template>

<script>
import * as echarts from 'echarts'

export default {
  name: 'InspectionOverviewPanel',
  props: {
    runDetail: { type: Object, default: null },
    scopeRegistry: { type: Array, default: () => [] }
  },
  data() {
    return {
      chartInstance: null
    }
  },
  computed: {
    sectionRows() {
      const statuses = (this.runDetail && this.runDetail.section_statuses) || {}
      const labelMap = {}
      this.scopeRegistry.forEach(r => {
        labelMap[r.scope_type] = r.label
      })
      return Object.keys(statuses).map(scope => ({
        scope,
        label: labelMap[scope] || scope,
        status: statuses[scope].status || 'pending',
        count: statuses[scope].count || 0,
        elapsed_s: statuses[scope].elapsed_s || 0,
        error: statuses[scope].error || ''
      }))
    },
    openErrorData() {
      const ov = (this.runDetail && this.runDetail.overview_data) || {}
      return ov.open_error || null
    },
    openStats() {
      return (this.openErrorData && this.openErrorData.stats) || {}
    },
    topQuestions() {
      return (this.openErrorData && this.openErrorData.top_questions) || []
    },
    dailyData() {
      return (this.openErrorData && this.openErrorData.daily) || []
    }
  },
  watch: {
    dailyData: {
      handler() {
        this.$nextTick(() => this.renderChart())
      },
      deep: true
    }
  },
  mounted() {
    this.$nextTick(() => this.renderChart())
    window.addEventListener('resize', this.handleResize)
  },
  beforeDestroy() {
    window.removeEventListener('resize', this.handleResize)
    if (this.chartInstance) {
      this.chartInstance.dispose()
      this.chartInstance = null
    }
  },
  methods: {
    badgeClass(status) {
      if (status === 'ok') return 'bg-success'
      if (status === 'running') return 'bg-primary'
      if (status === 'partial') return 'bg-warning text-dark'
      if (status === 'error') return 'bg-danger'
      return 'bg-secondary'
    },
    renderChart() {
      if (!this.$refs.dailyChart || !this.dailyData.length) return
      if (!this.chartInstance) {
        this.chartInstance = echarts.init(this.$refs.dailyChart)
      }
      this.chartInstance.setOption({
        tooltip: { trigger: 'axis' },
        grid: { left: 50, right: 20, top: 20, bottom: 32 },
        xAxis: {
          type: 'category',
          data: this.dailyData.map(d => d.day)
        },
        yAxis: { type: 'value' },
        series: [
          {
            name: '上报次数',
            type: 'bar',
            barMaxWidth: 36,
            itemStyle: { color: '#1a73e8', borderRadius: [4, 4, 0, 0] },
            data: this.dailyData.map(d => d.cnt)
          }
        ]
      })
    },
    handleResize() {
      if (this.chartInstance) this.chartInstance.resize()
    }
  }
}
</script>

<style scoped>
.panel-card {
  background: #fff;
  border: 1px solid #e5e7eb;
  border-radius: 10px;
  padding: 16px 18px;
  margin-bottom: 14px;
}
.panel-title {
  font-size: 15px;
  font-weight: 700;
  color: #1f2937;
  margin-bottom: 10px;
}
.sub-title {
  font-size: 13px;
  font-weight: 600;
  color: #374151;
  margin-bottom: 8px;
}
.meta-strip {
  font-size: 12px;
  color: #4b5563;
  margin-bottom: 10px;
}
.kpi-grid {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 10px;
  margin-bottom: 14px;
}
.kpi-item {
  background: #f8fafc;
  border: 1px solid #e5e7eb;
  border-radius: 8px;
  padding: 10px 12px;
}
.kpi-label {
  font-size: 12px;
  color: #6b7280;
}
.kpi-val {
  font-size: 20px;
  font-weight: 700;
  color: #111827;
  margin-top: 2px;
}
.kpi-sub {
  font-size: 11px;
  color: #6b7280;
}
.daily-chart {
  width: 100%;
  height: 240px;
}
</style>
