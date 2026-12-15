<template>
    <div>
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
            <button class="btn btn-primary btn-sm" style="margin-left: 15px" :disabled="busy" @click="run">
                {{ loading ? '查询中...' : '查询' }}
            </button>
        </div>
        
        <div class="account-row" v-for="group in accountGroups" :key="group.env">
            <span class="group-label">{{ group.label }}</span>
            <span v-for="acc in group.accounts" :key="acc" class="account-item"
                  :class="{'item-active': env === group.env && username === acc}"
                  @click="quickQuery(group.env, acc)">{{ acc }}</span>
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
                accountGroups: [
                    {env: 'test', label: '测试', accounts: ['adminexam', 'admincontent', 'adminzhihui', 'adminvswrr', 'adminfmf', 'adminttss']},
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
