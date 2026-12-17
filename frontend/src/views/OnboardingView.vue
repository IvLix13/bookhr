<script setup lang="ts">
import { useRouter, useRoute } from 'vue-router'
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { api } from '@/api/client'
import { normalizeError } from '@/api/errors'
import { useAuthStore } from '@/stores/auth'
import OnboardingPlanCard from '@/components/OnboardingPlanCard.vue'
import { moscowToday, sortOnboardingColumns } from '@/utils/onboarding'
import OnboardingPlanModal from '@/components/OnboardingPlanModal.vue'
import OnboardingColumnsModal from '@/components/OnboardingColumnsModal.vue'
import type { OnboardingColumn, OnboardingPlan } from '@/types/onboarding'

import Search from '@/components/icons/Search.vue'
import Edit from '@/components/icons/Edit.vue'
import Download from '@/components/icons/Download.vue'
import Refresh from '@/components/icons/Refresh.vue'

const router = useRouter()
const route = useRoute()
const auth = useAuthStore()
const departmentMissing = computed(() => auth.user?.role === 'viewer' && auth.user.calendar_access?.available === false)
const today = ref(moscowToday())
const selectedPlanId = ref<number | null>(null)
const columns = ref<OnboardingColumn[]>([])
const visibleColumns = computed(() => sortOnboardingColumns(columns.value.filter(c => !c.is_archived)))
const plans = ref<OnboardingPlan[]>([])
const page = ref(1)
const pages = ref(0)
const total = ref(0)
const query = ref('')
const loading = ref(false)
const error = ref('')
const showColumns = ref(false)
const exporting = ref(false)
const exportError = ref('')
let requestId = 0
async function load() {
  const id = ++requestId
  loading.value = true
  error.value = ''
  try {
    const [structure, data] = await Promise.all([api.onboardingColumns(), api.onboardingPlans({ page: page.value, per_page: 25, q: query.value })])
    if (id !== requestId) return
    columns.value = structure
    if (page.value > data.pages && page.value > 1) { page.value = Math.max(1, data.pages); await load(); return }
    plans.value = data.items
    total.value = data.total
    pages.value = data.pages
  } catch (err) { if (id === requestId) error.value = normalizeError(err) }
  finally { if (id === requestId) loading.value = false }
}
function search() { page.value = 1; void load() }
function changePage(delta: number) { page.value += delta; void load() }
function deleted() { selectedPlanId.value = null; void load() }
async function downloadExcel() {
  exporting.value = true
  exportError.value = ''
  try {
    await api.downloadOnboarding()
  } catch (err) {
    exportError.value = normalizeError(err)
  } finally {
    exporting.value = false
  }
}
let dayTimer: ReturnType<typeof setInterval>
onMounted(() => { if (route?.query?.plan) selectedPlanId.value = Number(route.query.plan); void load(); dayTimer = setInterval(() => { today.value = moscowToday() }, 60000) })
onUnmounted(() => clearInterval(dayTimer))
</script>

<template>
  <section class="card onboarding-page">
    <header><h2>План работы ввода в должность</h2></header>
    <div class="toolbar">
      <form @submit.prevent="search"><input v-model="query" aria-label="Поиск планов" placeholder="ФИО (от 2 символов)" /><button class="btn" :disabled="loading" style="display: flex; align-items: center; gap: 5px;"><Search></Search> Найти</button></form>
      <button class="btn secondary" :disabled="departmentMissing" @click="router.push({ name: 'onboarding-create' })">+ Создать план</button>
      <button v-if="auth.canEdit()" class="btn secondary" @click="showColumns = !showColumns" style="display: flex; align-items: center; gap: 5px;"><Edit></Edit> Настроить этапы</button>
      <button v-if="auth.canEdit()" class="btn secondary" :disabled="exporting" @click="downloadExcel" style="display: flex; align-items: center; gap: 5px;"><Download></Download> {{ exporting ? 'Скачивание…' : 'Скачать Excel' }}</button>
      <button class="btn secondary" :disabled="loading" @click="load" style="display: flex; align-items: center; gap: 5px;"><Refresh></Refresh> Обновить</button>
    </div>
    <p v-if="exportError" role="alert" class="error">{{ exportError }}</p>
    <OnboardingColumnsModal v-if="showColumns && auth.canEdit()" :columns="columns" :refreshing="loading" :refresh-error="error" @changed="load" @close="showColumns = false" />
    <p v-if="error" role="alert" class="error">{{ error }} <button class="btn secondary" @click="load">Повторить</button></p>
    <p v-if="loading" role="status">Загрузка…</p>
    <template v-if="!error || plans.length">
      <p v-if="!plans.length && !loading">{{ departmentMissing ? 'Не удалось определить ваш отдел. Обратитесь к администратору.' : 'Планы не найдены.' }}</p>
      <div v-if="plans.length" class="plan-list" aria-label="Планы работы ввода в должность" :aria-busy="loading">
        <OnboardingPlanCard v-for="plan in plans" :key="plan.id" :plan="plan" :columns="visibleColumns" :today="today" @open="selectedPlanId = plan.id" />
      </div>
      <footer class="toolbar"><span>Всего: {{ total }}</span><button class="btn secondary" :disabled="page <= 1" @click="changePage(-1)">Назад</button><span>{{ page }} / {{ pages || 1 }}</span><button class="btn secondary" :disabled="page >= pages" @click="changePage(1)">Далее</button></footer>
    </template>
    <OnboardingPlanModal v-if="selectedPlanId !== null" :key="selectedPlanId" :plan-id="selectedPlanId" :columns="visibleColumns" :today="today" @close="selectedPlanId = null" @changed="load" @deleted="deleted" />
  </section>
</template>

<style scoped>
.onboarding-page { padding: 1.25rem; min-width: 0; }
header h2 { margin: 0; } header p { color: var(--muted); margin: .4rem 0 0; }
.toolbar, form, li { display: flex; gap: .6rem; align-items: center; flex-wrap: wrap; }
.toolbar { margin: 1rem 0; }
.toolbar input { border: 1px solid var(--border); border-radius: 8px; padding: .65rem .8rem; min-width: 0; }
.plan-list { display: grid; gap: 1rem; }
.error { color: var(--danger); }
@media (max-width: 640px) { .onboarding-page { padding: .8rem; } .toolbar form { width: 100%; } .toolbar input { flex: 1; width: 120px; } }
</style>
