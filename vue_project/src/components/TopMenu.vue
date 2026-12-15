<template>
  <nav class="navbar navbar-expand-sm top-navbar" role="navigation">
    <div class="container-fluid" style="padding: 0">
      <div class="collapse navbar-collapse" id="topMenuCollapse">
        <ul class="navbar-nav" style="margin-left: 60px">
          <li class="nav-item" v-for="tag in first_tags" :key="tag.id">
            <a class="nav-link" href="#" @click.prevent="select_tag(tag)"
             :class="{active: String(tag.id) === active_tag_id}">{{ tag.name }}</a>
          </li>
          <li class="nav-item">
            <a class="nav-link" href="#" @click.prevent="go_path('/interfaces/')"
             :class="{active: $route.path === '/interfaces/'}">接口列表</a>
          </li>
          <li class="nav-item">
            <a class="nav-link" href="#" @click.prevent="go_path('/run_results/')"
             :class="{active: $route.path === '/run_results/'}">测试结果</a>
          </li>
          <li class="nav-item">
            <a class="nav-link" href="#" @click.prevent="go_tools()"
             :class="{active: $route.path.indexOf('/tools/') === 0}">工具箱</a>
          </li>
          <li class="nav-item">
            <a class="nav-link" href="/request_tools/">接口流</a>
          </li>
        </ul>
        <ul class="navbar-nav ms-auto">
          <li class="nav-item">
            <a class="nav-link" href="https://172.16.1.240:8443/job/Exam_APITest_Platform_Job/" target="_blank">Jenkins</a>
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
            select_tag(tag){
                const path = '/api_list/' + tag.id + '/'
                if (this.$route.path !== path) {
                    this.$router.push(path)
                }
            },
            go_path(path){
                if (this.$route.path !== path) {
                    this.$router.push(path)
                }
            },
            go_tools(){
                if (this.$route.path.indexOf('/tools/') !== 0) {
                    this.$router.push('/tools/')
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
        font-size: 14px;
        font-weight: 400;
        line-height: 20px;
        padding: 15px 15px;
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

