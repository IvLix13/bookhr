<script setup lang="ts">
import { onMounted, onUnmounted, ref } from 'vue'
import { api } from '@/api/client'
import { fetchAllPages } from '@/api/fetchAllPages'
import { normalizeError } from '@/api/errors'
import OnboardingDialog from './OnboardingDialog.vue'
import type { Employee, Paginated } from '@/types'
import type { OnboardingPlan } from '@/types/onboarding'
const emit = defineEmits<{ close: []; created: [plan: OnboardingPlan] }>()
const query = ref('')
const employees = ref<Employee[]>([])
const loading = ref(false)
const adding = ref(false)
const error = ref('')
let requestId = 0
let alive = true
async function search() {
  if (adding.value) return
  const id = ++requestId
  loading.value = true
  error.value = ''
  try {
    const data = await fetchAllPages(
      params => api.employees(params) as Promise<Paginated<Employee>>,
      { q: query.value, active_only: false },
      () => alive && id === requestId,
    )
    if (!data || !alive || id !== requestId) return
    employees.value = data.items
  } catch (err) { if (alive && id === requestId) error.value = normalizeError(err) }
  finally { if (alive && id === requestId) loading.value = false }
}
async function add(employee: Employee) {
  if (adding.value || loading.value) return
  adding.value = true
  error.value = ''
  try { const plan = await api.createOnboardingPlan(employee.id); if (alive) emit('created', plan) }
  catch (err) { if (alive) error.value = normalizeError(err) }
  finally { adding.value = false }
}
onMounted(() => search())
onUnmounted(() => { alive = false; requestId++ })
</script>

<template>
  <OnboardingDialog title="Добавить сотрудника в план" :busy="adding" @close="emit('close')">
    <form @submit.prevent="search()"><input v-model="query" :disabled="adding" aria-label="Поиск сотрудника" placeholder="ФИО (от 2 символов)" /><button class="btn" :disabled="loading || adding">Найти сотрудника</button></form>
    <p v-if="error" role="alert" class="error">{{ error }}</p>
    <p v-if="loading" role="status">Поиск…</p>
    <template v-else>
      <ul><li v-for="employee in employees" :key="employee.id"><span>{{ employee.full_name }} {{ employee.status === 'dismissed' ? '(уволен)' : '' }}</span><button class="btn secondary" :disabled="adding" @click="add(employee)">Создать план</button></li></ul>
      <p v-if="!employees.length">Сотрудники не найдены.</p>
      <span>Всего: {{ employees.length }}</span>
    </template>
    <footer><button class="btn secondary" :disabled="adding" @click="emit('close')">Отмена</button></footer>
  </OnboardingDialog>
</template>

<style scoped>
form, li { display: flex; align-items: center; gap: .6rem; flex-wrap: wrap; }input { min-width: 0; flex: 1; border: 1px solid var(--border); padding: .65rem; border-radius: 8px; }ul { max-height: 55dvh; overflow: auto; list-style: none; padding: 0; }li { justify-content: space-between; padding: .6rem 0; }li span { overflow-wrap: anywhere; }footer { display: flex; justify-content: flex-end; margin-top: 1rem; }.error { color: var(--danger); }
</style>
