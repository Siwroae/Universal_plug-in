import { defineStore } from "pinia";
import { computed, ref, watch } from "vue";
import { persistGet, persistSet } from "../utils/persist";

const KEY = "devtoolbox.favorites";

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

export const useFavoritesStore = defineStore("favorites", () => {
  const ids = ref<string[]>(load());

  watch(ids, (v) => {
    try {
      persistSet(KEY, JSON.stringify(v));
    } catch {
      /* ignore */
    }
  }, { deep: true });

  function has(id: string) {
    return ids.value.includes(id);
  }

  function toggle(id: string) {
    if (!id) return;
    if (has(id)) ids.value = ids.value.filter((x) => x !== id);
    else ids.value = [id, ...ids.value];
  }

  const list = computed(() => ids.value);

  return { ids, list, has, toggle };
});
