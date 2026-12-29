import { createRouter, createWebHashHistory } from "vue-router";
import Home from "@/views/Home.vue";
import ToolView from "@/views/ToolView.vue";

export const router = createRouter({
  history: createWebHashHistory(),
  routes: [
    { path: "/", name: "home", component: Home },
    { path: "/tool/:id", name: "tool", component: ToolView },
  ],
  scrollBehavior() {
    return { top: 0 };
  },
});
