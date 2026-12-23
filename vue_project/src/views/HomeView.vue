<template>
  <div class="home">
    <div class="d-flex">
      <div class="p-2" style="width: 20%">
        <SideMenu @upSecond="upSecond"></SideMenu>
      </div>
      <div class="p-2 flex-grow-1" style="width: 60%">
        <TestItemList @upItems="upItems"></TestItemList>
      </div>
      <div class="p-2 flex-grow-1" style="width: 20%">
        <run-list></run-list>
      </div>
    </div>
  </div>
</template>

<script>
import SideMenu from '../components/api_test/SideMenu.vue'
import TestItemList from '../components/api_test/TestItemList.vue'
import RunList from '../components/api_test/RunList.vue'

export default {
  name: 'HomeView',
  components: {
    SideMenu,
    TestItemList,
    RunList
  },
  data(){
    return{
    }
  },
  methods: {
    upSecond(e) {
      console.log('选中的二级标签：', e.second_tag_id, e.second_tag_name)
    },
    upItems(e) {
      console.log('勾选的测试项：', e.checked_names, 'ids:', e.checked_ids, '共', e.count, '个')
    }
  }
}
</script>

<style scoped>
.home {
  box-sizing: border-box;
  background: #f5f7fa;
  min-height: calc(100vh - 52px);
  padding: 12px 8px 40px;
}
</style>