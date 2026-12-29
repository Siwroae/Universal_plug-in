<script setup lang="ts">
import { computed, ref } from "vue";
import {
  NButton,
  NColorPicker,
  NInput,
  NSelect,
  NSlider,
  NSwitch,
  useMessage,
} from "naive-ui";
import { copyWithToast } from "@/utils/clipboard";

const borderOn = ref(false);
const text = ref("NEON LIGHTS");
const size = ref(60);
const font = ref("Arial, sans-serif");
const textColor = ref("#ffffff");
const glowColor = ref("#00ffff");
const bgColor = ref("#000000");
const glowSize = ref(15);
const blur = ref(10);
const pulse = ref(false);
const message = useMessage();

const fonts = [
  { label: "Arial", value: "Arial, sans-serif" },
  { label: "Outfit", value: "Outfit, sans-serif" },
  { label: "Impact", value: "Impact, Haettenschweiler, sans-serif" },
  { label: "Georgia", value: "Georgia, serif" },
  { label: "Courier New", value: "'Courier New', monospace" },
  { label: "Trebuchet MS", value: "'Trebuchet MS', sans-serif" },
  { label: "微软雅黑", value: "'Microsoft YaHei', sans-serif" },
];

const textShadow = computed(() => {
  const c = glowColor.value;
  const s = glowSize.value;
  const b = blur.value;
  return `0 0 ${s}px ${c}, 0 0 ${b}px ${c}, 0 0 ${s + b}px ${c}`;
});

const boxShadow = computed(() => {
  if (!borderOn.value) return "none";
  const c = glowColor.value;
  const s = glowSize.value;
  return `0 0 ${s}px ${c}, 0 0 ${s * 2}px ${c}, inset 0 0 ${Math.max(4, s / 2)}px ${c}`;
});

const previewStyle = computed(() => ({
  color: textColor.value,
  fontSize: `${size.value}px`,
  fontFamily: font.value,
  fontWeight: 700 as const,
  letterSpacing: "0.06em",
  textShadow: textShadow.value,
  border: borderOn.value ? `2px solid ${glowColor.value}` : "none",
  boxShadow: boxShadow.value,
  padding: borderOn.value ? "12px 22px" : "0",
  borderRadius: borderOn.value ? "10px" : "0",
}));

const cssText = computed(() => {
  const lines = [
    ".neon-stage {",
    `  background: ${bgColor.value};`,
    "}",
    ".neon-text {",
    `  font-size: ${size.value}px;`,
    `  font-family: ${font.value};`,
    `  color: ${textColor.value};`,
    `  text-shadow: ${textShadow.value};`,
    "  font-weight: bold;",
  ];
  if (borderOn.value) {
    lines.push(`  border: 2px solid ${glowColor.value};`);
    lines.push(`  box-shadow: ${boxShadow.value};`);
    lines.push("  padding: 12px 22px;");
    lines.push("  border-radius: 10px;");
    lines.push("  display: inline-block;");
  }
  if (pulse.value) {
    lines.push("  animation: neonPulse 1.6s ease-in-out infinite;");
  }
  lines.push("}");
  if (pulse.value) {
    lines.push("");
    lines.push("@keyframes neonPulse {");
    lines.push("  0%, 100% { opacity: 1; filter: brightness(1); }");
    lines.push("  50% { opacity: 0.72; filter: brightness(1.35); }");
    lines.push("}");
  }
  return lines.join("\n");
});

async function copy() {
  await copyWithToast(cssText.value, message, "已复制 CSS");
}

function onText(v: string) {
  text.value = v.slice(0, 20);
}
</script>

<template>
  <div class="page neon-page">
    <div class="work">
      <aside class="panel panel-pad controls">
        <section>
          <h3>效果类型</h3>
          <label class="row">
            <span>启用边框效果</span>
            <NSwitch v-model:value="borderOn" />
          </label>
        </section>

        <section>
          <h3>文字设置</h3>
          <label>
            文字内容 (1–20 字符)
            <NInput :value="text" maxlength="20" placeholder="NEON LIGHTS" @update:value="onText" />
          </label>
          <label>
            <span class="row"><span>字体大小</span><em>{{ size }}px</em></span>
            <NSlider v-model:value="size" :min="16" :max="120" :step="1" />
          </label>
          <label>
            字体
            <NSelect v-model:value="font" :options="fonts" />
          </label>
        </section>

        <section>
          <h3>颜色设置</h3>
          <label class="row">
            <span>文字颜色</span>
            <NColorPicker v-model:value="textColor" :show-alpha="false" size="small" style="width: 92px" />
          </label>
          <label class="row">
            <span>发光颜色</span>
            <NColorPicker v-model:value="glowColor" :show-alpha="false" size="small" style="width: 92px" />
          </label>
          <label class="row">
            <span>背景颜色</span>
            <NColorPicker v-model:value="bgColor" :show-alpha="false" size="small" style="width: 92px" />
          </label>
        </section>

        <section>
          <h3>发光效果</h3>
          <label>
            <span class="row"><span>发光大小</span><em>{{ glowSize }}px</em></span>
            <NSlider v-model:value="glowSize" :min="0" :max="40" :step="1" />
          </label>
          <label>
            <span class="row"><span>模糊程度</span><em>{{ blur }}px</em></span>
            <NSlider v-model:value="blur" :min="0" :max="40" :step="1" />
          </label>
        </section>

        <section>
          <h3>动画效果</h3>
          <div class="anim-btns">
            <NButton :type="!pulse ? 'primary' : 'default'" ghost @click="pulse = false">无动画</NButton>
            <NButton :type="pulse ? 'primary' : 'default'" ghost @click="pulse = true">脉动</NButton>
          </div>
        </section>
      </aside>

      <div class="preview-wrap">
        <div class="stage" :style="{ background: bgColor }">
          <div class="neon" :class="{ 'is-pulse': pulse }" :style="previewStyle">{{ text || "NEON" }}</div>
        </div>
        <p class="hint center">实时预览区域 — 调整左侧参数查看效果</p>
      </div>
    </div>

    <div>
      <div class="code-head">
        <h3>生成的 CSS 代码</h3>
        <NButton type="primary" size="small" @click="copy">复制 CSS</NButton>
      </div>
      <pre class="code mono">{{ cssText }}</pre>
    </div>
  </div>
</template>

<style scoped>
.work {
  display: grid;
  grid-template-columns: 300px minmax(0, 1fr);
  gap: 16px;
  align-items: stretch;
}
.controls {
  display: flex;
  flex-direction: column;
  gap: 16px;
}
.controls h3 {
  margin: 0 0 10px;
  font-size: 14px;
  padding-bottom: 8px;
  border-bottom: 1px solid var(--line);
}
.controls section label,
.controls section > .row {
  display: flex;
  flex-direction: column;
  gap: 6px;
  font-size: 13px;
  color: var(--muted);
  margin-bottom: 10px;
}
.row {
  display: flex !important;
  flex-direction: row !important;
  align-items: center;
  justify-content: space-between;
}
.row em {
  font-style: normal;
  color: #0ea5a4;
  font-size: 12px;
}
.anim-btns { display: flex; gap: 8px; }
.anim-btns :deep(.n-button) { flex: 1; }
.preview-wrap { min-width: 0; }
.stage {
  min-height: 360px;
  border-radius: 16px;
  display: grid;
  place-items: center;
  overflow: hidden;
  border: 1px solid var(--line);
}
.neon {
  max-width: 92%;
  text-align: center;
  word-break: break-word;
  line-height: 1.15;
}
.neon.is-pulse {
  animation: neonPulse 1.6s ease-in-out infinite;
}
.center { text-align: center; margin: 10px 0 0; }
.code-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 8px;
}
.code-head h3 { margin: 0; font-size: 15px; }
.code {
  margin: 0;
  padding: 18px 20px;
  border-radius: 14px;
  background: #1e2433;
  color: #d7deea;
  font-size: 13px;
  line-height: 1.65;
  overflow: auto;
  min-height: 140px;
}

@keyframes neonPulse {
  0%, 100% { opacity: 1; filter: brightness(1); }
  50% { opacity: 0.72; filter: brightness(1.35); }
}

@media (max-width: 960px) {
  .work { grid-template-columns: 1fr; }
}
</style>
