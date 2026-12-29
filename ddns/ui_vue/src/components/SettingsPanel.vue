<script setup lang="ts">
import { ref } from "vue";
import { NForm, NFormItem, NInputNumber, NSwitch, NInput, NButton, NSpace, NText, NDivider, useMessage } from "naive-ui";
import * as api from "@/api/client";
import { useAppStore } from "@/stores/app";

const props = defineProps<{ settings: Record<string, any> }>();
const emit = defineEmits<{ save: [data: Record<string, any>]; cancel: [] }>();
const message = useMessage();
const store = useAppStore();

const webPort = ref(props.settings.web_port ?? 8080);
const webBindLan = ref(props.settings.web_bind_lan ?? false);
const webAuth = ref(props.settings.web_auth ?? false);
const wasAuthEnabled = ref(props.settings.web_auth ?? false);
const webUsername = ref(props.settings.web_username ?? "admin");

const oldPassword = ref("");
const newPassword = ref("");
const confirmPassword = ref("");

const autoStartService = ref(props.settings.auto_start_service ?? true);
const minimizeToTray = ref(props.settings.minimize_to_tray ?? true);
const bootAutostart = ref(props.settings.boot_autostart ?? false);
const startMinimized = ref(props.settings.start_minimized ?? false);

const saving = ref(false);

async function handleSave() {
  const data: Record<string, any> = {
    web_port: webPort.value,
    web_bind_lan: webBindLan.value,
    web_auth: webAuth.value,
    web_username: webUsername.value || "admin",
    auto_start_service: autoStartService.value,
    minimize_to_tray: minimizeToTray.value,
    boot_autostart: bootAutostart.value,
    start_minimized: startMinimized.value,
  };

  const isFirstEnable = webAuth.value && !wasAuthEnabled.value;
  const isChangingPassword = webAuth.value && wasAuthEnabled.value && newPassword.value;

  saving.value = true;
  try {
    if (isFirstEnable) {
      if (newPassword.value) {
        if (newPassword.value !== confirmPassword.value) {
          message.error("两次输入的新密码不一致");
          saving.value = false;
          return;
        }
        if (newPassword.value.length < 4) {
          message.error("新密码不能少于 4 位");
          saving.value = false;
          return;
        }
        data.web_password = newPassword.value;
      }
    }

    await store.doSaveSettings(data);
    emit("save", data);

    if (isChangingPassword) {
      if (newPassword.value !== confirmPassword.value) {
        message.error("两次输入的新密码不一致");
        saving.value = false;
        return;
      }
      if (newPassword.value.length < 4) {
        message.error("新密码不能少于 4 位");
        saving.value = false;
        return;
      }
      if (!oldPassword.value) {
        message.error("请先输入当前密码");
        saving.value = false;
        return;
      }
      await api.changePassword(oldPassword.value, newPassword.value);
      message.success("密码修改成功");
      oldPassword.value = "";
      newPassword.value = "";
      confirmPassword.value = "";
    }

    if (isFirstEnable) {
      message.success("认证已启用，即将跳转到登录页");
      setTimeout(() => {
        store.doLogout();
      }, 1000);
    } else if (!isChangingPassword) {
      message.success("设置已保存");
    }
  } catch (e: any) {
    const detail = e?.response?.data?.detail;
    message.error(detail || "保存失败");
  } finally {
    saving.value = false;
  }
}
</script>

<template>
  <NForm label-placement="left" label-width="140">
    <!-- 服务设置（需重启） -->
    <NText depth="3" style="font-size:12px;letter-spacing:0.5px;margin-bottom:8px;display:block">服务设置</NText>
    <NFormItem label="Web 服务端口">
      <NInputNumber v-model:value="webPort" :min="1024" :max="65535" style="width:100%" />
      <template #feedback><NText depth="3">修改后需重启生效</NText></template>
    </NFormItem>
    <NFormItem label="允许局域网访问">
      <NSwitch v-model:value="webBindLan" />
      <template #feedback><NText depth="3">开启后同一网络下设备可访问，修改后需重启生效</NText></template>
    </NFormItem>

    <NDivider style="margin:12px 0" />

    <!-- 认证设置 -->
    <NText depth="3" style="font-size:12px;letter-spacing:0.5px;margin-bottom:8px;display:block">Web 认证</NText>
    <NFormItem label="启用 Web 认证">
      <NSwitch v-model:value="webAuth" />
      <template #feedback><NText depth="3">开启后访问 Web 界面需要登录</NText></template>
    </NFormItem>
    <template v-if="webAuth">
      <NFormItem label="用户名">
        <NInput v-model:value="webUsername" placeholder="admin" />
      </NFormItem>

      <template v-if="wasAuthEnabled">
        <NFormItem label="当前密码">
          <NInput v-model:value="oldPassword" type="password" placeholder="修改密码需验证" />
        </NFormItem>
      </template>
      <NFormItem label="新密码">
        <NInput v-model:value="newPassword" type="password" :placeholder="wasAuthEnabled ? '留空则不修改' : '留空则使用默认密码 admin'" />
      </NFormItem>
      <NFormItem label="确认新密码">
        <NInput v-model:value="confirmPassword" type="password" placeholder="再次输入新密码" />
      </NFormItem>
    </template>

    <NDivider style="margin:12px 0" />

    <!-- 其他设置 -->
    <NText depth="3" style="font-size:12px;letter-spacing:0.5px;margin-bottom:8px;display:block">其他设置</NText>
    <NFormItem label="自动运行服务">
      <NSwitch v-model:value="autoStartService" />
    </NFormItem>
    <NFormItem label="开机自启">
      <NSwitch v-model:value="bootAutostart" />
      <template #feedback><NText depth="3">写入 Windows 启动项，登录后自动运行</NText></template>
    </NFormItem>
    <NFormItem label="启动时最小化">
      <NSwitch v-model:value="startMinimized" />
      <template #feedback><NText depth="3">配合托盘使用，启动后不弹出主窗口</NText></template>
    </NFormItem>
    <NFormItem label="关闭到托盘">
      <NSwitch v-model:value="minimizeToTray" />
    </NFormItem>
  </NForm>
  <NSpace justify="end" style="margin-top:20px">
    <NButton secondary @click="$emit('cancel')">取消</NButton>
    <NButton type="primary" @click="handleSave" :loading="saving">保存</NButton>
  </NSpace>
</template>
