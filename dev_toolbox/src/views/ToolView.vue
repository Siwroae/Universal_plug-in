<script setup lang="ts">
import { computed, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import { NButton, NEmpty, NIcon } from "naive-ui";
import { Star, StarOutline } from "@vicons/ionicons5";
import { getTool } from "@/data/catalog";
import { toolProps, toolRegistry } from "@/tools/registry";
import { useRecentsStore } from "@/stores/recents";
import { useFavoritesStore } from "@/stores/favorites";
import { useSearchStore } from "@/stores/search";

const route = useRoute();
const router = useRouter();
const recents = useRecentsStore();
const favorites = useFavoritesStore();
const search = useSearchStore();
const tool = computed(() => getTool(String(route.params.id || "")));
const comp = computed(() => (tool.value ? toolRegistry[tool.value.id] : null));
const fav = computed(() => (tool.value ? favorites.has(tool.value.id) : false));

watch(
  () => tool.value?.id,
  (id) => {
    if (id) {
      recents.push(id);
      search.q = "";
    }
  },
  { immediate: true },
);
</script>

<template>
  <div v-if="tool && comp" class="page">
    <div class="page-head head-row">
      <div>
        <h1>{{ tool.name }}</h1>
        <p>{{ tool.desc }}</p>
      </div>
      <NButton quaternary circle :title="fav ? '取消收藏' : '收藏'" @click="favorites.toggle(tool.id)">
        <template #icon>
          <NIcon :component="fav ? Star : StarOutline" :color="fav ? '#e8a317' : undefined" />
        </template>
      </NButton>
    </div>
    <component :is="comp" :key="tool.id" v-bind="toolProps(tool.id)" />
  </div>
  <div v-else class="panel panel-pad empty-wrap">
    <NEmpty description="未找到该工具">
      <template #extra>
        <NButton @click="router.push('/')">回到首页</NButton>
      </template>
    </NEmpty>
  </div>
</template>

<style scoped>
.head-row {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 12px;
}
.empty-wrap { margin-top: 40px; }
</style>
