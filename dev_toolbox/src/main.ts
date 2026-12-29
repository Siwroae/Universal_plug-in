import { createApp } from "vue";
import { createPinia } from "pinia";
import App from "./App.vue";
import { router } from "./router";
import { hydratePersist } from "./utils/persist";
import "./styles/global.css";

void hydratePersist().then(() => {
  createApp(App).use(createPinia()).use(router).mount("#app");
});
