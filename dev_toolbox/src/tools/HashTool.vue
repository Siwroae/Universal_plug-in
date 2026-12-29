<script setup lang="ts">
import { computed, ref } from "vue";
import { NButton, NInput, NSwitch, useMessage } from "naive-ui";
import PaneActions from "@/components/PaneActions.vue";
import FileDropzone from "@/components/FileDropzone.vue";
import { hmacSha256, md5, sha1, sha256, sha512 } from "@/utils/crypto";
import { copyWithToast } from "@/utils/clipboard";
import CryptoJS from "crypto-js";

const SAMPLE = "码工箱";
const text = ref(SAMPLE);
const key = ref("secret");
const upper = ref(false);
const fileName = ref("");
const fileHashes = ref<{ name: string; value: string }[]>([]);
const message = useMessage();

function toWordArray(buf: ArrayBuffer): CryptoJS.lib.WordArray {
  const u8 = new Uint8Array(buf);
  const words: number[] = [];
  for (let i = 0; i < u8.length; i += 4) {
    words.push(
      ((u8[i] || 0) << 24) | ((u8[i + 1] || 0) << 16) | ((u8[i + 2] || 0) << 8) | (u8[i + 3] || 0),
    );
  }
  return CryptoJS.lib.WordArray.create(words, u8.length);
}

const rows = computed(() => {
  const fmt = (v: string) => (upper.value ? v.toUpperCase() : v);
  return [
    { name: "MD5 (32)", value: fmt(md5(text.value)) },
    { name: "MD5 (16)", value: fmt(md5(text.value).slice(8, 24)) },
    { name: "SHA1", value: fmt(sha1(text.value)) },
    { name: "SHA256", value: fmt(sha256(text.value)) },
    { name: "SHA512", value: fmt(sha512(text.value)) },
    { name: "HMAC-SHA256", value: fmt(hmacSha256(text.value, key.value)) },
  ];
});

async function onFiles(files: File[]) {
  const file = files[0];
  if (!file) return;
  try {
    const wa = toWordArray(await file.arrayBuffer());
    const fmt = (v: string) => (upper.value ? v.toUpperCase() : v);
    fileName.value = file.name;
    fileHashes.value = [
      { name: "MD5", value: fmt(CryptoJS.MD5(wa).toString()) },
      { name: "SHA1", value: fmt(CryptoJS.SHA1(wa).toString()) },
      { name: "SHA256", value: fmt(CryptoJS.SHA256(wa).toString()) },
      { name: "SHA512", value: fmt(CryptoJS.SHA512(wa).toString()) },
    ];
    message.success(`已计算 ${file.name}`);
  } catch (e) {
    message.error(e instanceof Error ? e.message : String(e));
  }
}
</script>

<template>
  <div class="hash-page">
    <div class="panel panel-pad" style="display:flex;flex-direction:column;gap:12px">
      <PaneActions label="原文" :value="text" show-sample @clear="text = ''" @sample="text = SAMPLE" />
      <textarea v-model="text" class="box" style="min-height:120px" spellcheck="false" />
      <NInput v-model:value="key" placeholder="HMAC 密钥" />
      <div class="toolbar">
        <span class="hint">结果大写</span>
        <NSwitch v-model:value="upper" />
      </div>
      <FileDropzone accept="*/*" hint="或拖入文件计算哈希（仅本地读取）" @files="onFiles" />
    </div>
    <div class="panel panel-pad hash-list">
      <div v-for="row in rows" :key="row.name" class="hash-row">
        <strong>{{ row.name }}</strong>
        <code class="mono">{{ row.value }}</code>
        <NButton text size="tiny" @click="copyWithToast(row.value, message)">复制</NButton>
      </div>
    </div>
    <div v-if="fileHashes.length" class="panel panel-pad hash-list">
      <p class="hint">文件：{{ fileName }}</p>
      <div v-for="row in fileHashes" :key="row.name" class="hash-row">
        <strong>{{ row.name }}</strong>
        <code class="mono">{{ row.value }}</code>
        <NButton text size="tiny" @click="copyWithToast(row.value, message)">复制</NButton>
      </div>
    </div>
  </div>
</template>

<style scoped>
.hash-page { display: flex; flex-direction: column; gap: 12px; }
.hash-list { display: flex; flex-direction: column; gap: 10px; }
.hash-row { display: grid; grid-template-columns: 140px 1fr auto; gap: 10px; align-items: center; }
code { word-break: break-all; font-size: 13px; }
</style>
