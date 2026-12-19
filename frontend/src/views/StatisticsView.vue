<script setup lang="ts">
import { computed, inject, onMounted, ref } from 'vue'
import { use } from 'echarts/core'
import { CanvasRenderer } from 'echarts/renderers'
import { BarChart, LineChart, PieChart } from 'echarts/charts'
import { GridComponent, LegendComponent, TooltipComponent } from 'echarts/components'
import VChart from 'vue-echarts'
import { api } from '@/api/client'
import { manualStatisticsApi } from '@/api/manualStatistics'
import { appearanceKey } from '@/composables/useAppearance'
import { useAuthStore } from '@/stores/auth'
import type { DashboardStats } from '@/types'
import type { ManualStatisticsBlock, ManualStatisticsData } from '@/types/manualStatistics'
import { defaultStatsPeriod, formatMonthKey } from '@/utils/dates'
import { labelEventType } from '@/utils/labels'
import { getPassportStatusMeta } from '@/utils/statuses'
import Refresh from '@/components/icons/Refresh.vue'

use([CanvasRenderer, BarChart, LineChart, PieChart, GridComponent, TooltipComponent, LegendComponent])

type StatsTab = 'automatic' | 'manual'

const auth = useAuthStore()
const appearance = inject(appearanceKey, null)
const chartTheme = computed(() => appearance?.value.dark ? 'dark' : undefined)
const chartDefaults = computed(() => ({
  animation: appearance?.value.animated ?? true,
  backgroundColor: 'transparent',
}))
const activeTab = ref<StatsTab>('automatic')
const loading = ref(true)
const error = ref('')
const stats = ref<DashboardStats | null>(null)
const period = ref(defaultStatsPeriod())
const manualData = ref<ManualStatisticsData | null>(null)
const manualLoading = ref(false)
const manualUploading = ref(false)
const manualError = ref('')
const manualFileInput = ref<HTMLInputElement | null>(null)

const manualBlocks = computed<ManualStatisticsBlock[]>(() => {
  if (!Array.isArray(manualData.value?.items)) return []
  return manualData.value.items.filter(
    (block): block is ManualStatisticsBlock =>
      (block?.column === 'left' || block?.column === 'right') &&
      typeof block.title === 'string' &&
      Array.isArray(block.items),
  )
})

const manualColumns = computed(() => ({
  left: manualBlocks.value.filter((block) => block.column === 'left'),
  right: manualBlocks.value.filter((block) => block.column === 'right'),
}))

async function loadStats() {
  loading.value = true
  error.value = ''
  try {
    stats.value = await api.stats({ from: period.value.from, to: period.value.to })
  } catch (err) {
    error.value = err instanceof Error ? err.message : 'Не удалось загрузить статистику'
    stats.value = null
  } finally {
    loading.value = false
  }
}

async function loadManualStats() {
  manualLoading.value = true
  manualError.value = ''
  try {
    manualData.value = await manualStatisticsApi.get()
  } catch (err) {
    manualError.value = err instanceof Error ? err.message : 'Не удалось загрузить ручную статистику'
    manualData.value = null
  } finally {
    manualLoading.value = false
  }
}

async function selectTab(tab: StatsTab) {
  activeTab.value = tab
  if (tab === 'manual' && manualData.value === null && !manualLoading.value) {
    await loadManualStats()
  }
}

function chooseManualFile() {
  manualFileInput.value?.click()
}

async function uploadManualFile(event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  if (!file) return

  manualUploading.value = true
  manualError.value = ''
  try {
    manualData.value = await manualStatisticsApi.upload(file)
  } catch (err) {
    manualError.value = err instanceof Error ? err.message : 'Не удалось загрузить Excel-файл'
  } finally {
    manualUploading.value = false
    input.value = ''
  }
}

async function downloadManualTemplate() {
  manualError.value = ''
  try {
    await manualStatisticsApi.downloadTemplate()
  } catch (err) {
    manualError.value = err instanceof Error ? err.message : 'Не удалось скачать шаблон'
  }
}

function formatUpdatedAt(value: string | null | undefined): string {
  if (!value) return '—'
  const parsed = new Date(value)
  return Number.isNaN(parsed.getTime()) ? value : parsed.toLocaleString('ru-RU')
}

onMounted(loadStats)

const eventsStatusChart = computed(() => {
  if (!stats.value) return null
  const data = stats.value.events
  return {
    ...chartDefaults.value,
    tooltip: { trigger: 'item' },
    series: [
      {
        type: 'pie',
        radius: ['42%', '70%'],
        data: [
          { name: 'Запланировано', value: data.planned },
          { name: 'Просрочено', value: data.overdue },
          { name: 'Выполнено', value: data.completed },
          { name: 'Отменено', value: data.cancelled },
        ],
      },
    ],
  }
})

const eventsMonthlyChart = computed(() => {
  if (!stats.value) return null
  const months = stats.value.events.monthly.map((item) => formatMonthKey(item.month))
  return {
    ...chartDefaults.value,
    tooltip: { trigger: 'axis' },
    legend: { top: 0 },
    grid: { left: 40, right: 16, top: 40, bottom: 24 },
    xAxis: { type: 'category', data: months },
    yAxis: { type: 'value', minInterval: 1 },
    series: [
      { name: 'Выполнено', type: 'line', smooth: true, data: stats.value.events.monthly.map((item) => item.completed) },
      { name: 'Просрочено', type: 'bar', data: stats.value.events.monthly.map((item) => item.overdue) },
    ],
  }
})

const eventsTypeChart = computed(() => {
  if (!stats.value) return null
  const entries = Object.entries(stats.value.events.by_type)
  return {
    ...chartDefaults.value,
    tooltip: { trigger: 'axis' },
    grid: { left: 40, right: 16, top: 16, bottom: 24 },
    xAxis: {
      type: 'category',
      data: entries.map(([key]) => labelEventType(key)),
    },
    yAxis: { type: 'value', minInterval: 1 },
    series: [{ type: 'bar', data: entries.map(([, value]) => value), itemStyle: { color: appearance?.value.accent ?? '#87451F' } }],
  }
})

const gradesChart = computed(() => {
  if (!stats.value) return null
  const entries = stats.value.grades.distribution
  return {
    ...chartDefaults.value,
    tooltip: { trigger: 'axis' },
    grid: { left: 40, right: 16, top: 16, bottom: 24 },
    xAxis: { type: 'category', data: entries.map((item) => item.name) },
    yAxis: { type: 'value', minInterval: 1 },
    series: [{ type: 'bar', data: entries.map((item) => item.count), itemStyle: { color: '#1f8a55' } }],
  }
})

const passportsChart = computed(() => {
  if (!stats.value) return null
  const data = stats.value.passports
  return {
    ...chartDefaults.value,
    tooltip: { trigger: 'item' },
    series: [
      {
        type: 'pie',
        radius: '68%',
        data: [
          { name: 'В норме', value: data.ok },
          { name: 'Подготовка', value: data.requires_preparation },
          { name: 'Истёк', value: data.expired },
          { name: getPassportStatusMeta('extra_1').label, value: data.extra_1 ?? 0 },
          { name: getPassportStatusMeta('extra_2').label, value: data.extra_2 ?? 0 },
          { name: 'Нет данных', value: data.missing },
        ],
      },
    ],
  }
})

const tenureChart = computed(() => {
  if (!stats.value) return null
  const milestones = ['10', '15', '20']
  return {
    ...chartDefaults.value,
    tooltip: { trigger: 'axis' },
    legend: { top: 0 },
    grid: { left: 40, right: 16, top: 40, bottom: 24 },
    xAxis: { type: 'category', data: milestones.map((item) => `${item} лет`) },
    yAxis: { type: 'value', minInterval: 1 },
    series: [
      { name: 'Получено', type: 'bar', data: milestones.map((item) => stats.value!.tenure.received[item] ?? 0) },
      { name: 'Ожидает', type: 'bar', data: milestones.map((item) => stats.value!.tenure.pending[item] ?? 0) },
    ],
  }
})
</script>

<template>
  <section class="stats-page">
    <header class="card page-header">
      <div>
        
        <p>Операционные показатели по кадровым модулям</p>
      </div>
      <form v-if="activeTab === 'automatic'" class="period-form" @submit.prevent="loadStats">
        <label>
          С
          <input v-model="period.from" type="date" required />
        </label>
        <label>
          По
          <input v-model="period.to" type="date" required />
        </label>
        <button class="btn" style="display: flex; align-items: center; justify-content: center; gap: 10px;" type="submit" :disabled="loading"><Refresh style="width: 20px;"></Refresh>Обновить</button>
      </form>
    </header>

    <nav class="card stats-tabs" aria-label="Разделы статистики">
      <button
        type="button"
        class="stats-tab"
        :class="{ active: activeTab === 'automatic' }"
        @click="selectTab('automatic')"
      >
        Автоматическая статистика
      </button>
      <button
        type="button"
        class="stats-tab"
        :class="{ active: activeTab === 'manual' }"
        @click="selectTab('manual')"
      >
        Ручная статистика
      </button>
    </nav>

    <template v-if="activeTab === 'automatic'">
      <div v-if="loading" class="card page-state">Загрузка...</div>
      <div v-else-if="error" class="card page-state error">{{ error }}</div>
      <template v-else-if="stats">
        <div class="kpi-grid">
          <article class="card kpi">
            <span>Активные сотрудники</span>
            <strong>{{ stats.employees.active }}</strong>
          </article>
          <article class="card kpi">
            <span>Мероприятия выполнено</span>
            <strong>{{ stats.events.completed }}</strong>
          </article>
          <article class="card kpi">
            <span>Просрочено</span>
            <strong>{{ stats.events.overdue }}</strong>
          </article>
          <article class="card kpi">
            <span>% выполнения</span>
            <strong>{{ stats.events.completion_rate }}%</strong>
          </article>
        </div>

        <div class="module-grid">
          <article class="card module-card">
            <header><h3>Сотрудники</h3></header>
            <ul class="metric-list">
              <li><span>Активные</span><strong>{{ stats.employees.active }}</strong></li>
              <li><span>Приняты за период</span><strong>{{ stats.employees.hired_in_period }}</strong></li>
            </ul>
          </article>

          <article class="card module-card">
            <header><h3>Договоры</h3></header>
            <ul class="metric-list">
              <li><span>Активные</span><strong>{{ stats.contracts.active }}</strong></li>
              <li><span>Истёкшие</span><strong>{{ stats.contracts.expired }}</strong></li>
              <li><span>Заканчиваются ≤120 дн.</span><strong>{{ stats.contracts.expiring_120d }}</strong></li>
            </ul>
          </article>

          <article class="card module-card">
            <header><h3>Грейды</h3></header>
            <ul class="metric-list">
              <li><span>Готовы к повышению</span><strong>{{ stats.grades.eligible_now }}</strong></li>
              <li><span>назначения ≤30 дн.</span><strong>{{ stats.grades.eligible_30d }}</strong></li>
              <li><span>назначено за период</span><strong>{{ stats.grades.assigned_in_period }}</strong></li>
            </ul>
          </article>

          <article class="card module-card">
            <header><h3>Паспорта</h3></header>
            <ul class="metric-list">
              <li><span>В норме</span><strong>{{ stats.passports.ok }}</strong></li>
              <li><span>Требуют подготовки</span><strong>{{ stats.passports.requires_preparation }}</strong></li>
              <li><span>Истекли</span><strong>{{ stats.passports.expired }}</strong></li>
              <li><span>{{ getPassportStatusMeta('extra_1').label }}</span><strong>{{ stats.passports.extra_1 ?? 0 }}</strong></li>
              <li><span>{{ getPassportStatusMeta('extra_2').label }}</span><strong>{{ stats.passports.extra_2 ?? 0 }}</strong></li>
              <li><span>Истекают ≤90 дн.</span><strong>{{ stats.passports.expiring_90d }}</strong></li>
            </ul>
          </article>
        </div>

        <div class="chart-grid">
          <article class="card chart-card">
            <header><h3>Мероприятия по статусам</h3></header>
            <VChart v-if="eventsStatusChart" class="chart" :theme="chartTheme" :option="eventsStatusChart" autoresize />
          </article>
          <article class="card chart-card">
            <header><h3>Динамика мероприятий</h3></header>
            <VChart v-if="eventsMonthlyChart" class="chart" :theme="chartTheme" :option="eventsMonthlyChart" autoresize />
          </article>
          <article class="card chart-card">
            <header><h3>Мероприятия по типам</h3></header>
            <VChart v-if="eventsTypeChart" class="chart" :theme="chartTheme" :option="eventsTypeChart" autoresize />
          </article>
          <article class="card chart-card">
            <header><h3>Распределение грейдов</h3></header>
            <VChart v-if="gradesChart" class="chart" :theme="chartTheme" :option="gradesChart" autoresize />
          </article>
          <article class="card chart-card">
            <header><h3>Паспорта по статусам</h3></header>
            <VChart v-if="passportsChart" class="chart" :theme="chartTheme" :option="passportsChart" autoresize />
          </article>
          <article class="card chart-card">
            <header><h3>Награда за стаж</h3></header>
            <VChart v-if="tenureChart" class="chart" :theme="chartTheme" :option="tenureChart" autoresize />
          </article>
        </div>
      </template>
    </template>

    <template v-else>
      <article class="card manual-card">
        <header class="manual-header">
          <div>
            <h3>Ручная статистика</h3>
            <p v-if="manualData?.updated_at">
              Последнее обновление: {{ formatUpdatedAt(manualData.updated_at) }}
              <template v-if="manualData.source_filename"> · {{ manualData.source_filename }}</template>
            </p>
            <p v-else>Загрузите заполненный Excel-шаблон для отображения показателей.</p>
          </div>
          <div class="manual-actions">
            <button class="btn secondary" type="button" @click="downloadManualTemplate">
              Скачать шаблон
            </button>
            <button
              v-if="auth.canEdit()"
              class="btn"
              type="button"
              :disabled="manualUploading"
              @click="chooseManualFile"
            >
              {{ manualUploading ? 'Загрузка...' : 'Загрузить Excel' }}
            </button>
            <input
              ref="manualFileInput"
              class="hidden-file-input"
              type="file"
              accept=".xlsx,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
              @change="uploadManualFile"
            />
          </div>
        </header>

        <div v-if="manualLoading" class="page-state">Загрузка...</div>
        <div v-else-if="manualError" class="page-state error">{{ manualError }}</div>
        <div v-else-if="manualBlocks.length" class="manual-module-grid">
          <div v-for="column in (['left', 'right'] as const)" :key="column" class="manual-column">
            <article
              v-for="(block, blockIndex) in manualColumns[column]"
              :key="`${column}-${blockIndex}-${block.title}`"
              class="card module-card"
            >
              <header><h3>{{ block.title }}</h3></header>
              <ul class="metric-list">
                <li v-for="(item, itemIndex) in block.items" :key="`${itemIndex}-${item.label}`">
                  <span>{{ item.label }}</span><strong>{{ item.value || '—' }}</strong>
                </li>
              </ul>
            </article>
          </div>
        </div>
        <div v-else class="page-state">Ручная статистика пока не загружена.</div>
      </article>
    </template>
  </section>
</template>

<style scoped>
.stats-page {
  display: grid;
  gap: 1rem;
}

.label-form {
  display: flex;
  flex-direction: row;
}

.page-header {
  padding: 1rem;
  display: flex;
  justify-content: space-between;
  gap: 1rem;
  align-items: end;
}

.page-header h2,
.module-card h3,
.chart-card h3,
.manual-card h3 {
  margin: 0;
}

.page-header p,
.manual-header p {
  margin: 0.35rem 0 0;
  color: var(--muted);
}

.stats-tabs {
  display: flex;
  gap: 0.35rem;
  padding: 0.35rem;
  width: fit-content;
  max-width: 100%;
}

.stats-tab {
  border: 0;
  border-radius: var(--radius-md);
  background: transparent;
  padding: 0.7rem 1rem;
  cursor: pointer;
  font: inherit;
  color: var(--muted);
}

.stats-tab.active {
  background: var(--primary);
  color: var(--accent);
}

.period-form {
  display: flex;
  gap: 0.75rem;
  align-items: end;
  flex-wrap: wrap;
}

.period-form label {
  display: grid;
  gap: 0.35rem;
  font-size: 0.9rem;
}

.period-form input {
  border: 1px solid var(--border);
  border-radius: var(--radius-md);
  padding: 0.65rem 0.8rem;
}

.page-state {
  padding: 1rem;
}

.page-state.error {
  color: var(--danger);
}

.kpi-grid,
.module-grid,
.chart-grid {
  display: grid;
  gap: 1rem;
}

.kpi-grid {
  grid-template-columns: repeat(4, minmax(0, 1fr));
}

.module-grid {
  grid-template-columns: repeat(2, minmax(0, 1fr));
}

.chart-grid {
  grid-template-columns: repeat(2, minmax(0, 1fr));
}

.kpi,
.module-card,
.chart-card,
.manual-card {
  padding: 1rem;
}

.kpi {
  display: grid;
  gap: 0.5rem;
}

.kpi span {
  color: var(--muted);
  font-size: 0.92rem;
}

.kpi strong {
  font-size: 1.8rem;
}

.metric-list {
  list-style: none;
  margin: 0.75rem 0 0;
  padding: 0;
  display: grid;
  gap: 0.55rem;
}

.metric-list li {
  display: flex;
  justify-content: space-between;
  gap: 1rem;
}

.chart {
  width: 100%;
  height: 280px;
}

.manual-card {
  display: grid;
  gap: 1rem;
}

.manual-header {
  display: flex;
  justify-content: space-between;
  align-items: start;
  gap: 1rem;
}

.manual-actions {
  display: flex;
  gap: 0.5rem;
  flex-wrap: wrap;
  justify-content: flex-end;
}

.hidden-file-input {
  display: none;
}

.manual-module-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 1rem;
}

.manual-column {
  display: grid;
  align-content: start;
  gap: 1rem;
}

@media (max-width: 1100px) {
  .kpi-grid,
  .module-grid,
  .chart-grid {
    grid-template-columns: 1fr;
  }

  .manual-header {
    display: grid;
  }

  .manual-actions {
    justify-content: flex-start;
  }

  .manual-module-grid {
    grid-template-columns: 1fr;
  }
}
</style>

