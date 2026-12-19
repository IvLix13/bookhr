<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { useBodyScrollLock } from '@/composables/useBodyScrollLock'
import { useFocusTrap } from '@/composables/useFocusTrap'
import { useAuthStore } from '@/stores/auth'
import Exit from '@/components/icons/Exit.vue'

const emit = defineEmits<{ close: [] }>()
const auth = useAuthStore()
const router = useRouter()
const dialog = ref<HTMLElement | null>(null)
const busy = ref(false)
const failed = ref(false)
const returnUrl = getReturnUrl(import.meta.env.VITE_RETURN_APP_URL)
useBodyScrollLock()
const { activate } = useFocusTrap(dialog, () => true)
onMounted(activate)

function getReturnUrl(value?: string) {
  if (!value?.trim()) return null
  try {
    const url = new URL(value)
    if (!['https:', 'http:'].includes(url.protocol) || url.username || url.password) return null
    return url.href
  } catch {
    return null
  }
}

async function logout() {
  if (busy.value) return
  busy.value = true
  failed.value = false
  try {
    await auth.logout()
    await router.replace({ name: 'login' })
  } catch {
    failed.value = true
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <div class="logout-overlay" @click.self="!busy && emit('close')" @keydown.esc.stop.prevent="!busy && emit('close')">
    <section ref="dialog" class="modal card" role="dialog" aria-modal="true" aria-labelledby="logout-title"
      :aria-busy="busy" tabindex="-1">
      <h2 id="logout-title">Выход из BookHR</h2>
      <p v-if="returnUrl">При возврате в приложение сеанс BookHR останется активным.</p>
      <p v-else>Адрес приложения для возврата пока не настроен.</p>
      <p v-if="failed" class="error" role="alert">Не удалось завершить сеанс. Попробуйте ещё раз.</p>
      <button class="btn" type="button" :disabled="busy" @click="logout">
        <Exit :size="20" />{{ busy ? 'Завершаем сеанс…' : 'Выйти из учётной записи' }}
      </button>
      <a v-if="returnUrl && !busy" class="btn ghost" :href="returnUrl" referrerpolicy="no-referrer">
        Вернуться в приложение
      </a>
      <button v-else class="btn ghost" type="button" disabled>Вернуться в приложение</button>
    </section>
  </div>
</template>

<style scoped>
.logout-overlay {
  position: fixed; inset: 0; z-index: 3100; display: grid; place-items: center;
  padding: 16px; background: rgb(12 16 24 / 40%);
}
.modal {
  width: min(390px, 100%); min-width: 0; padding: 24px; text-align: center;
  display: flex; flex-direction: column; gap: 12px;
}
h2 { margin: 0; font-size: 20px; line-height: 28px; }
p { margin: 0 0 8px; color: var(--muted); line-height: 20px; }
.error { color: var(--danger); }
.btn { display: flex; align-items: center; justify-content: center; gap: 8px; min-height: 44px; font: inherit; font-weight: 600; }
@media (max-width: 380px) { .modal { padding: 16px; } .btn { padding-inline: 8px; } }
</style>
