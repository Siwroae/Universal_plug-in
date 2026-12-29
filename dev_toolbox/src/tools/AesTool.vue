<script setup lang="ts">
import { computed, ref } from "vue";
import { NButton, NInput, NSwitch, useMessage } from "naive-ui";
import DualPane from "@/components/DualPane.vue";
import { aesDecrypt, aesEncrypt, describeAesKey, randomIv } from "@/utils/crypto";

const SAMPLE = "hello toolbox";
const left = ref(SAMPLE);
const right = ref("");
const key = ref("1234567890123456");
const iv = ref("1234567890123456");
const hex = ref(false);
const message = useMessage();
const keyHint = computed(() => describeAesKey(key.value));

function run(fn: () => void) {
  try { fn(); } catch (e) { message.error(e instanceof Error ? e.message : String(e)); }
}
</script>

<template>
  <DualPane
    v-model:left="left"
    v-model:right="right"
    left-label="明文 / 密文"
    right-label="结果"
    :sample-left="SAMPLE"
    download-name="aes-result.txt"
  >
    <template #actions>
      <NInput v-model:value="key" placeholder="密钥 Key" style="width: 200px" />
      <NInput v-model:value="iv" placeholder="IV（默认取 Key）" style="width: 200px" />
      <NButton size="small" quaternary @click="iv = randomIv()">随机 IV</NButton>
      <span class="hint">输出 Hex</span>
      <NSwitch v-model:value="hex" />
      <NButton type="primary" @click="run(() => { right = aesEncrypt(left, key, iv, hex); })">加密</NButton>
      <NButton @click="run(() => { right = aesDecrypt(left, key, iv, hex); })">解密</NButton>
      <span class="hint">{{ keyHint }}</span>
    </template>
  </DualPane>
</template>
