import { defineStore } from "pinia";
import { computed, ref, watch } from "vue";
import { persistGet, persistSet } from "../utils/persist";

const KEY = "devtoolbox.recents";
const MAX = 12;

function load(): string[] {
  try {
    const raw = persistGet(KEY);
    if (!raw) return [];
    const arr = JSON.parse(raw);
    return Array.isArray(arr) ? arr.filter((x) => typeof x === "string") : [];
  } catch {
    return [];
  }
}

export const useRecentsStore = defineStore("recents", () => {
  const ids = ref<string[]>(load());

  watch(ids, (v) => {
    try {
      persistSet(KEY, JSON.stringify(v));
    } catch {
      /* ignore */
    }
  }, { deep: true });

  function push(id: string) {
    if (!id) return;
    ids.value = [id, ...ids.value.filter((x) => x !== id)].slice(0, MAX);
  }

  function clear() {
    ids.value = [];
  }

  const list = computed(() => ids.value);

  return { ids, list, push, clear };
});
