<template>
    <div>
        <div class="top-layout">
            <div class="query-panel">
                <div class="form-row">
                    <label>环境</label>
                    <div class="form-check form-check-inline">
                        <input class="form-check-input" type="radio" id="env-test" value="test" v-model="env">
                        <label class="form-check-label" for="env-test">测试</label>
                    </div>
                    <div class="form-check form-check-inline">
                        <input class="form-check-input" type="radio" id="env-pre" value="pre" v-model="env">
                        <label class="form-check-label" for="env-pre">预发布</label>
                    </div>
                    <div class="form-check form-check-inline">
                        <input class="form-check-input" type="radio" id="env-prod" value="prod" v-model="env">
                        <label class="form-check-label" for="env-prod">生产</label>
                    </div>
                </div>

                <div class="form-row">
                    <label>用户名</label>
                    <input class="form-control form-control-sm" style="width: 320px" v-model="username"
                           placeholder="输入目标账号" autocomplete="off" @keyup.enter="run">
                    <button class="btn-action-green btn-action-sm" style="margin-left: 15px" :disabled="busy" @click="run">
                        {{ loading ? '查询中...' : '查询' }}
                    </button>
                </div>

                <div class="account-row" v-for="group in accountGroups" :key="group.env">
                    <span class="group-label">{{ group.label }}</span>
                    <span v-for="acc in group.accounts" :key="acc" class="account-item"
                          :class="{'item-active': env === group.env && username === acc}"
                          @click="quickQuery(group.env, acc)">{{ acc }}</span>
                </div>
            </div>

            <div class="curl-panel">
                <div class="curl-panel-header">
                    <span class="curl-panel-title">Token API cURL</span>
                </div>
                <div class="curl-btn-list">
                    <div v-for="item in curlItems" :key="item.key" class="curl-btn-wrap">
                        <button type="button" class="curl-btn"
                                :class="{'curl-btn-copied': copiedKey === item.key}"
                                @click="copyCurl(item)">
                            <span class="curl-btn-main">{{ copiedKey === item.key ? '✓ 已复制' : item.label }}</span>
                            <span class="curl-btn-sub">{{ item.path }}</span>
                        </button>
                        <div class="curl-popover">
                            <div class="curl-popover-head">{{ item.desc }}</div>
                            <div class="curl-popover-section">
                                <div class="curl-popover-label">请求 cURL</div>
                                <pre class="curl-popover-code">{{ item.curl }}</pre>
                            </div>
                            <div class="curl-popover-section">
                                <div class="curl-popover-label">返参示例</div>
                                <pre class="curl-popover-code curl-popover-resp">{{ item.responseExample }}</pre>
                            </div>
                        </div>
                    </div>
                </div>
            </div>
        </div>

        <div class="result-box" v-if="matchesQuery && (campuses.length || rows.length)">
            <div class="result-line" v-if="campuses.length">
                <label for="user-info-campus" class="result-label">校区</label>
                <select id="user-info-campus" class="form-select form-select-sm w-auto mw-100"
                        :value="selected" :disabled="busy || !contextId" @change="switchCampus($event.target.value)">
                    <option disabled value="">请选择校区</option>
                    <option v-for="campus in campuses" :key="campus.key" :value="campus.key">
                        {{ campus.serverId }}_{{ campus.instCode || campus.instId }}（{{ campus.courseName || '未命名' }}）{{ campus.main ? ' · 主校区' : '' }}
                    </option>
                </select>
            </div>
            <div class="result-line" v-if="credential">
                <span class="result-label">{{ credential.label }}</span>
                <span class="result-value" title="点击复制" @click="copy(credential.value)">{{ credential.value }}</span>
            </div>
            <template v-if="selectedCampus">
                <div class="result-line">
                    <span class="result-label">env</span>
                    <span class="result-value" title="点击复制" @click="copy(selectedCampus.env || '')">{{ selectedCampus.env || '—' }}</span>
                </div>
                <div class="result-line">
                    <span class="result-label">serverId</span>
                    <span class="result-value" title="点击复制" @click="copy(selectedCampus.serverId)">{{ selectedCampus.serverId }}</span>
                </div>
                <div class="result-line">
                    <span class="result-label">instCode</span>
                    <span class="result-value" title="点击复制" @click="copy(selectedCampus.instCode || '')">{{ selectedCampus.instCode || '—' }}</span>
                </div>
                <div class="result-line">
                    <span class="result-label">instId</span>
                    <span class="result-value" title="点击复制" @click="copy(selectedCampus.instId)">{{ selectedCampus.instId }}</span>
                </div>
            </template>
            <p v-for="warning in warnings" :key="warning" class="text-warning-emphasis small">{{ warning }}</p>
            <p v-if="switching" role="status" class="text-muted mb-0">正在获取所选校区的 Token…</p>
            <div v-for="row in rows" :key="row.label" class="result-block">
                <div class="result-line">
                    <span class="result-label">{{ row.label }} Token</span>
                    <span v-if="row.error" class="result-value text-danger">{{ row.error }}</span>
                    <div v-else class="result-stack">
                        <div class="result-line">
                            <span class="result-value" title="点击复制" @click="copy(row.userId)">{{ row.userId }}</span>
                        </div>
                        <div class="result-line">
                            <span class="result-value" title="点击复制" @click="copy(row.token)">{{ row.token }}</span>
                        </div>
                    </div>
                </div>
            </div>
        </div>
    </div>
</template>

<script>
    import api from '../../api'
    export default {
        name: 'UserInfoTool',
        data(){
            return{
                env: 'test',
                username: '',
                rows: [],
                warnings: [],
                loading: false,
                switching: false,
                queried: null,
                contextId: '',
                campuses: [],
                selected: '',
                credential: null,
                copiedKey: '',
                copyTimer: null,
                accountGroups: [
                    {env: 'test', label: '测试', accounts: ['adminexam', 'admincontent', 'adminzhihui', 'adminvswrr', 'adminttss', 'adminqavslw']},
                    {env: 'pre', label: '预发布', accounts: ['adminexam', 'admincontent', 'adminzhihui', 'adminxswrr']},
                    {env: 'prod', label: '生产', accounts: ['adminexam', 'admincontent', 'adminzhihui', 'adminvswrr', 'adminfmf', 'adminlsllw']},
                ],
            }
        },
        mounted(){
            // 结果区较长，滚动时冻结顶部菜单；TopMenu 由父级 ToolsView 渲染，这里通过类名控制
            this.topMenu = document.querySelector('.navbar');
            if (this.topMenu) {
                this.topMenu.classList.add('user-info-sticky-menu');
            }
        },
        beforeDestroy(){
            // 切到其他工具时解除冻结，避免影响其他页面
            if (this.topMenu) {
                this.topMenu.classList.remove('user-info-sticky-menu');
            }
            if (this.copyTimer) {
                clearTimeout(this.copyTimer);
            }
        },
        computed: {
            busy(){
                return this.loading || this.switching;
            },
            matchesQuery(){
                return this.queried && this.queried.username === this.username.trim() && this.queried.env === this.env;
            },
            selectedCampus(){
                return this.campuses.find(campus => campus.key === this.selected);
            },
            curlItems(){
                const origin = (typeof window !== 'undefined' && window.location && window.location.origin)
                    ? window.location.origin
                    : 'http://172.16.0.6:8000';
                const envMap = {
                    test: {domain: 'devapi1.lingshi.com', env: 'vs2', samples: ['adminvswrr', 'adminfmf']},
                    pre: {domain: 'preapi1.lingshi.com', env: 'xs', samples: ['adminxswrr', 'adminexam']},
                    prod: {domain: 'api1.lingshi.com', env: 'ws', samples: ['adminlsllw', 'admincontent']},
                };
                const cfg = envMap[this.env] || envMap.test;
                const envSeg = (this.matchesQuery && this.selectedCampus && this.selectedCampus.env)
                    ? this.selectedCampus.env
                    : cfg.env;
                const inputUser = this.username.trim();
                const user = inputUser || cfg.samples[0];
                const batchUsers = inputUser
                    ? [inputUser, ...cfg.samples].filter((v, idx, arr) => arr.indexOf(v) === idx).slice(0, 2)
                    : cfg.samples;

                const build = (path, payload) =>
                    `curl -X POST "${origin}${path}" -H "Content-Type: application/json" -d '${JSON.stringify(payload)}'`;
                const sampleSid = this.env === 'pre' ? '1001' : (this.env === 'prod' ? '1' : '1201');
                const sampleUid = '728355';
                const sampleTeacherUid = '728356';
                const sampleStudentUid = '728357';
                const sampleOssToken = `${sampleUid}:xxx_oss_token:${sampleSid}v`;
                const sampleAppToken = `${sampleUid}:xxx_principal_token:${sampleSid}v`;
                const sampleAppRoles = {
                    principal: {
                        label: '校长',
                        role: 'groupAdmin',
                        user_id: sampleUid,
                        server_id: sampleSid,
                        token: sampleAppToken,
                    },
                    teacher: {
                        label: '老师',
                        role: 'groupTeacher',
                        user_id: sampleTeacherUid,
                        server_id: sampleSid,
                        token: `${sampleTeacherUid}:xxx_teacher_token:${sampleSid}v`,
                    },
                    student: {
                        label: '学生',
                        role: 'groupMember',
                        user_id: sampleStudentUid,
                        server_id: sampleSid,
                        token: `${sampleStudentUid}:xxx_student_token:${sampleSid}v`,
                    },
                };
                const batchTokens = {};
                batchUsers.forEach(u => {
                    batchTokens[u] = {
                        username: u,
                        is_trustee: false,
                        oss_token: sampleOssToken,
                        oss_user_id: sampleUid,
                        oss_server_id: sampleSid,
                        app_token: sampleAppToken,
                        app_user_id: sampleUid,
                        app_server_id: sampleSid,
                        app_roles: sampleAppRoles,
                        oss_from_cache: false,
                        app_from_cache: false,
                        errors: {},
                        note: '',
                    };
                });

                return [
                    {
                        key: 'single',
                        label: '复制单账号单端 cURL',
                        desc: '单账号 × 指定单端（system: oss / app）',
                        path: '/api/token/user/',
                        curl: build('/api/token/user/', {
                            username: user,
                            system: 'oss',
                            domain: cfg.domain,
                            env: envSeg,
                        }),
                        responseExample: JSON.stringify({
                            code: 0,
                            message: '获取成功',
                            data: {
                                ok: true,
                                username: user,
                                systems: ['oss'],
                                is_trustee: false,
                                domain: cfg.domain,
                                env: envSeg,
                                token: sampleOssToken,
                                user_id: sampleUid,
                                server_id: sampleSid,
                                oss_token: sampleOssToken,
                                oss_user_id: sampleUid,
                                oss_server_id: sampleSid,
                                app_token: '',
                                app_user_id: '',
                                app_server_id: '',
                                app_roles: {},
                                from_cache: false,
                                note: '',
                                errors: {},
                                error: '',
                            },
                        }, null, 2),
                    },
                    {
                        key: 'user',
                        label: '复制单账号全端 cURL',
                        desc: '单账号 × 全端（OSS + App 校长/老师/学生三角色）',
                        path: '/api/token/user/',
                        curl: build('/api/token/user/', {
                            username: user,
                            systems: ['oss', 'app'],
                            domain: cfg.domain,
                            env: envSeg,
                        }),
                        responseExample: JSON.stringify({
                            code: 0,
                            message: '获取成功',
                            data: {
                                ok: true,
                                username: user,
                                systems: ['oss', 'app'],
                                is_trustee: false,
                                domain: cfg.domain,
                                env: envSeg,
                                token: sampleOssToken,
                                user_id: sampleUid,
                                server_id: sampleSid,
                                oss_token: sampleOssToken,
                                oss_user_id: sampleUid,
                                oss_server_id: sampleSid,
                                app_token: sampleAppToken,
                                app_user_id: sampleUid,
                                app_server_id: sampleSid,
                                app_roles: sampleAppRoles,
                                from_cache: false,
                                note: '',
                                errors: {},
                                error: '',
                            },
                        }, null, 2),
                    },
                    {
                        key: 'batch',
                        label: '复制多账号批量 cURL',
                        desc: '多账号 × 批量获取（含三角色，也支持 use_env_roles: true）',
                        path: '/api/token/batch/',
                        curl: build('/api/token/batch/', {
                            usernames: batchUsers,
                            systems: ['oss', 'app'],
                            domain: cfg.domain,
                            env: envSeg,
                        }),
                        responseExample: JSON.stringify({
                            code: 0,
                            message: '获取成功',
                            data: {
                                ok: true,
                                domain: cfg.domain,
                                env: envSeg,
                                systems: ['oss', 'app'],
                                tokens: batchTokens,
                                role_map: {},
                                error: '',
                            },
                        }, null, 2),
                    },
                ];
            }
        },
        methods:{
            quickQuery(env, username){
                if (this.busy) {
                    return;
                }
                this.env = env;
                this.username = username;
                this.run();
            },
            request(params){
                return api.post('/run_tool/', {tool_key: 'user_info', params}, {
                    timeout: 120000,
                    xsrfCookieName: 'csrftoken',
                    xsrfHeaderName: 'X-CSRFToken'
                });
            },
            applyResult(data){
                this.rows = data.rows || [];
                this.warnings = data.warnings || [];
                this.campuses = data.campuses || [];
                this.selected = data.selected || '';
                this.contextId = data.context_id || '';
                // 切校区时后端不回传密码，沿用首次查询结果
                if (data.credential) {
                    this.credential = data.credential;
                }
            },
            run(){
                if (this.busy) {
                    return;
                }
                const username = this.username.trim();
                if (!username) {
                    alert('请输入目标账号');
                    return;
                }
                this.loading = true;
                this.applyResult({});
                this.credential = null;
                this.queried = {username, env: this.env};
                // 密码由后端按固定密码 → 临时密码顺序取，取完回显到结果区
                this.request({...this.queried}).then(({data: {data}})=>this.applyResult(data)).catch(()=>{}).finally(()=>{
                    this.loading = false;
                });
            },
            switchCampus(campus){
                if (!this.matchesQuery || !this.contextId || this.busy || !campus || campus === this.selected) {
                    return;
                }
                this.selected = campus;
                this.switching = true;
                this.rows = [];
                this.request({...this.queried, action: 'switch', campus, context_id: this.contextId})
                    .then(({data: {data}})=>this.applyResult(data)).catch(()=>{
                        this.selected = '';
                    }).finally(()=>{
                        this.switching = false;
                    });
            },
            copy(value){
                const el = document.createElement('textarea');
                el.value = value;
                document.body.appendChild(el);
                el.select();
                document.execCommand('copy');
                document.body.removeChild(el);
            },
            copyCurl(item){
                this.copy(item.curl);
                this.copiedKey = item.key;
                if (this.copyTimer) {
                    clearTimeout(this.copyTimer);
                }
                this.copyTimer = setTimeout(() => {
                    this.copiedKey = '';
                }, 1800);
            }
        }
    }
</script>

<style>
    /* 冻结顶部菜单：非 scoped 才能作用到父级 TopMenu 的 nav，吸顶时需自带背景色 */
    .navbar.user-info-sticky-menu{
        position: sticky;
        top: 0;
        z-index: 1030;
        background-color: #f8f8f8;
    }
</style>

<style scoped>
    .top-layout{
        display: flex;
        align-items: flex-start;
        justify-content: space-between;
        gap: 24px;
        flex-wrap: wrap;
    }
    .query-panel{
        flex: 1;
        min-width: 360px;
    }
    .curl-panel{
        width: 240px;
        flex-shrink: 0;
        padding: 12px 14px;
        background-color: #f8fafc;
        border: 1px solid #e5e7eb;
        border-radius: 8px;
        text-align: left;
    }
    .curl-panel-header{
        display: flex;
        align-items: baseline;
        justify-content: space-between;
        margin-bottom: 10px;
    }
    .curl-panel-title{
        font-size: 13px;
        font-weight: 600;
        color: #1f2937;
    }
    .curl-btn-list{
        display: flex;
        flex-direction: column;
        gap: 8px;
    }
    .curl-btn-wrap{
        position: relative;
    }
    .curl-btn{
        width: 100%;
        display: flex;
        flex-direction: column;
        align-items: flex-start;
        padding: 7px 10px;
        background-color: #fff;
        border: 1px solid #d1d5db;
        border-radius: 6px;
        cursor: pointer;
        text-align: left;
        transition: border-color 0.15s ease, background-color 0.15s ease, box-shadow 0.15s ease;
    }
    .curl-btn:hover{
        border-color: #0d6efd;
        background-color: #f0f7ff;
        box-shadow: 0 2px 6px rgba(13, 110, 253, 0.08);
    }
    .curl-btn.curl-btn-copied{
        border-color: #16a34a;
        background-color: #f0fdf4;
    }
    .curl-btn-main{
        font-size: 13px;
        font-weight: 500;
        color: #1f2937;
        line-height: 1.3;
    }
    .curl-btn.curl-btn-copied .curl-btn-main{
        color: #15803d;
    }
    .curl-btn-sub{
        font-size: 11px;
        color: #6b7280;
        font-family: Consolas, Monaco, monospace;
        margin-top: 2px;
    }
    .curl-popover{
        display: none;
        position: absolute;
        right: calc(100% + 10px);
        top: 0;
        width: 520px;
        max-width: 62vw;
        padding: 12px 14px;
        background-color: #fff;
        color: #1f2937;
        border: 1px solid #e5e7eb;
        border-radius: 8px;
        box-shadow: 0 10px 28px rgba(15, 23, 42, 0.14);
        z-index: 1050;
        text-align: left;
    }
    /* 在按钮和气泡之间留透明桥接区，鼠标移入气泡不会瞬间消失 */
    .curl-popover::after{
        content: '';
        position: absolute;
        top: 0;
        bottom: 0;
        right: -12px;
        width: 12px;
    }
    .curl-btn-wrap:hover .curl-popover{
        display: block;
    }
    .curl-popover-head{
        margin-bottom: 8px;
        font-size: 13px;
        font-weight: 600;
        color: #111827;
    }
    .curl-popover-section + .curl-popover-section{
        margin-top: 10px;
    }
    .curl-popover-label{
        margin-bottom: 4px;
        font-size: 12px;
        font-weight: 500;
        color: #6b7280;
    }
    .curl-popover-code{
        margin: 0;
        padding: 8px 10px;
        background-color: #f8fafc;
        border: 1px solid #e5e7eb;
        border-radius: 5px;
        font-size: 12px;
        line-height: 1.5;
        color: #1e293b;
        font-family: Consolas, Monaco, 'Courier New', monospace;
        white-space: pre-wrap;
        word-break: break-all;
        user-select: text;
    }
    .curl-popover-resp{
        max-height: 260px;
        overflow-y: auto;
        white-space: pre;
        word-break: normal;
        overflow-x: auto;
    }
    .form-row{
        display: flex;
        align-items: center;
        margin-bottom: 15px;
    }
    .form-row label{
        width: 60px;
        font-size: 14px;
        flex-shrink: 0;
    }
    /* 环境单选框的文字标签不受 60px 宽度约束 */
    .form-row .form-check-label{
        width: auto;
    }
    .result-box{
        margin-top: 25px;
        padding: 15px;
        background-color: #f8f9fa;
        border-radius: 4px;
    }
    /* 常用账号：按环境分行展示在输入框下方，行首 label 与表单 label 对齐 */
    .account-row{
        display: flex;
        align-items: center;
        flex-wrap: wrap;
        margin-bottom: 8px;
        font-size: 14px;
    }
    .group-label{
        width: 60px;
        flex-shrink: 0;
        font-size: 13px;
        color: #888;
    }
    /* 账号标签：圆角小徽章，点击即查询 */
    .account-item{
        display: inline-block;
        padding: 2px 10px;
        margin: 0 6px 6px 0;
        background-color: #fff;
        border: 1px solid #ddd;
        border-radius: 12px;
        font-size: 13px;
        cursor: pointer;
    }
    .account-item:hover{
        border-color: #0d6efd;
        color: #0d6efd;
    }
    /* 当前查询中的账号高亮 */
    .account-item.item-active{
        border-color: #0d6efd;
        color: #0d6efd;
        background-color: #e7f1ff;
    }
    .result-line{
        display: flex;
        align-items: flex-start;
        margin-bottom: 10px;
        font-size: 14px;
    }
    .result-line:last-child{
        margin-bottom: 0;
    }
    .result-label{
        width: 130px;
        color: #888;
        flex-shrink: 0;
        line-height: 26px;
    }
    /* 角色内的子项：userId、Token 各占一行 */
    .result-sub-label{
        width: 60px;
        color: #888;
        flex-shrink: 0;
        line-height: 26px;
        font-size: 13px;
    }
    /* token / id 较长，允许换行完整展示；点击即复制 */
    .result-value{
        font-weight: bold;
        word-break: break-all;
        line-height: 26px;
        min-width: 0;
        cursor: pointer;
    }
    .result-value:hover{
        color: #0d6efd;
        text-decoration: underline;
    }
    .result-stack{
        flex: 1;
        min-width: 0;
    }
    .result-stack .result-line:last-child{
        margin-bottom: 0;
    }
    /* 每个角色之间用细虚线分隔 */
    .result-block + .result-block{
        margin-top: 12px;
        padding-top: 12px;
        border-top: 1px dashed #dee2e6;
    }
</style>
