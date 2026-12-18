<template>
  <div class="">
    <div class="flex items-center gap-3 h-10 ">
      <el-select v-model="selectedAction" placeholder="全部动作" clearable @change="onActionChange" style="width: 150px" size="small">
        <el-option label="全部" value="" />
        <el-option label="PC管理" value="pcAdmin" />
        <el-option label="App管理" value="appAdmin" />
        <el-option label="日程奖励" value="schedule_reward" />
        <el-option label="撤销日程奖励" value="schedule_reward_revoke" />
      </el-select>
      <el-radio-group size="small" v-model="selectedUserId" @change="onUserChange">
        <el-radio-button v-for="item in userList" :key="item.id" :value="item.id">
          {{ item.name }}
        </el-radio-button>
      </el-radio-group>
    </div>
    <el-table :data="recordList.data" v-loading="loading" stripe max-height="calc(100vh - 200px)">
      <el-table-column label="ID" prop="id" width="60"> </el-table-column>
      <el-table-column label="user" width="60">
        <template #default="{ row }">
          <template v-if="row.user">
            <span>{{ row.user.name }}</span>
          </template>
          <template v-else>
            <span>{{ row.user_id }}</span>
          </template>
        </template>
      </el-table-column>
      <el-table-column label="Action" prop="action" width="110">
        <template #default="{ row }">
          {{ actionLabels[row.action] ?? row.action }}
        </template>
      </el-table-column>
      <el-table-column label="Date" prop="dt" width="180"> </el-table-column>
      <el-table-column label="Pre" prop="pre_value" width="80"> </el-table-column>
      <el-table-column label="Value" width="70">
        <template #default="{ row }">
          <div class="flex items-center gap-1 w-full">
            <el-icon v-if="row.value > 0" color="#67C23A" :size="16">
              <CaretTop />
            </el-icon>
            <el-icon v-else color="#F56C6C" :size="16">
              <CaretBottom />
            </el-icon>
            <span class="flex-1 text-center">{{ row.value }}</span>
          </div>
        </template>
      </el-table-column>
      <el-table-column label="Current" prop="current" width="80"> </el-table-column>
      <el-table-column label="MSG" prop="msg"> </el-table-column>
    </el-table>
    <el-pagination layout="sizes, prev, pager, next" :total="recordList.totalCount" :page-size="recordList.pageSize"
      :page-sizes="[15, 20, 50]" :current-page="recordList.pageNum" class="mt-2" background
      @size-change="(size: number) => handlePageChange(recordList.pageNum, size)"
      @current-change="(page: number) => handlePageChange(page, recordList.pageSize)" />
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted, onUnmounted, computed } from "vue";
import { CaretTop, CaretBottom } from "@element-plus/icons-vue";
import { getList } from "@/api/api-common";
import type { CoinHistory } from "@/api/api-coin";
import * as _ from "lodash-es";
import dayjs from "dayjs";
import { useUserStore } from "@/stores/user";
import type { User } from "@/types/user";

interface UserWithAll extends User {
  id: number;
  name: string;
}

const PAGE_SIZE = 15;
const actionLabels: Record<string, string> = {
  schedule_reward: "日程奖励",
  schedule_reward_revoke: "撤销日程奖励",
};

const userStore = useUserStore();
const storeUserList = computed(() => userStore.userList);

const userList = computed(() => {
  const list = [...storeUserList.value];
  list.unshift({ id: 0, name: "全部" } as UserWithAll);
  return list;
});

const recordList = ref<{
  data: CoinHistory[];
  pageNum: number;
  pageSize: number;
  totalCount: number;
  totalPage: number;
}>({
  data: [],
  pageNum: 1,
  pageSize: 20,
  totalCount: 0,
  totalPage: 0,
});
const loading = ref(false);
const selectedUserId = ref<number>(0);
const selectedAction = ref<string>("");
const selectedUser = computed(() => {
  return userList.value.find(item => item.id === selectedUserId.value) || userList.value[0];
});

const refreshUserList = async () => {
  await userStore.refreshUserList();
  if (userList.value.length > 0) {
    selectedUserId.value = userList.value[0].id;
  }
};

const getUserInfo = (id: number): UserWithAll | undefined => {
  return _.find(userList.value, item => item.id == id);
};

const refreshRecordList = async (userId: number, pageNum: number, pageSize: number) => {
  loading.value = true;
  try {
    const filter: Record<string, unknown> = {};

    if (userId && userId !== 0) {
      filter.user_id = userId;
    }

    if (selectedAction.value) {
      filter.action = selectedAction.value;
    }

    const filterParam = Object.keys(filter).length > 0 ? filter : undefined;

    const response = await getList<CoinHistory>("t_coin_history", filterParam, pageNum, pageSize);
    if (response && response.data) {
      const d = response.data.data || [];
      recordList.value.data = [];
      recordList.value.pageNum = response.data.pageNum ?? pageNum;
      recordList.value.pageSize = response.data.pageSize ?? pageSize;
      recordList.value.totalCount = response.data.totalCount ?? 0;
      recordList.value.totalPage = response.data.totalPage ?? 0;

      _.forEach(d, (item: CoinHistory) => {
        item.user = getUserInfo(item.user_id);
        item.dt = dayjs(item.dt).format("YYYY-MM-DD HH:mm:ss");
        recordList.value.data.push(item);
      });
    }
  } catch (error) {
    console.error("获取金币记录失败:", error);
  } finally {
    loading.value = false;
  }
};

const onUserChange = async () => {
  const user = selectedUser.value;
  if (user) {
    await refreshRecordList(user.id, 1, PAGE_SIZE);
  }
};

const onActionChange = async () => {
  await refreshRecordList(selectedUserId.value, 1, PAGE_SIZE);
};

const handlePageChange = (pageNum: number, pageSize: number) => {
  refreshRecordList(selectedUser.value.id, pageNum, pageSize);
};

const onRefreshTab = () => {
  refreshRecordList(selectedUserId.value, recordList.value.pageNum, recordList.value.pageSize);
};

onMounted(async () => {
  window.addEventListener("refresh-score-coin-tab", onRefreshTab);
  await refreshUserList();
  await refreshRecordList(0, 1, PAGE_SIZE);
});

onUnmounted(() => {
  window.removeEventListener("refresh-score-coin-tab", onRefreshTab);
});
</script>
