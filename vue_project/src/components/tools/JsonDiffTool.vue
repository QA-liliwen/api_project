<template>
    <div class="text-start">
        <div class="d-flex align-items-center justify-content-between mb-3">
            <span class="text-muted small">对比两段合法 JSON 的新增、删除与修改差异</span>
            <button class="btn-action-green btn-action-sm" :disabled="loading" @click="run">
                {{ loading ? '对比中...' : '开始比对' }}
            </button>
        </div>

        <div class="row g-3 mb-3">
            <div class="col-md-6">
                <label style="font-size: 14px; display: block; margin-bottom: 6px">旧 JSON</label>
                <textarea
                    class="form-control font-monospace"
                    rows="10"
                    style="font-size: 13px"
                    v-model="old_json"
                    placeholder='{"a": 1, "b": 2}'
                ></textarea>
            </div>
            <div class="col-md-6">
                <label style="font-size: 14px; display: block; margin-bottom: 6px">新 JSON</label>
                <textarea
                    class="form-control font-monospace"
                    rows="10"
                    style="font-size: 13px"
                    v-model="new_json"
                    placeholder='{"a": 1, "b": 3, "c": 4}'
                ></textarea>
            </div>
        </div>

        <div>
            <div class="result-title">
                <label style="font-size: 14px">
                    差异结果<span v-if="count !== null" style="color: #888">（{{ count === 0 ? '完全一致' : '共 ' + count + ' 处差异' }}）</span>
                </label>
                <button class="btn btn-outline-secondary btn-sm" style="margin-left: 10px" :disabled="!result" @click="copy">复制</button>
            </div>
            <textarea class="form-control font-monospace" rows="10" style="font-size: 13px" readonly :value="result"></textarea>
        </div>
    </div>
</template>

<script>
import api from '../../api'

export default {
    data() {
        return {
            old_json: '',
            new_json: '',
            result: '',
            count: null,
            loading: false,
        }
    },
    methods: {
        run() {
            if (!this.old_json.trim() || !this.new_json.trim()) {
                alert('请分别输入旧 JSON 和新 JSON')
                return
            }
            this.loading = true
            api.post('/run_tool/', {
                tool_key: 'json_diff',
                params: { old_json: this.old_json, new_json: this.new_json }
            }).then(res => {
                this.result = res.data.data.result
                this.count = res.data.data.count
            }).catch(() => {
                this.result = ''
                this.count = null
            }).finally(() => {
                this.loading = false
            })
        },
        copy() {
            if (!this.result) return
            if (this.$copyText) {
                this.$copyText(this.result)
            } else if (navigator.clipboard) {
                navigator.clipboard.writeText(this.result)
            }
        }
    }
}
</script>

<style scoped>
.result-title {
    display: flex;
    align-items: center;
    margin-bottom: 6px;
}
</style>
