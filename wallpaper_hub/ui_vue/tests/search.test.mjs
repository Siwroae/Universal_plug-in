// npm test：使用真实 Pinia store 和可控制的本地响应，禁止联网。
import { test } from "node:test";
import assert from "node:assert/strict";
import axios from "axios";
import { createPinia, setActivePinia } from "pinia";
import { createServer } from "vite";

test("快源先显示，切类丢弃旧响应，翻页和下载不受未提交的输入影响", async t => {
  const pending = [];
  const previous = axios.defaults.adapter;
  axios.defaults.adapter = config => new Promise(resolve => {
    pending.push({ body: JSON.parse(config.data), url: config.url, reply: data => resolve({ data, status: 200, config }) });
  });
  t.after(() => { axios.defaults.adapter = previous; });
  const vite = await createServer({
    server: { middlewareMode: true, hmr: false, watch: null },
    optimizeDeps: { noDiscovery: true },
  });
  t.after(() => vite.close());
  setActivePinia(createPinia());
  const { useAppStore } = await vite.ssrLoadModule("/src/stores/app.ts");
  const store = useAppStore();
  store.config = { sources: ["met", "cleveland"] };
  store.categories = [{ id: "cat", name: "猫" }, { id: "dog", name: "狗" }];
  const page = (category, id) => ({
    items: [{ source: "met", id, category, url: `https://example.org/${id}` }],
    last_page: 2, errors: [],
  });
  store.categoryId = "cat";
  const first = store.search();
  assert.equal(pending.length, 2);
  pending[0].reply(page("cat", "1"));
  await new Promise(resolve => setImmediate(resolve));
  assert.equal(store.items[0].id, "1");
  assert.equal(store.loading, true);
  store.categoryId = "dog";
  store.query = "snow";
  const second = store.search();
  assert.equal(store.items.length, 0);
  pending[1].reply(page("cat", "2"));
  pending[2].reply(page("dog", "3"));
  pending[3].reply({items: [], last_page: 1, errors: ["模拟超时"]});
  await Promise.all([first, second]);
  assert.deepEqual(store.items.map(i => i.id), ["3"]);
  assert.equal(store.errors.length, 1);
  store.query = "还没提交";
  const next = store.loadMore();
  assert.equal(pending[4].body.query, "snow");
  pending[4].reply(page("dog", "4"));
  pending[5].reply(page("dog", "4"));
  await next;
  assert.deepEqual(store.items.map(i => i.id), ["3", "4"]);
  store.saveCategory = "cat";
  const download = store.downloadOne(store.items[0]);
  assert.equal(pending[6].body.category_name, "猫");
  pending[6].reply({ busy: false, finish_id: 0 });
  await download;
});
