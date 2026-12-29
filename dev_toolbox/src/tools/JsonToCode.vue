<script setup lang="ts">
import { computed, ref } from "vue";
import { NButton, NInput, NSelect, useMessage } from "naive-ui";
import DualPane from "@/components/DualPane.vue";
import { jsonToCode } from "@/utils/codegen";

const left = ref(`{"id":1,"name":"Ada","roles":["admin"],"profile":{"email":"a@b.c","age":30}}`);
const right = ref("");
const lang = ref<"ts" | "java" | "csharp" | "go" | "python">("ts");
const rootName = ref("Root");
const status = ref("");
const statusType = ref<"" | "ok" | "err">("");
const message = useMessage();

const extMap: Record<string, string> = { ts: "ts", java: "java", csharp: "cs", go: "go", python: "py" };
const downloadName = computed(() => `${rootName.value || "Root"}.${extMap[lang.value]}`);

const options = [
  { label: "TypeScript", value: "ts" },
  { label: "Java", value: "java" },
  { label: "C#", value: "csharp" },
  { label: "Go", value: "go" },
  { label: "Python", value: "python" },
];

function convert() {
  try {
    right.value = jsonToCode(left.value, lang.value, rootName.value || "Root");
    status.value = "已生成实体";
    statusType.value = "ok";
    message.success("已生成实体");
  } catch (e) {
    status.value = e instanceof Error ? e.message : String(e);
    statusType.value = "err";
    message.error(status.value);
  }
}
</script>

<template>
  <DualPane
    v-model:left="left"
    v-model:right="right"
    left-label="JSON"
    right-label="实体代码"
    :status="status"
    :status-type="statusType"
    :download-name="downloadName"
    right-readonly
  >
    <template #actions>
      <NSelect v-model:value="lang" :options="options" style="width: 140px" />
      <NInput v-model:value="rootName" placeholder="根类名" style="width: 140px" />
      <NButton type="primary" @click="convert">生成</NButton>
    </template>
  </DualPane>
</template>
