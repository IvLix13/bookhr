<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { postLoginNavigation } from '@/router/access'
import { useAuthStore } from '@/stores/auth'
import { localizeApiMessage } from '@/utils/labels'
import { api } from '@/api/client'

const auth = useAuthStore()
const router = useRouter()
const route = useRoute()
const username = ref('')
const password = ref('')
const error = ref('')
const submitting = ref(false)
const configLoading = ref(true)
const configFailed = ref(false)
const ssoEnabled = ref(false)
const showLocalLogin = ref(false)

const ssoErrors: Record<string, string> = {
  denied: 'Вход запрещён. Проверьте доступ к приложению у администратора.',
  failed: 'Не удалось завершить вход через SSO. Попробуйте ещё раз.',
  unavailable: 'Сервис SSO временно недоступен. Попробуйте позже.',
}
if (typeof route.query.sso_error === 'string') {
  error.value = ssoErrors[route.query.sso_error] ?? ssoErrors.failed ?? ''
}

async function loadConfig() {
  configLoading.value = true
  if (configFailed.value) error.value = ''
  configFailed.value = false
  try {
    ssoEnabled.value = (await api.authConfig()).sso_enabled
  } catch {
    configFailed.value = true
    error.value = 'Не удалось загрузить параметры входа.'
  } finally {
    configLoading.value = false
  }
}
onMounted(loadConfig)

function startSso() {
  const params = new URLSearchParams()
  if (typeof route.query.redirect === 'string') params.set('next', route.query.redirect)
  window.location.assign(`/api/auth/sso/login?${params}`)
}

async function submit() {
  error.value = ''
  submitting.value = true
  try {
    await auth.login(username.value, password.value)
    await router.replace(
      postLoginNavigation(auth, route.query.redirect as string | undefined),
    )
  } catch (err) {
    const message = err instanceof Error ? err.message : undefined
    error.value = localizeApiMessage(message)
  } finally {
    submitting.value = false
  }
}
</script>

<template>
  <div class="login-page">
    <div class="card login-card">
      <h1>Учет кадровых событий</h1>
      <p>Вход в систему</p>
      <p v-if="configLoading">Загрузка…</p>
      <p v-if="error" class="error" role="alert">{{ error }}</p>
      <button v-if="configFailed" class="btn" type="button" @click="loadConfig">Повторить</button>
      <template v-if="!configLoading && !configFailed">
        <button v-if="ssoEnabled" class="btn" type="button" @click="startSso">Войти через SSO</button>
        <button v-if="ssoEnabled" class="local-toggle" type="button" :aria-expanded="showLocalLogin" @click="showLocalLogin = !showLocalLogin">
          Локальный администратор
        </button>
        <form v-if="!ssoEnabled || showLocalLogin" class="login-form" @submit.prevent="submit">
          <label>
            Логин
            <input v-model="username" autocomplete="username" required />
          </label>
          <label>
            Пароль
            <input v-model="password" type="password" autocomplete="current-password" required />
          </label>
          <button class="btn" type="submit" :disabled="submitting">
            {{ submitting ? 'Вход...' : 'Войти' }}
          </button>
        </form>
      </template>
    </div>
  </div>
</template>

<style scoped>
.login-page {
  min-height: 100vh;
  display: grid;
  place-items: center;
  padding: 1rem;
}

.login-card {
  width: min(420px, 100%);
  padding: 2rem;
  display: grid;
  gap: 1rem;
}

.login-form {
  display: grid;
  gap: 1rem;
}

.local-toggle {
  background: transparent;
  border: 0;
  color: inherit;
  text-decoration: underline;
  cursor: pointer;
}

label {
  display: grid;
  gap: 0.35rem;
}

input {
  border: 1px solid var(--border);
  border-radius: var(--radius-md);
  padding: 0.75rem 0.9rem;
}

.error {
  color: var(--danger);
  margin: 0;
}
</style>
