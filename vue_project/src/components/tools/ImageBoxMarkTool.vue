<template>
    <div class="image-mark-wrap">
        <div class="mark-grid">
            <div class="mark-card">
                <h2 class="mark-card-title">上传图片和输入坐标</h2>

                <div
                    v-show="!previewSrc"
                    class="upload-area"
                    :class="{ 'is-dragover': isDragover }"
                    @click="triggerUpload"
                    @dragover.prevent="isDragover = true"
                    @dragleave="isDragover = false"
                    @drop.prevent="onDrop"
                >
                    <div class="upload-icon">📁</div>
                    <div class="upload-text">点击或拖拽上传图片</div>
                    <input
                        ref="fileInput"
                        type="file"
                        accept="image/*"
                        style="display: none"
                        @change="onFileChange"
                    >
                </div>

                <div v-if="previewSrc" class="preview-wrap">
                    <img class="preview-img" :src="previewSrc" alt="预览">
                    <button type="button" class="btn-reupload" @click="triggerUpload">更换图片</button>
                    <input
                        ref="reuploadInput"
                        type="file"
                        accept="image/*"
                        style="display: none"
                        @change="onFileChange"
                    >
                </div>

                <div class="url-row">
                    <input
                        type="text"
                        v-model="urlInput"
                        placeholder="或粘贴图片 URL（http/https/data 均可）"
                        @keydown.enter.prevent="loadImageFromUrl"
                    >
                    <button class="btn-inline" type="button" @click="loadImageFromUrl">加载</button>
                </div>

                <div class="form-group">
                    <label for="mark-coordinates">红框坐标</label>
                    <div class="hint">
                        每 8 个数字组成一个框（左上x,左上y,右上x,右上y,右下x,右下y,左下x,左下y），可用逗号或换行分隔；支持一行写法，也支持多行数组，多个框依次排列。<br>
                        例如：[100,50,120,50,120,70,100,70]
                    </div>
                    <textarea id="mark-coordinates" rows="4" v-model="coordinates"></textarea>
                </div>

                <button type="button" class="mark-btn" :disabled="!currentImage" @click="handleMark">标注红框</button>
                <div v-if="statusMsg" class="mark-status" :class="statusType">{{ statusMsg }}</div>
            </div>

            <div class="mark-card">
                <h2 class="mark-card-title">标注结果</h2>

                <div class="points-display">
                    <template v-if="boxes.length">
                        <template v-for="(pts, idx) in boxes">
                            <div class="point-item" :key="'tl-' + idx">
                                <span class="point-label">{{ boxes.length > 1 ? '框' + (idx + 1) + ' - ' : '' }}左上:</span>
                                ({{ pts[0].x }}, {{ pts[0].y }})
                            </div>
                            <div class="point-item" :key="'tr-' + idx">
                                <span class="point-label">{{ boxes.length > 1 ? '框' + (idx + 1) + ' - ' : '' }}右上:</span>
                                ({{ pts[1].x }}, {{ pts[1].y }})
                            </div>
                            <div class="point-item" :key="'br-' + idx">
                                <span class="point-label">{{ boxes.length > 1 ? '框' + (idx + 1) + ' - ' : '' }}右下:</span>
                                ({{ pts[2].x }}, {{ pts[2].y }})
                            </div>
                            <div class="point-item" :key="'bl-' + idx">
                                <span class="point-label">{{ boxes.length > 1 ? '框' + (idx + 1) + ' - ' : '' }}左下:</span>
                                ({{ pts[3].x }}, {{ pts[3].y }})
                            </div>
                        </template>
                    </template>
                    <template v-else>
                        <div class="point-item"><span class="point-label">框1 - 左上:</span> (0, 0)</div>
                        <div class="point-item"><span class="point-label">框1 - 右上:</span> (0, 0)</div>
                        <div class="point-item"><span class="point-label">框1 - 右下:</span> (0, 0)</div>
                        <div class="point-item"><span class="point-label">框1 - 左下:</span> (0, 0)</div>
                    </template>
                </div>

                <div class="result-area">
                    <img v-if="resultSrc" class="result-img" :src="resultSrc" alt="标注结果">
                    <div v-if="resultInfo" class="result-info">{{ resultInfo }}</div>
                    <a v-if="resultSrc" :href="resultSrc" :download="downloadName" class="download-link">
                        <button type="button" class="mark-btn btn-download">下载标注后的图片</button>
                    </a>
                </div>
            </div>
        </div>

        <canvas ref="outCanvas" style="display: none"></canvas>
    </div>
</template>

<script>
export default {
    name: 'ImageBoxMarkTool',
    data() {
        return {
            currentImage: null,
            previewSrc: '',
            urlInput: '',
            coordinates: '[100,50,120,50,120,70,100,70]',
            boxes: [],
            resultSrc: '',
            downloadName: 'marked.png',
            resultInfo: '',
            statusMsg: '',
            statusType: '',
            statusTimer: null,
            isDragover: false,
        }
    },
    beforeDestroy() {
        if (this.statusTimer) {
            clearTimeout(this.statusTimer)
        }
        if (this.resultSrc) {
            URL.revokeObjectURL(this.resultSrc)
        }
    },
    methods: {
        triggerUpload() {
            const input = this.previewSrc ? this.$refs.reuploadInput : this.$refs.fileInput
            if (input) {
                input.value = ''
                input.click()
            }
        },
        onFileChange(e) {
            const file = e.target.files && e.target.files[0]
            if (file) {
                this.loadImageFile(file)
            }
        },
        onDrop(e) {
            this.isDragover = false
            const file = e.dataTransfer.files && e.dataTransfer.files[0]
            if (file && file.type.startsWith('image/')) {
                this.loadImageFile(file)
            }
        },
        setImage(img, src) {
            if (this.resultSrc) {
                URL.revokeObjectURL(this.resultSrc)
            }
            this.currentImage = img
            this.previewSrc = src
            this.resultSrc = ''
            this.resultInfo = ''
            this.showStatus(`图片已加载: ${img.width} x ${img.height} px`, 'success')
        },
        loadImageFile(file) {
            const reader = new FileReader()
            reader.onload = (e) => {
                const img = new Image()
                img.onload = () => this.setImage(img, e.target.result)
                img.src = e.target.result
            }
            reader.readAsDataURL(file)
        },
        loadImageFromUrl() {
            const url = this.urlInput.trim()
            if (!url) {
                this.showStatus('请输入图片 URL', 'error')
                return
            }
            this.showStatus('正在加载图片...', 'loading')
            const img = new Image()
            img.crossOrigin = 'anonymous'
            img.onload = () => this.setImage(img, url)
            img.onerror = () => {
                this.showStatus('图片加载失败：URL 不可访问，或图片服务器未允许跨域访问（CORS）。可下载图片后本地上传。', 'error')
            }
            img.src = url
        },
        showStatus(msg, type) {
            this.statusMsg = msg
            this.statusType = type
            if (this.statusTimer) {
                clearTimeout(this.statusTimer)
            }
            this.statusTimer = setTimeout(() => {
                this.statusMsg = ''
                this.statusType = ''
            }, 3000)
        },
        parseCoordinates(text) {
            const cleaned = (text || '').trim()
            if (cleaned === '') return []

            const invalidChars = cleaned.match(/[^0-9\s,;，；、\[\]【】+\-.]/g)
            if (invalidChars) {
                throw new Error('坐标中包含无法识别的字符: ' + [...new Set(invalidChars)].join(' '))
            }

            const numbers = cleaned.match(/[+-]?\d+(?:\.\d+)?/g) || []
            if (numbers.length === 0) return []
            if (numbers.length % 8 !== 0) {
                throw new Error(`数字个数需要是 8 的倍数（每个框 8 个数字），当前共有 ${numbers.length} 个`)
            }

            const boxes = []
            for (let i = 0; i < numbers.length; i += 8) {
                const n = numbers.slice(i, i + 8).map(Number)
                boxes.push([
                    { x: n[0], y: n[1] },
                    { x: n[2], y: n[3] },
                    { x: n[4], y: n[5] },
                    { x: n[6], y: n[7] },
                ])
            }
            return boxes
        },
        drawFrames(img, boxes) {
            const canvas = this.$refs.outCanvas
            canvas.width = img.width
            canvas.height = img.height
            const ctx = canvas.getContext('2d')

            ctx.drawImage(img, 0, 0)

            boxes.forEach((pts) => {
                ctx.beginPath()
                ctx.moveTo(pts[0].x, pts[0].y)
                ctx.lineTo(pts[1].x, pts[1].y)
                ctx.lineTo(pts[2].x, pts[2].y)
                ctx.lineTo(pts[3].x, pts[3].y)
                ctx.closePath()

                ctx.fillStyle = 'rgba(220, 38, 38, 0.08)'
                ctx.fill()

                ctx.strokeStyle = '#dc2626'
                ctx.lineWidth = 3
                ctx.lineJoin = 'round'
                ctx.stroke()
            })

            try {
                canvas.toBlob((blob) => {
                    if (!blob) {
                        this.showStatus('导出失败，请重试', 'error')
                        return
                    }
                    if (this.resultSrc) {
                        URL.revokeObjectURL(this.resultSrc)
                    }
                    this.resultSrc = URL.createObjectURL(blob)
                    this.downloadName = `marked_${img.width}x${img.height}.png`
                    this.resultInfo = `原图尺寸: ${img.width} x ${img.height} px | 标注了 ${boxes.length} 个红框`
                    this.showStatus('标注完成！', 'success')
                }, 'image/png', 1.0)
            } catch (err) {
                this.showStatus('导出失败：图片服务器未允许跨域访问（CORS），无法生成标注图。请下载图片后本地上传。', 'error')
            }
        },
        handleMark() {
            if (!this.currentImage) return
            try {
                const boxes = this.parseCoordinates(this.coordinates)
                if (boxes.length === 0) {
                    throw new Error('请至少输入一组坐标')
                }
                this.boxes = boxes
                this.drawFrames(this.currentImage, boxes)
            } catch (err) {
                this.showStatus('错误: ' + err.message, 'error')
            }
        },
    },
}
</script>

<style scoped>
.image-mark-wrap {
    text-align: left;
    color: #111827;
}

.mark-grid {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 20px;
}

@media (max-width: 900px) {
    .mark-grid {
        grid-template-columns: 1fr;
    }
}

.mark-card {
    background: #ffffff;
    border: 1px solid #e5e7eb;
    border-radius: 10px;
    padding: 18px 20px;
}

.mark-card-title {
    font-size: 16px;
    font-weight: 600;
    margin: 0 0 14px;
    padding-bottom: 8px;
    border-bottom: 1px solid #e5e7eb;
}

.upload-area {
    border: 2px dashed #e5e7eb;
    border-radius: 8px;
    padding: 28px 16px;
    text-align: center;
    cursor: pointer;
    transition: all 0.2s;
    margin-bottom: 14px;
}

.upload-area:hover,
.upload-area.is-dragover {
    border-color: #4f46e5;
    background: #f5f3ff;
}

.upload-icon {
    font-size: 28px;
    margin-bottom: 6px;
}

.upload-text {
    color: #6b7280;
    font-size: 14px;
}

.preview-wrap {
    margin-bottom: 14px;
    text-align: center;
}

.preview-img {
    max-width: 100%;
    max-height: 280px;
    display: block;
    margin: 0 auto 8px;
    border-radius: 4px;
    border: 1px solid #e5e7eb;
}

.btn-reupload {
    padding: 4px 12px;
    font-size: 12px;
    color: #4f46e5;
    background: #eef2ff;
    border: 1px solid #c7d2fe;
    border-radius: 5px;
    cursor: pointer;
}

.btn-reupload:hover {
    background: #e0e7ff;
}

.url-row {
    display: flex;
    gap: 8px;
    margin-bottom: 14px;
}

.url-row input {
    flex: 1;
    min-width: 0;
    padding: 8px 10px;
    border: 1px solid #e5e7eb;
    border-radius: 6px;
    font-size: 14px;
}

.url-row input:focus {
    outline: none;
    border-color: #4f46e5;
    box-shadow: 0 0 0 3px rgba(79, 70, 229, 0.1);
}

.btn-inline {
    padding: 0 18px;
    background: #4f46e5;
    color: #fff;
    border: none;
    border-radius: 6px;
    font-size: 14px;
    font-weight: 500;
    cursor: pointer;
    white-space: nowrap;
    transition: background 0.2s;
}

.btn-inline:hover {
    background: #4338ca;
}

.form-group {
    margin-bottom: 14px;
}

.form-group label {
    display: block;
    font-weight: 500;
    font-size: 14px;
    margin-bottom: 6px;
}

.hint {
    font-size: 13px;
    color: #6b7280;
    margin-bottom: 6px;
    line-height: 1.5;
}

.form-group textarea {
    width: 100%;
    padding: 10px;
    border: 1px solid #e5e7eb;
    border-radius: 6px;
    font-size: 14px;
    font-family: Consolas, Monaco, monospace;
    resize: vertical;
    min-height: 80px;
}

.form-group textarea:focus {
    outline: none;
    border-color: #4f46e5;
    box-shadow: 0 0 0 3px rgba(79, 70, 229, 0.1);
}

.mark-btn {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    padding: 10px 20px;
    background: #4f46e5;
    color: #fff;
    border: none;
    border-radius: 6px;
    font-size: 15px;
    font-weight: 500;
    cursor: pointer;
    width: 100%;
    transition: background 0.2s;
    margin-top: 8px;
}

.mark-btn:hover:not(:disabled) {
    background: #4338ca;
}

.mark-btn:disabled {
    opacity: 0.5;
    cursor: not-allowed;
}

.btn-download {
    background: #059669;
}

.btn-download:hover {
    background: #047857;
}

.download-link {
    display: block;
    text-decoration: none;
}

.points-display {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 8px;
    margin-bottom: 14px;
}

.point-item {
    background: #f3f4f6;
    padding: 8px 10px;
    border-radius: 6px;
    font-size: 13px;
}

.point-label {
    font-weight: 600;
    color: #4f46e5;
}

.result-area {
    margin-top: 12px;
    text-align: center;
}

.result-img {
    max-width: 100%;
    display: block;
    margin: 0 auto;
    border: 1px solid #e5e7eb;
    border-radius: 4px;
}

.result-info {
    margin-top: 8px;
    font-size: 13px;
    color: #6b7280;
}

.mark-status {
    margin-top: 10px;
    padding: 8px 10px;
    border-radius: 6px;
    font-size: 13px;
}

.mark-status.success {
    background: #d1fae5;
    color: #065f46;
}

.mark-status.loading {
    background: #e5e7eb;
    color: #374151;
}

.mark-status.error {
    background: #fee2e2;
    color: #991b1b;
}
</style>
