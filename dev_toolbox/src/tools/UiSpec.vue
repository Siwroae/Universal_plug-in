<script setup lang="ts">
import { deviceSpecs, uiRules } from "@/data/frontend";
</script>

<template>
  <div class="page">
    <div class="panel panel-pad rules">
      <div v-for="r in uiRules" :key="r.title">
        <strong>{{ r.title }}</strong>
        <p class="hint">{{ r.text }}</p>
      </div>
    </div>
    <div class="panel">
      <table class="ref">
        <thead>
          <tr>
            <th>设备</th>
            <th>物理分辨率</th>
            <th>DPR</th>
            <th>CSS 视口</th>
            <th>备注</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="d in deviceSpecs" :key="d.name">
            <td>{{ d.name }}</td>
            <td class="mono">{{ d.width }} × {{ d.height }}</td>
            <td class="mono">{{ d.dpr }}</td>
            <td class="mono">{{ d.cssWidth }} × {{ d.cssHeight }}</td>
            <td>{{ d.note }}</td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>
</template>

<style scoped>
.rules { display: grid; grid-template-columns: repeat(auto-fill, minmax(240px, 1fr)); gap: 12px; }
.rules p { margin: 4px 0 0; }
.ref { width: 100%; border-collapse: collapse; }
th, td { text-align: left; padding: 10px 14px; border-bottom: 1px solid var(--line); }
th { color: var(--muted); font-size: 12px; }
</style>
