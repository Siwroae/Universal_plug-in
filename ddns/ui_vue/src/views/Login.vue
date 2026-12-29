<script setup lang="ts">
import { ref } from "vue";
import { NCard, NForm, NFormItem, NInput, NButton, NText, NIcon, NAlert } from "naive-ui";
import { LockClosedOutline } from "@vicons/ionicons5";
import { useAppStore } from "@/stores/app";

const store = useAppStore();
const username = ref("");
const password = ref("");
const error = ref("");
const submitting = ref(false);

function resolveLoginError(e: unknown, result?: { success?: boolean; message?: string }): string {
  if (result && result.success === false) {
    return result.message || "登录失败，请检查用户名和密码";
  }
  const err = e as { response?: { status?: number; data?: { detail?: string } }; message?: string; code?: string };
  const status = err.response?.status;
  const detail = err.response?.data?.detail;

  if (status === 401) return "用户名或密码不正确，请重新输入";
  if (status === 400 && typeof detail === "string") return detail;
  if (status === 403) return "当前账号无权访问，请联系管理员";
  if (status === 429) return "登录尝试过于频繁，请稍后再试";
  if (status && status >= 500) return "服务暂时不可用，请稍后重试";
  if (!err.response) {
    if (err.code === "ECONNABORTED") return "连接超时，请确认 DDNS 服务是否正在运行";
    return "无法连接服务，请确认 DDNS 是否已启动且端口可访问";
  }
  return typeof detail === "string" ? detail : "登录失败，请稍后重试";
}

async function handleLogin() {
  if (submitting.value) return;

  error.value = "";
  const user = username.value.trim();
  const pass = password.value;

  if (!user && !pass) {
    error.value = "请输入用户名和密码";
    return;
  }
  if (!user) {
    error.value = "请输入用户名";
    return;
  }
  if (!pass) {
    error.value = "请输入密码";
    return;
  }

  submitting.value = true;
  try {
    const result = await store.doLogin(user, pass);
    if (!result?.success) {
      error.value = resolveLoginError(null, result);
    }
  } catch (e: unknown) {
    error.value = resolveLoginError(e);
  } finally {
    submitting.value = false;
  }
}
</script>

<template>
  <div class="login-wrapper">
    <div class="login-glow" aria-hidden="true" />
    <NCard class="login-card" :bordered="false">
      <div class="login-header">
        <div class="login-badge">
          <NIcon size="28"><LockClosedOutline /></NIcon>
        </div>
        <NText class="login-title">Dynamic DDNS</NText>
        <NText class="login-desc">登录后管理域名动态解析</NText>
      </div>
      <NForm @submit.prevent="handleLogin">
        <NFormItem :show-label="false" :show-feedback="false">
          <NInput
            v-model:value="username"
            placeholder="用户名"
            size="large"
            :disabled="submitting"
            autocomplete="username"
            @keyup.enter="handleLogin"
          />
        </NFormItem>
        <NFormItem :show-label="false" :show-feedback="false" style="margin-top:12px">
          <NInput
            v-model:value="password"
            type="password"
            show-password-on="click"
            placeholder="密码"
            size="large"
            :disabled="submitting"
            autocomplete="current-password"
            @keyup.enter="handleLogin"
          />
        </NFormItem>
        <NAlert
          v-if="error"
          type="error"
          :bordered="false"
          class="login-alert"
          :show-icon="true"
        >
          {{ error }}
        </NAlert>
        <NButton
          type="primary"
          block
          size="large"
          class="login-btn"
          :loading="submitting"
          :disabled="submitting"
          attr-type="submit"
          @click="handleLogin"
        >
          {{ submitting ? "登录中…" : "登录" }}
        </NButton>
      </NForm>
    </NCard>
  </div>
</template>

<style scoped>
.login-wrapper {
  min-height: 100vh;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 24px;
  position: relative;
  overflow: hidden;
}
.login-glow {
  position: absolute;
  width: 420px;
  height: 420px;
  border-radius: 50%;
  background: radial-gradient(circle, rgba(20, 184, 166, 0.28), transparent 68%);
  filter: blur(10px);
  animation: float-glow 6s ease-in-out infinite;
}
.login-card {
  width: 380px;
  position: relative;
  z-index: 1;
  padding: 10px 6px 6px;
  border-radius: 20px !important;
  background: rgba(255, 255, 255, 0.88) !important;
  border: 1px solid var(--ddns-border) !important;
  box-shadow: 0 18px 50px rgba(19, 45, 70, 0.1);
  backdrop-filter: blur(18px);
  animation: rise-in 0.45s ease both;
}
.login-header {
  text-align: center;
  margin-bottom: 22px;
}
.login-badge {
  width: 56px;
  height: 56px;
  margin: 0 auto 12px;
  border-radius: 18px;
  display: grid;
  place-items: center;
  color: #fff;
  background: linear-gradient(145deg, #14b8a6, #0f766e);
  box-shadow: 0 10px 24px rgba(15, 118, 110, 0.28);
}
.login-title {
  display: block;
  font-size: 22px;
  font-weight: 700;
  letter-spacing: -0.03em;
  color: var(--ddns-text);
}
.login-desc {
  display: block;
  margin-top: 6px;
  font-size: 13px;
  color: var(--ddns-muted);
}
.login-alert {
  margin: 12px 0 4px;
}
.login-btn {
  margin-top: 16px;
}
@keyframes float-glow {
  0%, 100% { transform: translateY(0); }
  50% { transform: translateY(-12px); }
}
@keyframes rise-in {
  from { opacity: 0; transform: translateY(12px); }
  to { opacity: 1; transform: none; }
}
</style>
