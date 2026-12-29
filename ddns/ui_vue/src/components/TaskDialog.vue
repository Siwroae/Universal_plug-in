<script setup lang="ts">
import { ref, computed, watch } from "vue";
import {
  NForm, NFormItem, NInput, NSelect, NButton, NSpace, NText,
  NCheckbox, NSteps, NStep, NDivider, NAlert, NIcon, NSwitch,
} from "naive-ui";
import { FlashOutline, BulbOutline } from "@vicons/ionicons5";
import type { FormInst, FormRules } from "naive-ui";
import type { TaskItem, ProviderInfo } from "@/api/client";

const props = defineProps<{
  task: TaskItem | null;
  providers: ProviderInfo[];
  onboarding?: boolean;
}>();

const emit = defineEmits<{ save: [data: Partial<TaskItem> & { runAfterSave?: boolean }]; cancel: [] }>();

const step = ref(0);
const selectedProvider = ref(props.task?.provider || props.providers[0]?.name || "");
const taskName = ref(props.task?.name || "");
const interval = ref(props.task?.interval || 300);
const enabled = ref(props.task?.enabled ?? true);
const configData = ref<Record<string, string>>({ ...(props.task?.config || {}) });
const showAdvanced = ref(false);
const runAfterSave = ref(true);
const providerError = ref("");
const basicFormRef = ref<FormInst | null>(null);
const advancedFormRef = ref<FormInst | null>(null);

const isEdit = computed(() => !!props.task?.id);

const currentProvider = computed(() =>
  props.providers.find((p) => p.name === selectedProvider.value)
);

const basicFields = computed(() =>
  currentProvider.value?.fields.filter((f) => !f.advanced) ?? []
);

const advancedFields = computed(() =>
  currentProvider.value?.fields.filter((f) => f.advanced) ?? []
);

const basicRules = computed<FormRules>(() => {
  const rules: FormRules = {};
  for (const field of basicFields.value) {
    if (field.required) {
      rules[field.key] = {
        required: true,
        message: `请填写${field.label}`,
        trigger: ["blur", "input"],
      };
    }
  }
  return rules;
});

const advancedRules = computed<FormRules>(() => {
  const rules: FormRules = {};
  for (const field of advancedFields.value) {
    if (field.required) {
      rules[field.key] = {
        required: true,
        message: `请填写${field.label}`,
        trigger: ["blur", "input"],
      };
    }
  }
  return rules;
});

const intervalOptions = [
  { label: "1 分钟", value: 60 },
  { label: "5 分钟（推荐）", value: 300 },
  { label: "10 分钟", value: 600 },
  { label: "30 分钟", value: 1800 },
  { label: "1 小时", value: 3600 },
];

async function validateBasicFields(): Promise<boolean> {
  try {
    await basicFormRef.value?.validate();
    if (showAdvanced.value && advancedFields.value.length) {
      await advancedFormRef.value?.validate();
    }
    return true;
  } catch {
    return false;
  }
}

async function nextStep() {
  if (step.value === 0) {
    if (!selectedProvider.value) {
      providerError.value = "请选择服务商";
      return;
    }
    providerError.value = "";
    step.value = 1;
    return;
  }
  if (step.value === 1) {
    const ok = await validateBasicFields();
    if (!ok) return;
    if (!taskName.value.trim()) {
      taskName.value =
        configData.value["domain_name"]
        || configData.value["record_name"]
        || configData.value["domain"]
        || currentProvider.value?.display_name
        || "";
    }
    step.value = 2;
  }
}

function prevStep() {
  if (step.value > 0) step.value--;
}

async function handleSave() {
  const ok = await validateBasicFields();
  if (!ok) {
    step.value = 1;
    return;
  }
  emit("save", {
    name: taskName.value.trim() || currentProvider.value?.display_name || "",
    provider: selectedProvider.value,
    interval: interval.value,
    enabled: enabled.value,
    config: { ...configData.value },
    runAfterSave: !isEdit.value && runAfterSave.value,
  });
}

watch(selectedProvider, (next, prev) => {
  if (prev && next !== prev) {
    configData.value = {};
    showAdvanced.value = false;
    providerError.value = "";
  }
});
</script>

<template>
  <div class="task-dialog">
    <NAlert
      v-if="onboarding && step === 0"
      type="info"
      :bordered="false"
      class="onboarding-banner"
    >
      <template #icon><NIcon><BulbOutline /></NIcon></template>
      只需 3 步：选择 DNS 服务商 → 填写域名与密钥 → 保存并启用，即可开始自动更新。
    </NAlert>

    <NSteps :current="step" size="small" class="task-steps">
      <NStep title="选服务商" />
      <NStep title="填信息" />
      <NStep title="保存启用" />
    </NSteps>

    <div class="task-body">
      <div v-if="step === 0" class="step-pane">
        <NText depth="2">选择你的域名托管平台</NText>
        <NFormItem
          :show-label="false"
          :validation-status="providerError ? 'error' : undefined"
          :feedback="providerError || undefined"
          style="margin-top:12px"
        >
          <NSelect
            v-model:value="selectedProvider"
            :options="providers.map(p => ({ label: p.display_name, value: p.name }))"
            placeholder="选择服务商"
            style="width:100%"
            @update:value="providerError = ''"
          />
        </NFormItem>
        <NDivider style="margin:16px 0" />
        <div v-if="currentProvider" class="provider-hint">
          <NText depth="3">{{ currentProvider.description }}</NText>
        </div>
      </div>

      <div v-if="step === 1 && currentProvider" class="step-pane">
        <div v-if="currentProvider.setup_guide" class="setup-guide">
          {{ currentProvider.setup_guide }}
        </div>

        <NForm
          ref="basicFormRef"
          :model="configData"
          :rules="basicRules"
          label-placement="top"
          :show-feedback="true"
        >
          <NFormItem
            v-for="field in basicFields"
            :key="field.key"
            :label="field.label"
            :path="field.key"
            :required="field.required"
          >
            <NSelect
              v-if="field.type === 'select'"
              v-model:value="configData[field.key]"
              :options="(field.options || []).map(o => ({ label: o, value: o }))"
              :placeholder="field.placeholder"
            />
            <NInput
              v-else
              v-model:value="configData[field.key]"
              :type="field.secret ? 'password' : 'text'"
              :placeholder="field.placeholder"
              :show-password-on="field.secret ? 'click' : undefined"
            />
            <template v-if="field.hint" #feedback>
              <NText depth="3" style="font-size:12px">{{ field.hint }}</NText>
            </template>
          </NFormItem>
        </NForm>

        <NCheckbox v-if="advancedFields.length" v-model:checked="showAdvanced" style="margin-top:4px">
          显示高级选项
        </NCheckbox>
        <NForm
          v-if="showAdvanced"
          ref="advancedFormRef"
          :model="configData"
          :rules="advancedRules"
          label-placement="top"
          style="margin-top:8px"
        >
          <NFormItem
            v-for="field in advancedFields"
            :key="field.key"
            :label="field.label"
            :path="field.key"
            :required="field.required"
          >
            <NSelect
              v-if="field.type === 'select'"
              v-model:value="configData[field.key]"
              :options="(field.options || []).map(o => ({ label: o, value: o }))"
              :placeholder="field.placeholder"
            />
            <NInput
              v-else
              v-model:value="configData[field.key]"
              :type="field.secret ? 'password' : 'text'"
              :placeholder="field.placeholder"
              :show-password-on="field.secret ? 'click' : undefined"
            />
          </NFormItem>
        </NForm>
      </div>

      <div v-if="step === 2 && currentProvider" class="step-pane">
        <NText depth="3">确认以下信息无误后保存</NText>
        <div class="summary-box">
          <p><strong>服务商：</strong>{{ currentProvider.display_name }}</p>
          <p><strong>任务名：</strong>{{ taskName || "（自动）" }}</p>
          <p><strong>频率：</strong>{{ intervalOptions.find(o => o.value === interval)?.label }}</p>
          <p><strong>状态：</strong>{{ enabled ? "启用" : "停用" }}</p>
          <template v-for="field in currentProvider.fields" :key="field.key">
            <p v-if="configData[field.key]">
              <strong>{{ field.label }}：</strong>
              {{ field.secret ? "******" : configData[field.key] }}
            </p>
          </template>
        </div>

        <NForm label-placement="top">
          <NFormItem label="任务名称">
            <NInput v-model:value="taskName" placeholder="如：家里的宽带" />
          </NFormItem>
          <NFormItem label="检查频率">
            <NSelect v-model:value="interval" :options="intervalOptions" />
          </NFormItem>
        </NForm>
        <NCheckbox v-model:checked="enabled">保存后立即开始自动更新</NCheckbox>

        <div v-if="!isEdit" class="run-once-card">
          <div class="run-once-left">
            <div class="run-once-icon">
              <NIcon size="20" color="#0f766e"><FlashOutline /></NIcon>
            </div>
            <div>
              <NText strong class="run-once-title">立即执行一次</NText>
              <NText depth="3" class="run-once-desc">保存后马上检测公网 IP 并同步到 DNS，验证配置是否正确</NText>
            </div>
          </div>
          <NSwitch v-model:value="runAfterSave" size="large" />
        </div>
      </div>
    </div>

    <NSpace justify="end" class="task-actions">
      <NButton v-if="step > 0" secondary @click="prevStep">上一步</NButton>
      <NButton secondary @click="$emit('cancel')">取消</NButton>
      <NButton v-if="step < 2" type="primary" @click="nextStep">下一步</NButton>
      <NButton v-if="step === 2" type="primary" @click="handleSave">
        {{ isEdit ? "保存任务" : runAfterSave ? "保存并立即执行" : "保存任务" }}
      </NButton>
    </NSpace>
  </div>
</template>

<style scoped>
.task-dialog {
  display: flex;
  flex-direction: column;
  max-height: calc(80vh - 100px);
  min-height: 300px;
}
.onboarding-banner {
  margin-bottom: 14px;
  border-radius: 12px;
}
.task-steps {
  margin-bottom: 16px;
  flex-shrink: 0;
}
.task-body {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  scrollbar-gutter: stable;
  padding-right: 2px;
}
.step-pane { animation: fade-step 0.25s ease both; }
.setup-guide {
  white-space: pre-wrap;
  margin-bottom: 14px;
  padding: 12px 14px;
  border-radius: 12px;
  background: rgba(15, 118, 110, 0.06);
  color: var(--ddns-muted);
  font-size: 12px;
  line-height: 1.6;
}
.provider-hint {
  padding: 12px 14px;
  border-radius: 12px;
  background: #f8fafc;
}
.summary-box {
  margin: 12px 0;
  padding: 14px;
  background: #f8fafc;
  border: 1px solid rgba(15, 45, 70, 0.06);
  border-radius: 12px;
  font-size: 13px;
  line-height: 1.8;
}
.run-once-card {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  margin-top: 16px;
  padding: 14px 16px;
  border-radius: 14px;
  border: 1px solid rgba(15, 118, 110, 0.22);
  background: linear-gradient(135deg, rgba(15, 118, 110, 0.08), rgba(20, 184, 166, 0.04));
}
.run-once-left {
  display: flex;
  align-items: flex-start;
  gap: 12px;
  min-width: 0;
}
.run-once-icon {
  width: 36px;
  height: 36px;
  border-radius: 10px;
  display: grid;
  place-items: center;
  background: rgba(15, 118, 110, 0.12);
  flex-shrink: 0;
}
.run-once-title {
  display: block;
  font-size: 14px;
}
.run-once-desc {
  display: block;
  margin-top: 2px;
  font-size: 12px;
  line-height: 1.5;
}
.task-actions {
  margin-top: 14px;
  flex-shrink: 0;
}
@keyframes fade-step {
  from { opacity: 0; transform: translateY(6px); }
  to { opacity: 1; transform: none; }
}
</style>
