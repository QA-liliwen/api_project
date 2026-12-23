<template>
    <div class="text-start">
        <div class="form-row">
            <label>正则表达式</label>
            <input
                type="text"
                class="form-control form-control-sm font-monospace"
                style="max-width: 520px"
                v-model="pattern"
                placeholder='例如："examId":\s*(\d+)'
            >
            <button
                class="btn-action-green btn-action-sm flex-shrink-0"
                style="margin-left: 12px; white-space: nowrap"
                :disabled="loading"
                @click="run"
            >
                {{ loading ? '匹配中...' : '测试匹配' }}
            </button>
        </div>

        <div style="margin-bottom: 15px">
            <label style="font-size: 14px; display: block; margin-bottom: 6px">原始文本</label>
            <textarea
                class="form-control font-monospace"
                rows="10"
                style="font-size: 13px"
                v-model="text"
                placeholder="粘贴接口返回原文或任意待匹配文本..."
            ></textarea>
        </div>

        <div>
            <div class="result-title">
                <label style="font-size: 14px">
                    匹配结果<span v-if="count !== null" style="color: #888">（共 {{ count }} 项）</span>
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
            pattern: '',
            text: '',
            result: '',
            count: null,
            loading: false,
        }
    },
    methods: {
        run() {
            if (!this.pattern.trim()) {
                alert('请输入正则表达式')
                return
            }
            if (!this.text.trim()) {
                alert('请输入原始文本')
                return
            }
            this.loading = true
            api.post('/run_tool/', {
                tool_key: 'regex_check',
                params: { pattern: this.pattern, text: this.text }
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
