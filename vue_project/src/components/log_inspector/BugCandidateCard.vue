<template>
  <div class="bug-card" :class="{ sel: checked, 'is-submitted': candidate.review_status === 'submitted', 'is-ignored': candidate.review_status === 'ignored' }">
    <div class="card-head" @click="onToggle">
      <input
        type="checkbox"
        :checked="checked"
        :disabled="candidate.review_status === 'submitted'"
        @click.stop="onToggle"
      />
      <div class="head-main">
        <div class="head-title-row">
          <span class="prio-tag" :class="form.priority">{{ form.priority }}</span>
          <span class="cand-code">{{ candidate.candidate_code }}</span>
          <span class="cand-title">{{ form.title }}</span>
        </div>
        <div class="head-meta">
          <span>模块：{{ candidate.module_name || '-' }}</span>
          <span>｜ 代码：{{ candidate.code_location || '-' }}</span>
        </div>
        <div class="head-tags">
          <span v-if="candidate.review_status === 'submitted'" class="status-pill pill-submitted pill-removable">
            <span>已提单 #{{ candidate.tapd_bug_id }}</span>
            <button
              type="button"
              class="pill-del-btn"
              title="删除此提单记录"
              @click.stop="handleClearSubmit(candidate.id, candidate.tapd_bug_id)"
            >×</button>
          </span>
          <span v-else-if="candidate.review_status === 'ignored'" class="status-pill pill-ignored">
            已忽略{{ candidate.ignore_reason ? '：' + candidate.ignore_reason : '' }}
          </span>
          <span v-if="candidate.history_tag && candidate.history_tag.review_status === 'submitted'" class="status-pill pill-hist-sub pill-removable">
            <span>历史已提单 #{{ candidate.history_tag.tapd_bug_id }}（仍在复现）</span>
            <button
              v-if="candidate.history_tag.candidate_id"
              type="button"
              class="pill-del-btn"
              title="删除此历史提单记录"
              @click.stop="handleClearSubmit(candidate.history_tag.candidate_id, candidate.history_tag.tapd_bug_id)"
            >×</button>
          </span>
          <span v-else-if="candidate.history_tag && candidate.history_tag.review_status === 'ignored'" class="status-pill pill-hist-ign">
            历史已忽略{{ candidate.history_tag.ignore_reason ? '：' + candidate.history_tag.ignore_reason : '' }}
          </span>
        </div>
      </div>
      <div class="head-actions" @click.stop>
        <button
          v-if="candidate.review_status === 'pending'"
          type="button"
          class="btn btn-sm btn-outline-secondary"
          @click="handleIgnore"
        >
          忽略
        </button>
        <button
          v-else-if="candidate.review_status === 'ignored'"
          type="button"
          class="btn btn-sm btn-outline-primary"
          @click="handleRestore"
        >
          恢复待处理
        </button>
      </div>
    </div>

    <div v-if="checked" class="card-body-edit">
      <div>
        <label class="req">标题</label>
        <input type="text" class="form-control form-control-sm" v-model="form.title" />
      </div>

      <div class="edit-grid-2">
        <div>
          <label class="req">测试人员（同步作为创建人）</label>
          <select class="form-select form-select-sm" v-model="form.tester">
            <option v-for="t in testerOptions" :key="t" :value="t">{{ t }}</option>
          </select>
        </div>
        <div>
          <label class="req">处理人</label>
          <select class="form-select form-select-sm" v-model="form.current_owner">
            <option v-for="o in ownerOptions" :key="o" :value="o">{{ o }}</option>
          </select>
        </div>
      </div>

      <div class="edit-grid-2">
        <div>
          <label>优先级</label>
          <select class="form-select form-select-sm" v-model="form.priority">
            <option value="P0">P0</option>
            <option value="P1">P1</option>
            <option value="P2">P2</option>
            <option value="P3">P3</option>
          </select>
        </div>
        <div>
          <label>迭代 ID</label>
          <input type="text" class="form-control form-control-sm" v-model="form.iteration_id" placeholder="TAPD 迭代 ID" />
        </div>
      </div>

      <div class="edit-grid-2">
        <div>
          <label>环境</label>
          <input type="text" class="form-control form-control-sm" v-model="form.environment" />
        </div>
        <div>
          <label>账号</label>
          <input type="text" class="form-control form-control-sm" v-model="form.account" placeholder="如：测试账号 / 学生账号" />
        </div>
      </div>

      <label class="req">问题</label>
      <textarea class="form-control form-control-sm" rows="3" v-model="form.problem"></textarea>

      <label class="req">预期</label>
      <textarea class="form-control form-control-sm" rows="2" v-model="form.expected"></textarea>

      <label class="req">实际</label>
      <textarea class="form-control form-control-sm" rows="2" v-model="form.actual"></textarea>

      <!-- 日志定位与示例折叠区 -->
      <details class="evidence-box">
        <summary>日志定位与示例（SLS 复核证据包）</summary>
        <div v-if="ev && (ev.query || ev.excerpt || ev.trace_id)" class="evidence-content">
          <div class="evidence-grid">
            <template v-if="ev.sample_type"><span>样本类型</span><span>{{ ev.sample_type }}</span></template>
            <template v-if="ev.project || ev.logstore"><span>日志库</span><span>{{ ev.project }} / {{ ev.logstore }}</span></template>
            <template v-if="ev.topic"><span>topic</span><span>{{ ev.topic }}</span></template>
            <template v-if="ev.sample_time"><span>样本时间</span><span>{{ ev.sample_time }}</span></template>
            <template v-if="ev.trace_id"><span>traceId</span><span>{{ ev.trace_id }}</span></template>
            <template v-if="ev.query_start"><span>查询开始</span><span>{{ ev.query_start }}</span></template>
            <template v-if="ev.query_end"><span>查询结束</span><span>{{ ev.query_end }}</span></template>
          </div>
          <div class="evidence-actions">
            <button type="button" class="btn btn-sm btn-light border" @click="copyText(ev.query || ev.fallback_query, 'query')">
              {{ copiedKey === 'query' ? '已复制' : '复制 SLS 查询' }}
            </button>
            <button v-if="ev.trace_id" type="button" class="btn btn-sm btn-light border" @click="copyText(ev.trace_id, 'trace')">
              {{ copiedKey === 'trace' ? '已复制' : '复制 traceId' }}
            </button>
            <button
              v-if="ev.fallback_query && ev.fallback_query !== ev.query"
              type="button"
              class="btn btn-sm btn-light border"
              @click="copyText(ev.fallback_query, 'fallback')"
            >
              {{ copiedKey === 'fallback' ? '已复制' : '复制接口查询' }}
            </button>
          </div>
          <div v-if="ev.query || ev.fallback_query">
            <label>SLS 查询条件</label>
            <pre class="code-pre">{{ ev.query || ev.fallback_query }}</pre>
          </div>
          <div v-if="ev.excerpt">
            <label>脱敏示例日志</label>
            <pre class="code-pre">{{ ev.excerpt }}</pre>
          </div>
          <div class="text-muted small">{{ ev.note || '样本仅用于定位，完整日志请在 SLS 查看。' }}</div>
        </div>
        <div v-else class="evidence-content text-muted">
          暂无精确日志样本。
        </div>
      </details>

      <label>日志举例（来自 SLS 生产日志，可编辑；提交时写入 TAPD 正文）</label>
      <textarea class="form-control form-control-sm mono-textarea" rows="5" v-model="form.log_samples"></textarea>

      <label>代码问题路径（仓库相对路径 + 行号，可编辑；提交时写入 TAPD 正文）</label>
      <textarea class="form-control form-control-sm mono-textarea" rows="2" v-model="form.code_paths"></textarea>

      <div class="extra-label-row">
        <label class="mb-0">补充说明（可选，含复现 cURL）</label>
        <div class="extra-actions">
          <button
            type="button"
            class="btn btn-sm btn-light border py-0 px-2"
            :disabled="generatingCurl"
            @click="handleGenerateCurl"
          >
            {{ generatingCurl ? '生成中…' : '从日志生成 cURL' }}
          </button>
          <button
            v-if="form.extra"
            type="button"
            class="btn btn-sm btn-light border py-0 px-2"
            @click="copyText(form.extra, 'curl')"
          >
            {{ copiedKey === 'curl' ? '已复制' : '复制' }}
          </button>
        </div>
      </div>
      <textarea
        class="form-control form-control-sm mono-textarea"
        rows="6"
        v-model="form.extra"
        placeholder="可自动带出复现 cURL 或填写其他说明信息"
      ></textarea>
    </div>
  </div>
</template>

<script>
import api from '../../api'

function escHtml(str) {
  return String(str || '').replace(/[&<>]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;' }[c]))
}

export default {
  name: 'BugCandidateCard',
  props: {
    candidate: { type: Object, required: true },
    business: { type: Object, default: null },
    tapdOptions: { type: Object, default: () => ({}) },
    checked: { type: Boolean, default: false }
  },
  data() {
    const biz = this.business || {}
    const testers = (this.tapdOptions && this.tapdOptions.testers && this.tapdOptions.testers.length)
      ? this.tapdOptions.testers
      : ['吴燕', '李力文']
    const owners = (this.tapdOptions && this.tapdOptions.owners && this.tapdOptions.owners.length)
      ? this.tapdOptions.owners
      : ['宛超']
    const defaultTester = testers.includes(biz.default_qa_owner) ? biz.default_qa_owner : testers[0]
    const defaultOwner = owners.includes(biz.default_dev_owner) ? biz.default_dev_owner : owners[0]
    const ev = this.candidate.log_evidence || {}
    return {
      copiedKey: '',
      generatingCurl: false,
      form: {
        title: this.candidate.title || '',
        priority: this.candidate.priority || 'P2',
        tester: defaultTester,
        current_owner: defaultOwner,
        iteration_id: biz.tapd_iteration_id || '',
        environment: this.candidate.environment || '',
        account: this.candidate.account || '',
        problem: this.candidate.problem || '',
        expected: this.candidate.expected || '',
        actual: this.candidate.actual || '',
        log_samples: this.candidate.log_samples || '',
        code_paths: this.candidate.code_paths || '',
        extra: ev.sample_curl || ''
      }
    }
  },
  computed: {
    ev() {
      return this.candidate.log_evidence || {}
    },
    testerOptions() {
      return (this.tapdOptions && this.tapdOptions.testers && this.tapdOptions.testers.length)
        ? this.tapdOptions.testers
        : ['吴燕', '李力文']
    },
    ownerOptions() {
      return (this.tapdOptions && this.tapdOptions.owners && this.tapdOptions.owners.length)
        ? this.tapdOptions.owners
        : ['宛超']
    }
  },
  methods: {
    onToggle() {
      if (this.candidate.review_status === 'submitted') return
      this.$emit('toggle', this.candidate.id)
    },
    handleIgnore() {
      const reason = window.prompt('请输入忽略原因（可选，如：运维噪声 / 已知问题）：', '')
      if (reason === null) return
      this.$emit('ignore', {
        id: this.candidate.id,
        review_status: 'ignored',
        ignore_reason: reason.trim()
      })
    },
    handleRestore() {
      this.$emit('ignore', {
        id: this.candidate.id,
        review_status: 'pending',
        ignore_reason: ''
      })
    },
    handleClearSubmit(targetId, bugId) {
      if (!targetId) return
      const label = bugId ? ` #${bugId}` : ''
      if (!window.confirm(`确认删除提单记录${label}吗？（仅删除平台内记录，不会删除 TAPD 缺陷）`)) {
        return
      }
      this.$emit('clear-submit', { id: targetId })
    },
    async handleGenerateCurl() {
      if (this.generatingCurl) return
      this.generatingCurl = true
      try {
        const res = await api.post('/api/log_inspector/candidates/generate_curl/', {
          id: this.candidate.id
        })
        const curl = (res.data.data && res.data.data.curl) || ''
        if (curl) {
          const cur = (this.form.extra || '').trim()
          if (!cur || cur.startsWith('curl ')) {
            this.form.extra = curl
          } else {
            this.form.extra = cur + '\n\n' + curl
          }
        }
      } finally {
        this.generatingCurl = false
      }
    },
    copyText(text, key) {
      if (!text) return
      const done = () => {
        this.copiedKey = key
        setTimeout(() => {
          if (this.copiedKey === key) this.copiedKey = ''
        }, 1200)
      }
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(text).then(done).catch(() => this.fallbackCopy(text, done))
      } else {
        this.fallbackCopy(text, done)
      }
    },
    fallbackCopy(text, cb) {
      const ta = document.createElement('textarea')
      ta.value = text
      ta.style.position = 'fixed'
      ta.style.opacity = '0'
      document.body.appendChild(ta)
      ta.select()
      try {
        document.execCommand('copy')
        cb()
      } catch (e) {
        window.prompt('浏览器未授权自动复制，请按 Ctrl+C 复制：', text)
      }
      document.body.removeChild(ta)
    },
    buildTapdPayload() {
      const line = s => '<div>' + escHtml(s).replace(/\r?\n/g, '<br/>') + '</div>'
      const pre = s =>
        '<div>' +
        escHtml(s)
          .replace(/^( +)/gm, m => '&nbsp;'.repeat(m.length))
          .replace(/\r?\n/g, '<br/>') +
        '</div>'
      const desc = [
        line('环境：' + (this.form.environment || '待补充')),
        line('账号：' + (this.form.account || '待补充')),
        line('问题：' + (this.form.problem || '').trim()),
        line('预期：' + (this.form.expected || '').trim()),
        line('实际：' + (this.form.actual || '').trim())
      ]
      if ((this.form.extra || '').trim()) {
        desc.push(line('【补充说明】'), pre(this.form.extra.trim()))
      }
      desc.push(line(''))
      const ev = this.ev
      if (ev && ev.excerpt) {
        const locLine = [
          ev.topic && 'topic=' + ev.topic,
          ev.sample_time && '时间=' + ev.sample_time,
          ev.trace_id && 'traceId=' + ev.trace_id
        ]
          .filter(Boolean)
          .join('  ')
        desc.push(line('【日志定位】' + locLine), pre(ev.excerpt))
      }
      if (ev && (ev.query || ev.fallback_query)) {
        desc.push(line('【SLS 查询条件】' + (ev.query || ev.fallback_query)))
      }
      if ((this.form.log_samples || '').trim()) {
        desc.push(line('【日志举例】'), pre(this.form.log_samples.trim()))
      }
      if ((this.form.code_paths || '').trim()) {
        desc.push(line('【代码问题路径】'), pre(this.form.code_paths.trim()))
      }
      desc.push(
        line('【代码位置】' + (this.candidate.code_location || '—')),
        line('【分析来源】api_project 日志巡检平台（SLS 生产日志自动巡检）')
      )
      return {
        candidate_id: this.candidate.id,
        candidate_code: this.candidate.candidate_code,
        title: (this.form.title || '').trim(),
        description: desc.join(''),
        priority_label: this.form.priority,
        tester: (this.form.tester || '').trim(),
        current_owner: (this.form.current_owner || '').trim(),
        iteration_id: (this.form.iteration_id || '').trim()
      }
    }
  }
}
</script>

<style scoped>
.bug-card {
  background: #fff;
  border: 1px solid #dadce0;
  border-radius: 10px;
  margin-bottom: 12px;
  overflow: hidden;
  transition: border-color 0.15s ease, box-shadow 0.15s ease;
}
.bug-card.sel {
  border-color: #1a73e8;
  box-shadow: 0 0 0 2px rgba(26, 115, 232, 0.12);
}
.bug-card.is-submitted {
  background: #f8fafc;
}
.bug-card.is-ignored {
  opacity: 0.78;
}
.card-head {
  padding: 13px 16px;
  display: flex;
  gap: 12px;
  align-items: flex-start;
  cursor: pointer;
}
.card-head input[type='checkbox'] {
  width: 18px;
  height: 18px;
  margin-top: 3px;
  accent-color: #1a73e8;
  flex-shrink: 0;
}
.head-main {
  flex: 1;
  min-width: 0;
}
.head-title-row {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}
.prio-tag {
  font-size: 11px;
  font-weight: 700;
  color: #fff;
  padding: 2px 8px;
  border-radius: 4px;
}
.prio-tag.P0 { background: #d93025; }
.prio-tag.P1 { background: #e37400; }
.prio-tag.P2 { background: #b58500; }
.prio-tag.P3 { background: #6b7280; }
.cand-code {
  font-size: 12px;
  font-weight: 700;
  color: #4b5563;
}
.cand-title {
  font-weight: 600;
  font-size: 14px;
  color: #202124;
  word-break: break-word;
}
.head-meta {
  color: #5f6368;
  font-size: 12px;
  margin-top: 4px;
}
.head-tags {
  display: flex;
  gap: 6px;
  flex-wrap: wrap;
  margin-top: 6px;
}
.status-pill {
  font-size: 11px;
  padding: 2px 8px;
  border-radius: 999px;
  font-weight: 600;
}
.pill-removable {
  display: inline-flex;
  align-items: center;
  gap: 4px;
}
.pill-del-btn {
  display: none;
  border: none;
  background: rgba(0, 0, 0, 0.12);
  color: inherit;
  width: 15px;
  height: 15px;
  border-radius: 50%;
  padding: 0;
  font-size: 12px;
  line-height: 13px;
  cursor: pointer;
  align-items: center;
  justify-content: center;
}
.pill-removable:hover .pill-del-btn {
  display: inline-flex;
}
.pill-del-btn:hover {
  background: rgba(0, 0, 0, 0.25);
}
.pill-submitted { background: #dcfce7; color: #15803d; }
.pill-ignored { background: #f3f4f6; color: #6b7280; }
.pill-hist-sub { background: #fee2e2; color: #b91c1c; }
.pill-hist-ign { background: #fef3c7; color: #b45309; }
.head-actions {
  flex-shrink: 0;
}
.card-body-edit {
  padding: 6px 16px 16px;
  border-top: 1px solid #f1f3f4;
  background: #fcfcfd;
}
.card-body-edit label {
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-size: 12px;
  color: #5f6368;
  margin: 10px 0 4px;
  font-weight: 600;
}
.card-body-edit label.req::after {
  content: ' *';
  color: #d93025;
  margin-right: auto;
  margin-left: 3px;
}
.edit-grid-2 {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 12px;
}
.owner-shortcuts {
  display: inline-flex;
  gap: 6px;
  margin-left: auto;
}
.shortcut-btn {
  border: 1px solid #cbd5e1;
  background: #f8fafc;
  color: #1d4ed8;
  border-radius: 4px;
  padding: 1px 6px;
  font-size: 11px;
  cursor: pointer;
}
.shortcut-btn:hover {
  background: #e0e7ff;
}
.mono-textarea {
  font-family: Consolas, Monaco, monospace;
  font-size: 12px;
}
.extra-label-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-top: 10px;
  margin-bottom: 4px;
}
.extra-actions {
  display: flex;
  align-items: center;
  gap: 6px;
}
.evidence-box {
  margin-top: 12px;
  border: 1px solid #dadce0;
  border-radius: 8px;
  background: #f8f9fa;
}
.evidence-box summary {
  cursor: pointer;
  padding: 9px 12px;
  font-weight: 600;
  font-size: 13px;
  color: #1a73e8;
}
.evidence-content {
  padding: 0 12px 12px;
  font-size: 12px;
}
.evidence-grid {
  display: grid;
  grid-template-columns: 90px 1fr;
  gap: 4px 10px;
  margin-bottom: 10px;
  color: #374151;
}
.evidence-grid span:nth-child(odd) {
  font-weight: 600;
  color: #6b7280;
}
.evidence-actions {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
  margin-bottom: 8px;
}
.code-pre {
  background: #263238;
  color: #eceff1;
  padding: 10px 12px;
  border-radius: 6px;
  white-space: pre-wrap;
  word-break: break-word;
  max-height: 260px;
  overflow: auto;
  font-size: 12px;
  margin: 4px 0 8px;
}
</style>
