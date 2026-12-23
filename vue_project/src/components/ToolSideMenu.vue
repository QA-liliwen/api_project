<template>
    <div class="list-group">
        <div v-for="group in groups" :key="group.category">
            <div class="group-title">{{ group.category }}</div>
            <a href="#" class="list-group-item list-group-item-action"
               v-for="tool in group.tools" :key="tool.tool_key"
               :class="{active: tool.tool_key === active_tool_key}"
               @click.prevent="select_tool(tool)">{{ tool.name }}</a>
        </div>
        <div v-if="groups.length === 0" style="padding: 10px; color: gray; font-size: 14px">暂无工具</div>
    </div>
</template>

<script>
    import api from '../api'
    export default {
        data(){
            return{
                groups: [],
            }
        },
        computed:{
            active_tool_key(){
                return this.$route.params.tool_key || ''
            }
        },
        mounted:function () {
            this.get_tools()
        },
        methods:{
            get_tools(){
                api.get('/get_tools/').then(res=>{
                    this.groups = res.data.groups || [];
                    this.$emit('upTools', this.groups);
                    // 未指定工具时自动落到第一个
                    if (!this.active_tool_key) {
                        const first = this.first_tool();
                        if (first) {
                            this.$router.replace('/tools/' + first.tool_key + '/');
                        }
                    }
                }).catch(()=>{})
            },
            first_tool(){
                for (const group of this.groups) {
                    if (group.tools.length > 0) {
                        return group.tools[0];
                    }
                }
                return null;
            },
            select_tool(tool){
                if (tool.tool_key === this.active_tool_key) {
                    return;
                }
                this.$router.push('/tools/' + tool.tool_key + '/');
            }
        }
    }
</script>

<style scoped>
    .list-group{
        width: 220px;
        flex-shrink: 0;
        padding: 12px 10px;
        position: sticky;
        top: 18px;
        background: #fff;
        border: 1px solid #e5e7eb;
        border-radius: 10px;
        box-shadow: 0 2px 10px rgba(15, 23, 42, 0.04);
    }
    .group-title{
        padding: 8px 10px 4px;
        font-size: var(--fs-meta, 13px);
        font-weight: 600;
        color: #8492a6;
        text-align: left;
    }
    .list-group-item{
        font-size: var(--fs-side-item, 16px);
        border: none;
        border-radius: 5px;
        padding: 8px 10px;
        text-align: left;
        color: #374151;
    }
    .list-group-item:hover{
        background-color: #f1f3f5;
        color: #111827;
    }
    .list-group-item.active,
    .list-group-item.active:hover{
        background-color: #eef5ff;
        color: #0d6efd;
        font-weight: 500;
    }
</style>
