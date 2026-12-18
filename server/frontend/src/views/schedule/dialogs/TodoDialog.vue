<template>
  <el-dialog
    v-model="dialogVisible"
    :title="isEdit ? '编辑日程' : '添加日程'"
    width="600px"
    align-center
    :before-close="handleClose"
    class="px-6!"
  >
    <div v-if="isEdit && !occurrenceDate" class="mb-4 flex items-center gap-3">
      <span>编辑日期</span>
      <el-date-picker
        v-model="editDate"
        type="date"
        format="YYYY-MM-DD"
        value-format="YYYY-MM-DD"
        :clearable="false"
        :disabled="submitting"
        @change="loadManagementDate"
      />
    </div>
    <el-form
      ref="formRef"
      :model="formData"
      :rules="rules"
      :disabled="submitting || loadingDate || (isEdit && !initialContent)"
      label-width="100px"
      class="[&_.el-form-item__content]:min-w-0 [&_.el-form-item__content]:flex-1"
    >
      <section class="[&_.el-form-item:last-child]:mb-0!">
        <h3 class="m-0 mb-3 text-sm font-semibold text-(--el-text-color-primary)">日程内容</h3>
        <el-form-item label="标题" prop="title">
          <el-input v-model="formData.title" placeholder="请输入标题" />
        </el-form-item>

        <el-form-item label="分类" prop="groupId">
          <el-radio-group v-model="formData.groupId" size="small" class="flex flex-wrap">
            <el-radio-button
              v-for="op in GroupOptions"
              :key="op.id"
              :value="op.id"
            >
              {{ op.label }}
            </el-radio-button>
          </el-radio-group>
        </el-form-item>

        <el-form-item label="颜色" prop="color">
          <div class="flex flex-wrap items-center gap-2">
            <button
              v-for="op in colorOptions"
              :key="op.id"
              type="button"
              class="size-8 rounded-full border-2 transition-transform hover:scale-110"
              :class="formData.color === op.id ? 'border-violet-600 scale-110' : 'border-gray-300'"
              :style="{ backgroundColor: op.color }"
              :title="op.name"
              @click="formData.color = op.id"
            />
            <span v-if="!colorOptions.length" class="text-xs text-gray-400">暂无颜色配置</span>
          </div>
        </el-form-item>

        <el-form-item label="奖励" class="items-center!">
          <div class="flex flex-wrap items-center gap-x-4 gap-y-2">
            <div class="flex items-center gap-1.5">
              <el-icon color="#ef4444" :size="18"><StarFilled /></el-icon>
              <el-input-number v-model="formData.score" aria-label="星星" :min="0" :max="100" :step="1" size="small" />
            </div>
            <div class="flex items-center gap-1.5">
              <i-mdi-coin class="size-[18px] shrink-0 text-amber-500" />
              <el-input-number v-model="formData.coin" aria-label="金币" :min="0" :precision="0" :step="1" size="small" />
            </div>
          </div>
        </el-form-item>

        <el-form-item label="优先级" prop="priority" class="items-center!">
          <el-radio-group v-model="formData.priority" size="small" class="flex flex-wrap">
            <el-radio-button :value="0">Ⅰ</el-radio-button>
            <el-radio-button :value="1">Ⅱ</el-radio-button>
            <el-radio-button :value="2">Ⅲ</el-radio-button>
            <el-radio-button :value="3">Ⅳ</el-radio-button>
          </el-radio-group>
        </el-form-item>
      </section>

      <section class="mt-4 border-t border-(--el-border-color-lighter) pt-4">
        <h3 class="m-0 mb-3 text-sm font-semibold text-(--el-text-color-primary)">排期设置</h3>
        <div class="flex gap-3">
          <div class="min-w-0 flex-1 basis-0">
            <el-form-item label="开始时间" prop="startTs" class="w-full! items-center!">
              <el-date-picker
                v-model="formData.startTs"
                type="date"
                placeholder="选择开始日期"
                format="YYYY-MM-DD"
                value-format="YYYY-MM-DD"
                class="w-full!"
              />
            </el-form-item>
          </div>
          <div class="min-w-0 flex-1 basis-0">
            <el-form-item label="结束时间" prop="endTs" class="w-full! items-center!">
              <el-date-picker
                v-model="formData.endTs"
                type="date"
                placeholder="选择结束日期"
                format="YYYY-MM-DD"
                value-format="YYYY-MM-DD"
                class="w-full!"
              />
            </el-form-item>
          </div>
        </div>

        <div class="flex gap-3">
          <div class="min-w-0 flex-1 basis-0">
            <el-form-item label="重复频率" prop="repeat" class="w-full! items-center!">
              <el-select v-model="formData.repeat" placeholder="选择重复频率" class="w-full!">
                <el-option label="无" value="0" />
                <el-option label="每天" value="1" />
                <el-option label="每星期" value="2" />
                <el-option label="每月" value="3" />
                <el-option label="每年" value="4" />
                <el-option label="工作日" value="5" />
                <el-option label="每周末" value="6" />
                <el-option label="自定义" :value="String(CUSTOM_REPEAT_ID)" />
              </el-select>
            </el-form-item>
          </div>
          <div class="min-w-0 flex-1 basis-0">
            <el-form-item label="全天" prop="allDay" class="w-full! items-center!">
              <div class="flex min-h-8 items-center">
                <el-switch v-model="formData.allDay" />
              </div>
            </el-form-item>
          </div>
        </div>

        <el-form-item
          v-if="isCustomRepeat"
          label="自定义日期"
          prop="customWeekdays"
        >
          <div class="w-full">
            <el-checkbox-group v-model="customWeekdays" class="flex flex-wrap gap-x-3 gap-y-1">
              <el-checkbox
                v-for="(label, idx) in WEEK"
                :key="idx"
                :value="idx"
                :label="idx"
              >
                {{ label }}
              </el-checkbox>
            </el-checkbox-group>
            <p v-if="customWeekdays.length" class="mt-1 text-xs text-gray-400">
              {{ buildCustomRepeatLabel({ week: customWeekdays }) }}
            </p>
            <p v-else class="mt-1 text-xs text-gray-400">请选择自定义重复的日期</p>
          </div>
        </el-form-item>

        <div
          v-if="formData.repeat && formData.repeat !== '0'"
          class="flex gap-3"
        >
          <div class="min-w-0 flex-1 basis-0">
            <el-form-item label="重复结束" prop="repeatEndTs" class="w-full! items-center!">
              <el-date-picker
                v-model="formData.repeatEndTs"
                type="date"
                placeholder="选择重复结束日期"
                format="YYYY-MM-DD"
                value-format="YYYY-MM-DD"
                class="w-full!"
              />
            </el-form-item>
          </div>
          <div class="min-w-0 flex-1 basis-0">
            <el-form-item label="总奖励" class="w-full! items-center!">
              <div class="flex flex-wrap items-center gap-x-4 gap-y-1">
                <span class="flex items-center gap-1.5">
                  <el-icon color="#ef4444" :size="18"><StarFilled /></el-icon>{{ totalStars }}
                </span>
                <span class="flex items-center gap-1.5">
                  <i-mdi-coin class="size-[18px] shrink-0 text-amber-500" />{{ formData.coin ?? 0 }}
                </span>
              </div>
            </el-form-item>
          </div>
        </div>
        <el-form-item v-else label="总奖励" class="items-center!">
          <div class="flex flex-wrap items-center gap-x-4 gap-y-1">
            <span class="flex items-center gap-1.5">
              <el-icon color="#ef4444" :size="18"><StarFilled /></el-icon>{{ totalStars }}
            </span>
            <span class="flex items-center gap-1.5">
              <i-mdi-coin class="size-[18px] shrink-0 text-amber-500" />{{ formData.coin ?? 0 }}
            </span>
          </div>
        </el-form-item>
      </section>

      <section class="mt-4 border-t border-(--el-border-color-lighter) pt-4 [&_.el-form-item:last-child]:mb-0!">
        <h3 class="m-0 mb-3 text-sm font-semibold text-(--el-text-color-primary)">子任务</h3>
        <el-form-item label-width="0">
          <div class="w-full max-h-36 overflow-y-auto">
            <div
              v-for="(subtask, index) in formData.subtasks || []"
              :key="index"
              class="mb-1 flex items-center gap-2 rounded bg-gray-50 p-2"
            >
              <el-input
                v-model="subtask.name"
                placeholder="请输入子任务名称"
                size="small"
              />
              <el-button type="danger" size="small" circle @click="removeSubtask(index)">
                <el-icon><Delete /></el-icon>
              </el-button>
            </div>
            <el-button type="primary" size="small" plain @click="addSubtask">
              + 添加子任务
            </el-button>
          </div>
        </el-form-item>
      </section>
    </el-form>

    <div v-if="hasContentChanges" class="mt-4 border-t border-(--el-border-color-lighter) pt-4">
      <div class="mb-2">内容应用范围 · {{ editDate }}</div>
      <el-radio-group v-model="contentScope" :disabled="submitting">
        <el-radio value="single">仅选定日期</el-radio>
        <el-radio value="future">选定日期及以后</el-radio>
      </el-radio-group>
      <div v-if="hasTimingChanges" class="mt-1 text-sm text-(--el-text-color-secondary)">
        排期设置将单独更新日程模板
      </div>
    </div>

    <template #footer>
      <span class="dialog-footer">
        <el-button @click="handleClose">取消</el-button>
        <el-button type="primary" :loading="submitting || loadingDate" :disabled="isEdit && !initialContent" @click="handleSubmit">
          确定
        </el-button>
      </span>
    </template>
  </el-dialog>
</template>

<script setup lang="ts">
import { ref, watch, computed } from "vue";
import { ElMessage } from "element-plus";
import { Delete, StarFilled } from "@element-plus/icons-vue";
import type { FormInstance, FormRules } from "element-plus";
import dayjs from "dayjs";
import { buildTodoContent, createTodo, editTodo, getTodo } from "@/api/api-todo";
import type { ScheduleData, TodoContentScope } from "@/api/api-todo";
import { getList } from "@/api/api-common";
import { WEEK, CUSTOM_REPEAT_ID, GroupOptions } from "@/constants/schedule";
import { buildCustomRepeatLabel } from "@/utils/schedule";

interface ColorItem {
  id: number;
  name?: string;
  color?: string;
}

const props = defineProps<{
  visible: boolean;
  todoData: ScheduleData | null;
  isEdit?: boolean;
  userId?: number;
  occurrenceDate?: string;
}>();

const emit = defineEmits<{
  (e: "update:visible", value: boolean): void;
  (e: "success"): void;
}>();

const dialogVisible = computed({
  get: () => props.visible,
  set: (value) => emit("update:visible", value),
});

const isEdit = computed(() => props.isEdit ?? false);

const formRef = ref<FormInstance>();
const submitting = ref(false);
const loadingDate = ref(false);
const editDate = ref("");
const contentScope = ref<TodoContentScope>("single");
const initialContent = ref("");
const initialTiming = ref("");
let loadSequence = 0;
const customWeekdays = ref<number[]>([]);
const colorOptions = ref<ColorItem[]>([]);

const formData = ref<Partial<ScheduleData> & { repeat?: string | number }>({
  id: 0,
  title: "",
  startTs: "",
  endTs: "",
  repeat: "0",
  repeatData: { week: [] },
  repeatEndTs: "",
  allDay: false,
  score: 0,
  coin: 0,
  subtasks: [],
  userId: 0,
  color: 0,
  priority: -1,
  groupId: 0,
  order: 0,
  reminder: 0,
});
const totalStars = computed(() => (formData.value.score ?? 0) +
  (formData.value.subtasks ?? []).reduce((total, task) => total + (task.score ?? 0), 0));

const isCustomRepeat = computed(
  () => Number(formData.value.repeat) === CUSTOM_REPEAT_ID
);

const normalizeGroupId = (groupId?: number) => {
  if (groupId === undefined || groupId === null || groupId < 0) return 0;
  return groupId;
};

const parseRepeatData = (raw: unknown): { week: number[] } => {
  if (!raw) return { week: [] };
  try {
    const data = typeof raw === "string" ? JSON.parse(raw) : raw;
    const week = Array.isArray((data as { week?: number[] })?.week)
      ? [...(data as { week: number[] }).week]
      : [];
    return { week };
  } catch {
    return { week: [] };
  }
};

const rules: FormRules = {
  title: [
    { required: true, message: "请输入标题", trigger: "blur" },
    { min: 1, max: 100, message: "长度在 1 到 100 个字符", trigger: "blur" },
  ],
  startTs: [{ required: true, message: "请选择开始时间", trigger: "change" }],
  endTs: [{ required: true, message: "请选择结束时间", trigger: "change" }],
};

const fetchColors = async () => {
  try {
    const response = await getList<ColorItem>("t_colors", undefined, 1, 100);
    colorOptions.value = response.data?.data || [];
  } catch (err) {
    console.error("获取颜色列表失败:", err);
    colorOptions.value = [];
  }
};

const resetForm = (userId?: number) => {
  formData.value = {
    id: 0,
    title: "",
    startTs: dayjs().format("YYYY-MM-DD"),
    endTs: dayjs().format("YYYY-MM-DD"),
    repeat: "0",
    repeatData: { week: [] },
    repeatEndTs: "",
    allDay: false,
    score: 0,
    coin: 0,
    subtasks: [],
    userId: userId ?? 0,
    color: colorOptions.value[0]?.id ?? 0,
    priority: 0,
    groupId: 0,
    order: 0,
    reminder: 0,
  };
  customWeekdays.value = [];
};

const timing = computed(() => ({
  startTs: formData.value.startTs || null,
  endTs: formData.value.endTs || null,
  repeat: Number(formData.value.repeat ?? 0),
  repeatData: isCustomRepeat.value ? { week: [...customWeekdays.value].sort((a, b) => a - b) } : formData.value.repeatData || {},
  repeatEndTs: formData.value.repeatEndTs || null,
  allDay: !!formData.value.allDay,
  reminder: formData.value.reminder ?? 0,
}));
const content = computed(() => buildTodoContent(formData.value));
const hasContentChanges = computed(() => isEdit.value && !!initialContent.value &&
  initialContent.value !== JSON.stringify(content.value));
const hasTimingChanges = computed(() => isEdit.value && !!initialTiming.value &&
  initialTiming.value !== JSON.stringify(timing.value));

const fillForm = (data: ScheduleData) => {
  const repeatData = parseRepeatData(data.repeatData);
  customWeekdays.value = [...repeatData.week];
  formData.value = {
    ...data,
    repeat: String(data.repeat ?? 0),
    repeatData,
    allDay: !!data.allDay,
    score: data.score ?? 0,
    coin: data.coin ?? 0,
    priority: data.priority === -1 ? 0 : data.priority ?? 0,
    groupId: normalizeGroupId(data.groupId),
    subtasks: (data.subtasks ?? []).map((task) => ({ ...task, name: task.name ?? task.title ?? "" })),
  };
  initialContent.value = JSON.stringify(content.value);
  initialTiming.value = JSON.stringify(timing.value);
  contentScope.value = "single";
};

const loadManagementDate = async () => {
  const todo = props.todoData;
  if (!todo || !editDate.value) return;
  const sequence = ++loadSequence;
  initialContent.value = "";
  loadingDate.value = true;
  try {
    const data = await getTodo(todo.id, editDate.value, todo.userId);
    if (sequence === loadSequence) fillForm(data);
  } catch (err) {
    if (sequence === loadSequence) ElMessage.error("读取该日期的日程失败");
  } finally {
    if (sequence === loadSequence) loadingDate.value = false;
  }
};

watch(
  () => [props.visible, props.todoData, props.occurrenceDate] as const,
  ([visible, todo, date]) => {
    loadSequence += 1;
    loadingDate.value = false;
    if (!visible) return;
    initialContent.value = "";
    if (todo && isEdit.value) {
      const today = dayjs().format("YYYY-MM-DD");
      editDate.value = date || (todo.startTs && todo.startTs > today ? todo.startTs.slice(0, 10) : today);
      if (date) fillForm(todo);
      else void loadManagementDate();
    } else {
      resetForm(props.userId);
    }
    void fetchColors();
  },
  { immediate: true }
);

// 切换筛选用户时，同步到添加中的表单
watch(
  () => props.userId,
  (uid) => {
    if (!isEdit.value && uid != null) {
      formData.value.userId = uid;
    }
  }
);

const addSubtask = () => {
  if (!formData.value.subtasks) {
    formData.value.subtasks = [];
  }
  formData.value.subtasks.push({
    id: Date.now(),
    name: "",
  });
};

const removeSubtask = (index: number) => {
  formData.value.subtasks?.splice(index, 1);
};

const handleClose = () => {
  emit("update:visible", false);
  formRef.value?.resetFields();
};

const handleSubmit = async () => {
  if (!formRef.value) return;

  try {
    await formRef.value.validate();

    if (isCustomRepeat.value && customWeekdays.value.length === 0) {
      ElMessage.warning("请选择自定义重复的日期");
      return;
    }

    submitting.value = true;

    const submitData: Record<string, unknown> = {};
    Object.keys(formData.value).forEach((key) => {
      const value = (formData.value as Record<string, unknown>)[key];
      if (value !== undefined && value !== null) {
        submitData[key] = value;
      }
    });

    if (!isEdit.value) {
      submitData.userId = props.userId ?? formData.value.userId;
      if (!submitData.userId) {
        ElMessage.error("请先选择用户");
        return;
      }
    }

    submitData.repeat = Number(submitData.repeat);
    submitData.color = Number(submitData.color ?? 0);
    submitData.groupId = normalizeGroupId(Number(submitData.groupId));
    if (Number(submitData.repeat) === CUSTOM_REPEAT_ID) {
      submitData.repeatData = {
        week: [...customWeekdays.value].sort((a, b) => a - b),
      };
    } else {
      submitData.repeatData = formData.value.repeatData || {};
    }

    if (typeof submitData.allDay === "boolean") {
      submitData.allDay = submitData.allDay ? 1 : 0;
    }

    if (isEdit.value && formData.value.id) {
      if (!editDate.value || !initialContent.value) return;
      if (hasContentChanges.value || hasTimingChanges.value) {
        await editTodo(
          formData.value.id,
          editDate.value,
          hasContentChanges.value ? { scope: contentScope.value, content: content.value } : undefined,
          hasTimingChanges.value ? timing.value : undefined,
        );
      }
      ElMessage.success("更新成功");
    } else {
      await createTodo(submitData);
      ElMessage.success("添加成功");
    }

    emit("success");
    handleClose();
  } catch (err) {
    if (err !== false) {
      console.error("操作失败:", err);
      ElMessage.error(isEdit.value ? "更新失败" : "添加失败");
    }
  } finally {
    submitting.value = false;
  }
};

</script>
