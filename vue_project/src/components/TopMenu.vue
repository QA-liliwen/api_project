<template>
  <nav class="navbar navbar-expand-sm top-navbar" role="navigation">
    <div class="container-fluid" style="padding: 0">
      <div class="collapse navbar-collapse" id="topMenuCollapse">
        <ul class="navbar-nav" style="margin-left: 60px">
          <li class="nav-item" v-for="tag in first_tags" :key="tag.id">
            <a class="nav-link" href="#" @click.prevent="select_tag(tag)"
             :class="{active: is_tag_active(tag)}">{{ tag.name }}</a>
          </li>
          <li class="nav-item">
            <a class="nav-link" href="#" @click.prevent="go_api_flow()"
             :class="{active: $route.path.indexOf('/api_flow') === 0}">接口流</a>
          </li>
          <li class="nav-item">
            <a class="nav-link" href="#" @click.prevent="go_tools()"
             :class="{active: $route.path.indexOf('/tools/') === 0}">工具集合</a>
          </li>
          <li class="nav-item">
            <a class="nav-link" href="#" @click.prevent="go_log_inspector()"
             :class="{active: $route.path.indexOf('/log_inspector') === 0}">日志巡检</a>
          </li>
          <li class="nav-item">
            <a class="nav-link" href="#" @click.prevent="go_schedules()"
             :class="{active: $route.path.indexOf('/schedules') === 0}">定时任务</a>
          </li>
        </ul>
        <ul class="navbar-nav ms-auto">
          <li class="nav-item">
            <a class="nav-link" href="https://192.168.50.154:8443/login?from=%2Fjob%2FExam_APITest_Platform_Job%2F" target="_blank">Jenkins</a>
          </li>
          <li class="nav-item">
            <a class="nav-link" href="/admin/" target="_blank">后台</a>
          </li>
        </ul>
      </div>
    </div>
  </nav>
</template>

<script>
    import axios from 'axios'
    export default {
        data(){
            return{
                first_tags: [],
                active_tag_id: null,
            }
        },
        mounted:function () {
            this.active_tag_id = this.$route.params.tag_id;
            axios.get('/get_top_menu/').then(res=>{
                this.first_tags = res.data.first_tags;
            })
        },
        methods:{
            is_tag_active(tag){
                if (String(tag.id) === this.active_tag_id) {
                    return true
                }
                const in_auto_subpage = this.$route.path === '/interfaces/' || this.$route.path === '/run_results/'
                return in_auto_subpage && this.first_tags.length > 0 && tag.id === this.first_tags[0].id
            },
            select_tag(tag){
                const path = '/api_list/' + tag.id + '/'
                if (this.$route.path !== path) {
                    this.$router.push(path)
                }
            },
            go_api_flow(){
                if (this.$route.path !== '/api_flow/') {
                    this.$router.push('/api_flow/')
                }
            },
            go_tools(){
                if (this.$route.path.indexOf('/tools/') !== 0) {
                    this.$router.push('/tools/')
                }
            },
            go_log_inspector(){
                if (this.$route.path.indexOf('/log_inspector') !== 0) {
                    this.$router.push('/log_inspector/')
                }
            },
            go_schedules(){
                if (this.$route.path.indexOf('/schedules') !== 0) {
                    this.$router.push('/schedules/')
                }
            }
        },
        watch: {
          '$route'(to) {
            this.active_tag_id = to.params.tag_id;
          }
        }
    }
</script>

<style scoped>
    .top-navbar {
        font-family: "Helvetica Neue", Helvetica, Arial, sans-serif;
        background-color: #f8f8f8;
        border: 1px solid #e7e7e7;
        border-radius: 4px;
        min-height: 50px;
        padding: 0;
        margin-bottom: 0;
        text-align: left;
    }
    .top-navbar.navbar-expand-sm .navbar-nav .nav-link {
        color: #777;
        font-size: var(--fs-nav, 15px);
        font-weight: 400;
        line-height: 22px;
        padding: 14px 16px;
        transition: none;
        outline: none;
        box-shadow: none;
    }
    .top-navbar.navbar-expand-sm .navbar-nav .nav-link:hover,
    .top-navbar.navbar-expand-sm .navbar-nav .nav-link:focus {
        color: #333;
        background-color: transparent;
        outline: none;
        box-shadow: none;
    }
    .top-navbar.navbar-expand-sm .navbar-nav .nav-link.active,
    .top-navbar.navbar-expand-sm .navbar-nav .nav-link.active:hover,
    .top-navbar.navbar-expand-sm .navbar-nav .nav-link.active:focus {
        color: #555;
        background-color: #e7e7e7;
        outline: none;
        box-shadow: none;
    }
</style>

