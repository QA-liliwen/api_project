<template>
    <div class="text-start">
        <div class="form-row">
            <label>路径表达式</label>
            <input
                type="text"
                class="form-control form-control-sm font-monospace"
                style="max-width: 520px"
                v-model="expr"
                placeholder="例如：$.data[0].id、$.data[*].name 或 ./data/0/id"
            >
            <button
                class="btn-action-green btn-action-sm flex-shrink-0"
                style="margin-left: 12px; white-space: nowrap"
                :disabled="loading"
                @click="run"
            >
                {{ loading ? '提取中...' : '测试提取' }}
            </button>
        </div>

        <div style="margin-bottom: 15px">
            <label style="font-size: 14px; display: block; margin-bottom: 6px">原始响应 JSON</label>
            <textarea
                class="form-control font-monospace"
                rows="10"
                style="font-size: 13px"
                v-model="text"
                placeholder='例如：{"code": 0, "data": [{"id": 123, "name": "demo"}]}'
            ></textarea>
        </div>

        <div>
            <div class="result-title">
                <label style="font-size: 14px">提取结果</label>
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
            expr: '',
            text: '',
            result: '',
            loading: false,
        }
    },
    methods: {
        run() {
            if (!this.expr.trim()) {
                alert('请输入路径表达式')
                return
            }
            if (!this.text.trim()) {
                alert('请输入原始响应 JSON')
                return
            }
            this.loading = true
            api.post('/run_tool/', {
                tool_key: 'jsonpath_extract',
                params: { expr: this.expr, text: this.text }
            }).then(res => {
                this.result = res.data.data.result
            }).catch(() => {
                this.result = ''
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
.form-row {
    display: flex;
    align-items: center;
    margin-bottom: 15px;
}
.form-row label {
    width: 82px;
    font-size: 14px;
    flex-shrink: 0;
}
.result-title {
    display: flex;
    align-items: center;
    margin-bottom: 6px;
}
</style>
