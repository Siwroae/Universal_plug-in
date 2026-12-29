<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from "vue";
import { jsonType, previewValue, type DiffKind } from "@/utils/json";
import { copyWithToast } from "@/utils/clipboard";
import { useMessage } from "naive-ui";

defineOptions({ name: "JsonTree" });

const props = defineProps<{
  value: unknown;
  name?: string;
  path?: string;
  depth?: number;
  kinds?: Record<string, DiffKind>;
  side?: "left" | "right";
  expandAll?: boolean;
}>();

const message = useMessage();
const type = computed(() => jsonType(props.value));
const path = computed(() => props.path || props.name || "$");
const keyLabel = computed(() => props.name || "root");
const kind = computed<DiffKind>(() => props.kinds?.[path.value] || "same");
const hasDiffChild = computed(() => {
  if (!props.kinds) return false;
  const p = path.value;
  return Object.keys(props.kinds).some((k) => k !== p && (k.startsWith(`${p}.`) || k.startsWith(`${p}[`)));
});
const open = ref((props.depth ?? 0) < 2 || hasDiffChild.value || props.expandAll === true);
watch(hasDiffChild, (v) => { if (v) open.value = true; });
watch(() => props.expandAll, (v) => {
  if (v === true) open.value = true;
  else if (v === false) open.value = (props.depth ?? 0) < 1;
});

const entries = computed(() => {
  if (Array.isArray(props.value)) return props.value.map((v, i) => [String(i), v] as const);
  if (props.value && typeof props.value === "object") return Object.entries(props.value as object);
  return [];
});
const expandable = computed(() => type.value === "object" || type.value === "array");

const rowKind = computed(() => {
  const k = kind.value;
  if (k === "same") return "";
  if (props.side === "left" && k === "added") return "";
  if (props.side === "right" && k === "removed") return "";
  return k;
});

const menuOpen = ref(false);
const keyEl = ref<HTMLElement | null>(null);
const menuEl = ref<HTMLElement | null>(null);
const menuStyle = ref<Record<string, string>>({});

function closeMenu() {
  menuOpen.value = false;
}

function placeMenu() {
  const el = keyEl.value;
  if (!el) return;
  const rect = el.getBoundingClientRect();
  const menuWidth = 120;
  const menuHeight = 76;
  const left = Math.min(rect.left, window.innerWidth - menuWidth - 8);
  const below = rect.bottom + 4;
  const top = below + menuHeight > window.innerHeight - 8
    ? Math.max(8, rect.top - menuHeight - 4)
    : below;
  menuStyle.value = {
    position: "fixed",
    top: `${Math.round(top)}px`,
    left: `${Math.round(Math.max(8, left))}px`,
    zIndex: "4000",
  };
}

async function toggleMenu(e: Event) {
  e.stopPropagation();
  if (menuOpen.value) {
    closeMenu();
    return;
  }
  menuOpen.value = true;
  await nextTick();
  placeMenu();
}

function valueText() {
  return typeof props.value === "string" ? props.value : JSON.stringify(props.value);
}

async function copyPath(e: Event) {
  e.stopPropagation();
  closeMenu();
  await copyWithToast(path.value, message, "已复制路径");
}

async function copyValue(e?: Event) {
  e?.stopPropagation();
  closeMenu();
  await copyWithToast(valueText() ?? "", message, "已复制值");
}

async function copyKey(e?: Event) {
  e?.stopPropagation();
  closeMenu();
  await copyWithToast(keyLabel.value, message, "已复制 key");
}

function onDocPointerDown(e: Event) {
  if (!menuOpen.value) return;
  const t = e.target as Node | null;
  if (keyEl.value && t && keyEl.value.contains(t)) return;
  if (menuEl.value && t && menuEl.value.contains(t)) return;
  closeMenu();
}

function onKeydown(e: KeyboardEvent) {
  if (e.key === "Escape") closeMenu();
}

function onResize() {
  if (!menuOpen.value) return;
  placeMenu();
}

onMounted(() => {
  document.addEventListener("pointerdown", onDocPointerDown, true);
  document.addEventListener("keydown", onKeydown);
  window.addEventListener("resize", onResize);
  // 故意不在 scroll 时关闭：大 JSON 滚动时菜单保持固定，避免下拉框消失
});
onBeforeUnmount(() => {
  document.removeEventListener("pointerdown", onDocPointerDown, true);
  document.removeEventListener("keydown", onKeydown);
  window.removeEventListener("resize", onResize);
});
</script>

<template>
  <div class="tree-block">
    <div class="tree-row" :class="rowKind">
      <button v-if="expandable" class="twist" type="button" @click="open = !open">{{ open ? "▾" : "▸" }}</button>
      <span v-else class="twist ghost">•</span>
      <button
        ref="keyEl"
        class="tree-key"
        type="button"
        title="点击选择复制 key 或值"
        aria-haspopup="menu"
        :aria-expanded="menuOpen"
        @click="toggleMenu"
      >{{ keyLabel }}</button>
      <Teleport to="body">
        <div
          v-if="menuOpen"
          ref="menuEl"
          class="json-copy-menu"
          role="menu"
          :style="menuStyle"
          @pointerdown.stop
        >
          <button type="button" role="menuitem" @click="copyKey">复制 key</button>
          <button type="button" role="menuitem" @click="copyValue()">复制值</button>
        </div>
      </Teleport>
      <span class="tree-type">{{ type }}</span>
      <span
        v-if="!expandable || !open"
        class="tree-val"
        :class="type"
        title="点击复制值"
        @click="copyValue"
      >{{ previewValue(value) }}</span>
      <button class="path" type="button" title="点击复制路径" @click="copyPath">{{ path }}</button>
    </div>
    <div v-if="expandable && open" class="tree-children">
      <JsonTree
        v-for="[k, v] in entries"
        :key="k"
        :name="k"
        :value="v"
        :path="Array.isArray(value) ? `${path}[${k}]` : `${path}.${k}`"
        :depth="(depth || 0) + 1"
        :kinds="kinds"
        :side="side"
        :expand-all="expandAll"
      />
    </div>
  </div>
</template>

<style scoped>
.tree-block { min-width: 0; }
.tree-children { margin-left: 18px; border-left: 1px dashed rgba(27, 36, 48, 0.12); padding-left: 8px; }
.twist {
  width: 18px;
  border: 0;
  background: transparent;
  cursor: pointer;
  color: #98a2b3;
}
.twist.ghost { cursor: default; opacity: .45; }
.path {
  margin-left: auto;
  color: #b8c0cc;
  font-size: 11px;
  border: 0;
  background: transparent;
  cursor: pointer;
  font-family: inherit;
  padding: 0;
}
.path:hover { color: #e8a317; text-decoration: underline; }
.tree-key {
  border: 0;
  background: transparent;
  padding: 0;
  color: inherit;
  font: inherit;
  cursor: pointer;
  flex-shrink: 0;
}
.tree-key:hover, .tree-val:hover { text-decoration: underline; }
.tree-val { cursor: pointer; }
.tree-row {
  padding: 2px 6px;
  border-radius: 6px;
  display: flex;
  gap: 8px;
  align-items: flex-start;
  position: relative;
}
.tree-row.added { background: #ecfdf3; }
.tree-row.removed { background: #fef3f2; }
.tree-row.changed { background: #fffbeb; }
</style>

<style>
.json-copy-menu {
  min-width: 108px;
  padding: 4px;
  border-radius: 10px;
  border: 1px solid rgba(27, 36, 48, 0.08);
  background: #fffdf8;
  box-shadow: 0 10px 24px rgba(18, 38, 58, 0.12);
  display: flex;
  flex-direction: column;
  gap: 2px;
}
.json-copy-menu button {
  border: 0;
  background: transparent;
  text-align: left;
  padding: 6px 10px;
  border-radius: 8px;
  cursor: pointer;
  color: #1b2430;
  font: inherit;
  font-size: 12px;
  white-space: nowrap;
}
.json-copy-menu button:hover {
  background: rgba(232, 163, 23, 0.14);
  color: #9a6b00;
}
</style>
