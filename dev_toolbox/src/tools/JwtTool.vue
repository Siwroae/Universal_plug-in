<script setup lang="ts">
import { computed, ref } from "vue";
import { NButton, NInput, useMessage } from "naive-ui";
import PaneActions from "@/components/PaneActions.vue";
import { decodeJwt, formatJwtClaims, jwtExpiryInfo, verifyJwtHs256 } from "@/utils/crypto";
import { copyWithToast } from "@/utils/clipboard";

const SAMPLE = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiIxMjM0IiwibmFtZSI6IuadqOaWhyIsImlhdCI6MTcxMDAwMDAwMCwiZXhwIjoxOTk5OTk5OTk5fQ.signature";
const token = ref(SAMPLE);
const secret = ref("");
const verifyMsg = ref("");
const verifyOk = ref<boolean | null>(null);
const message = useMessage();

const result = computed(() => {
  try {
    const decoded = decodeJwt(token.value);
    return {
      ok: true as const,
      ...decoded,
      headerText: JSON.stringify(decoded.header, null, 2),
      payloadText: JSON.stringify(decoded.payload, null, 2),
      claims: formatJwtClaims(decoded.payload),
      expiry: jwtExpiryInfo(decoded.payload),
      claimRows: Object.entries((decoded.payload as Record<string, unknown>) || {}).map(([k, v]) => ({
        key: k,
        value: typeof v === "object" ? JSON.stringify(v) : String(v),
      })),
    };
  } catch (e) {
    return { ok: false as const, message: e instanceof Error ? e.message : String(e) };
  }
});

function doVerify() {
  const r = verifyJwtHs256(token.value, secret.value);
  verifyOk.value = r.ok;
  verifyMsg.value = r.message;
  message[r.ok ? "success" : "error"](r.message);
}
</script>

<template>
  <div class="jwt-page">
    <PaneActions label="JWT Token" :value="token" show-sample @clear="token = ''" @sample="token = SAMPLE" />
    <textarea v-model="token" class="box" style="min-height:120px" spellcheck="false" />
    <div class="toolbar">
      <NInput v-model:value="secret" type="password" show-password-on="click" placeholder="HS256 密钥（可选验签）" style="max-width: 320px" />
      <NButton @click="doVerify">验签</NButton>
      <span v-if="verifyMsg" :class="verifyOk ? 'ok' : 'err'">{{ verifyMsg }}</span>
    </div>
    <div v-if="result.ok" class="jwt-body">
      <p v-if="result.expiry" class="hint">{{ result.expiry }}</p>
      <div class="editor-grid">
        <div class="panel panel-pad">
          <div class="col-head">
            <label>Header</label>
            <NButton text size="tiny" @click="copyWithToast(result.headerText, message)">复制</NButton>
          </div>
          <pre class="mono">{{ result.headerText }}</pre>
        </div>
        <div class="panel panel-pad">
          <div class="col-head">
            <label>Payload</label>
            <NButton text size="tiny" @click="copyWithToast(result.payloadText, message)">复制</NButton>
          </div>
          <pre class="mono">{{ result.payloadText }}</pre>
        </div>
      </div>
      <div class="panel panel-pad">
        <div class="col-head">
          <label>Signature</label>
          <NButton text size="tiny" :disabled="!result.signature" @click="copyWithToast(result.signature, message)">复制</NButton>
        </div>
        <code class="mono sig">{{ result.signature || "（无）" }}</code>
        <ul v-if="result.claims.length" class="claims">
          <li v-for="line in result.claims" :key="line">{{ line }}</li>
        </ul>
        <table v-if="result.claimRows.length" class="claim-table">
          <thead><tr><th>Claim</th><th>值</th></tr></thead>
          <tbody>
            <tr v-for="row in result.claimRows" :key="row.key">
              <td class="mono">{{ row.key }}</td>
              <td>{{ row.value }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
    <p v-else class="err">{{ result.message }}</p>
    <p class="hint">默认仅解码；验签仅支持 HS256，密钥不会上传。</p>
  </div>
</template>

<style scoped>
.jwt-page { display: flex; flex-direction: column; gap: 12px; }
.jwt-body { display: flex; flex-direction: column; gap: 12px; }
.col-head { display: flex; justify-content: space-between; align-items: center; margin-bottom: 8px; }
.sig { word-break: break-all; font-size: 13px; }
.claims { margin: 10px 0 0; padding-left: 18px; color: var(--muted); line-height: 1.6; }
pre.mono { margin: 0; white-space: pre-wrap; word-break: break-word; font-size: 13px; }
.claim-table { width: 100%; border-collapse: collapse; margin-top: 12px; font-size: 13px; }
.claim-table th, .claim-table td { text-align: left; padding: 6px 8px; border-bottom: 1px solid var(--line); }
</style>
