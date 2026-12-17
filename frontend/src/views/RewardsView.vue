<script setup lang="ts">
import { onUnmounted, ref } from 'vue'
import DataTable from '@/components/DataTable.vue'
import PageState from '@/components/PageState.vue'
import RewardForm from '@/components/RewardForm.vue'
import StatusBadge from '@/components/StatusBadge.vue'
import { api } from '@/api/client'
import { normalizeError } from '@/api/errors'
import { useServerTable } from '@/composables/useServerTable'
import type { ColumnDef } from '@/composables/useDataTable'
import type { Paginated, RewardRow, RewardStatistics, TableQueryState } from '@/types'
import { formatShortDate } from '@/utils/dates'
import { MODULE_LABELS } from '@/utils/labels'
import { getRewardStatusMeta } from '@/utils/statuses'
import type { RewardStatus } from '@/utils/statuses'
import { useAuthStore } from '@/stores/auth'
import Stat from '@/components/icons/Stat.vue'
import Delete from '@/components/icons/Delete.vue'
import Edit from '@/components/icons/Edit.vue'

const auth = useAuthStore()
const editing = ref<RewardRow | null>(null)
const modalOpen = ref(false)
const deleteTarget = ref<RewardRow | null>(null)
const deleting = ref(false)
const deleteError = ref('')
const statisticsOpen = ref(false)
const statistics = ref<RewardStatistics | null>(null)
const statisticsLoading = ref(false)
const statisticsError = ref('')
const exporting = ref(false)
const exportError = ref('')
const personalizedExportOpen = ref(false)
const personalizedStatus = ref<RewardStatus | ''>('')
const personalizedExporting = ref(false)
const personalizedExportError = ref('')

const rewardStatuses: RewardStatus[] = [
  'not_delivered',
  'in_hr',
  'delivered',
  'extra_1',
  'extra_2',
  'extra_3',
]

const table = useServerTable<RewardRow>({
  tableId: 'rewards',
  fetcher: (params) => api.rewards(params) as Promise<Paginated<RewardRow>>,
  defaultSort: { key: 'status_changed_date', direction: 'desc' },
})

const columns: ColumnDef<RewardRow>[] = [
  { key: 'full_name', label: 'ФИО' },
  { key: 'reward_type', label: 'Вид поощрения' },
  {
    key: 'status',
    label: 'Состояние',
    getValue: (row) => row.status,
    format: (value) => getRewardStatusMeta(value as string).label,
  },
  {
    key: 'status_changed_date',
    label: 'Дата изменения',
    getValue: (row) => row.status_changed_date ?? row.updated_at?.slice(0, 10) ?? null,
    format: (value) => formatShortDate(value as string | null),
  },
  {
    key: 'directive_text',
    label: 'Указание на вручение',
    getValue: (row) => row.directive_text ?? '—',
  },
  {
    key: 'delivered_date',
    label: 'Дата вручения',
    getValue: (row) => row.delivered_date,
    format: (value) => formatShortDate(value as string | null),
  },
  {
    key: 'notes',
    label: 'Примечание',
    getValue: (row) => row.notes ?? '—',
  },
  {
    key: 'actions',
    label: '',
    sortable: false,
    filterable: false,
  },
]

function onQueryUpdate(patch: Partial<TableQueryState>) {
  table.setQuery(patch)
}

function onKeydown(event: KeyboardEvent) {
  if (event.key !== 'Escape') return
  if (personalizedExportOpen.value) {
    closePersonalizedExport()
    return
  }
  if (statisticsOpen.value) {
    closeStatistics()
    return
  }
  if (deleteTarget.value) {
    closeDeleteDialog()
    return
  }
  if (modalOpen.value) closeModal()
}

window.addEventListener('keydown', onKeydown)
onUnmounted(() => {
  window.removeEventListener('keydown', onKeydown)
})

function openCreate() {
  if (!auth.canEdit()) return
  editing.value = null
  modalOpen.value = true
}

function startEdit(row: RewardRow) {
  editing.value = row
  modalOpen.value = true
}

function closeModal() {
  modalOpen.value = false
  editing.value = null
}

async function handleSaved() {
  closeModal()
  await table.reload()
}

function openDeleteDialog(row: RewardRow) {
  if (!auth.canEdit()) return
  deleteTarget.value = row
  deleteError.value = ''
}

function closeDeleteDialog() {
  if (deleting.value) return
  deleteTarget.value = null
  deleteError.value = ''
}

async function confirmDelete() {
  const reward = deleteTarget.value
  if (!auth.canEdit() || !reward || deleting.value) return
  deleting.value = true
  deleteError.value = ''
  try {
    await api.deleteReward(reward.id)
    deleteTarget.value = null
    if (table.rows.value.length === 1 && table.query.value.page > 1) {
      table.setPage(table.query.value.page - 1)
    } else {
      await table.reload()
    }
  } catch (err) {
    deleteError.value = normalizeError(err)
  } finally {
    deleting.value = false
  }
}

async function openStatistics() {
  statisticsOpen.value = true
  statisticsLoading.value = true
  statisticsError.value = ''
  exportError.value = ''
  try {
    statistics.value = await api.rewardStatistics()
  } catch (err) {
    statistics.value = null
    statisticsError.value = normalizeError(err)
  } finally {
    statisticsLoading.value = false
  }
}

function closeStatistics() {
  if (exporting.value || personalizedExportOpen.value) return
  statisticsOpen.value = false
}

async function downloadStatistics() {
  if (exporting.value) return
  exporting.value = true
  exportError.value = ''
  try {
    await api.downloadRewardStatistics()
  } catch (err) {
    exportError.value = normalizeError(err)
  } finally {
    exporting.value = false
  }
}

function openPersonalizedExport() {
  personalizedStatus.value = ''
  personalizedExportError.value = ''
  personalizedExportOpen.value = true
}

function closePersonalizedExport() {
  if (personalizedExporting.value) return
  personalizedExportOpen.value = false
  personalizedExportError.value = ''
}

async function downloadPersonalizedExport() {
  if (personalizedExporting.value) return
  personalizedExporting.value = true
  personalizedExportError.value = ''
  try {
    await api.downloadRewardsPersonalized(personalizedStatus.value || undefined)
  } catch (err) {
    personalizedExportError.value = normalizeError(err)
  } finally {
    personalizedExporting.value = false
  }
}
</script>

<template>
  <section class="card page">
    <header class="page-header">
      <h2>{{ MODULE_LABELS.rewards }}</h2>
      <div class="header-actions">
        <button class="btn secondary" style="display: flex; align-items: center; gap: 5px;" type="button" @click="openStatistics"><Stat></Stat> Статистика</button>
        <button
          v-if="auth.canEdit()"
          class="btn"
          type="button"
          @click="openCreate"
        >
          + Добавить новое поощрение
        </button>
      </div>
    </header>

    <PageState
      :loading="table.loading.value"
      :refreshing="table.refreshing.value"
      :error="table.error.value"
      :has-data="table.rows.value.length > 0"
      @retry="table.reload()"
    >
      <DataTable
        mode="server"
        table-id="rewards"
        :columns="columns"
        :rows="table.rows.value"
        row-key="id"
        :loading="table.loading.value"
        :total="table.total.value"
        :page="table.query.value.page"
        :per-page="table.query.value.per_page"
        :sort-key="table.query.value.sort"
        :sort-dir="table.query.value.direction"
        :search="table.query.value.q"
        :column-filters="table.query.value.columnFilters"
        default-sort-key="status_changed_date"
        default-sort-dir="desc"
        search-placeholder="Поиск по поощрениям..."
        @update:query="onQueryUpdate"
      >
        <template #cell-status="{ row }">
          <StatusBadge style="text-align: center;"
            :label="getRewardStatusMeta(row.status).label"
            :variant="getRewardStatusMeta(row.status).variant"
          />
        </template>
        <template #cell-actions="{ row }">
          <div v-if="auth.canEdit()" class="row-actions">
            <button class="btn secondary" style="display: flex; gap: 5px; align-items: center;" type="button" @click="startEdit(row)">
              <Edit style="width: 20px;"></Edit>
              Изменить
            </button>
            <button class="btn ghost delete-action" style="display: flex; gap: 5px; align-items: center;" type="button" @click="openDeleteDialog(row)">
              <Delete style="width: 20px;"></Delete>
              Удалить
            </button>
          </div>
        </template>
      </DataTable>
    </PageState>

    <Teleport to="body">
      <div v-if="deleteTarget" class="overlay" @click.self="closeDeleteDialog">
        <section class="card modal delete-modal" role="dialog" aria-modal="true" aria-labelledby="reward-delete-title">
          <header class="modal-header">
            <h3 id="reward-delete-title">Удалить поощрение?</h3>
            <button class="btn ghost" type="button" aria-label="Закрыть удаление" :disabled="deleting" @click="closeDeleteDialog">×</button>
          </header>
          <p>
            Вы действительно хотите удалить поощрение «{{ deleteTarget.reward_type }}»
            для сотрудника {{ deleteTarget.full_name }}?
          </p>
          <p class="delete-warning">Восстановить удалённую запись не получится.</p>
          <p v-if="deleteError" class="error" role="alert">{{ deleteError }}</p>
          <div class="stats-actions">
            <button class="btn secondary" type="button" :disabled="deleting" @click="closeDeleteDialog">Отмена</button>
            <button class="btn delete-confirm" type="button" :disabled="deleting" @click="confirmDelete">
              {{ deleting ? 'Удаление…' : 'Удалить поощрение' }}
            </button>
          </div>
        </section>
      </div>

      <div
        v-if="statisticsOpen"
        class="overlay"
        @click.self="closeStatistics"
      >
        <section class="card modal" role="dialog" aria-modal="true" aria-labelledby="reward-stats-title">
          <header class="modal-header">
            <h3 id="reward-stats-title">Статистика поощрений</h3>
            <button class="btn ghost" type="button" aria-label="Закрыть статистику" :disabled="exporting || personalizedExportOpen" @click="closeStatistics">×</button>
          </header>
          <p class="stats-note">Количество поощрений по состояниям </p>
          <p v-if="statisticsLoading" role="status">Загрузка…</p>
          <p v-else-if="statisticsError" role="alert" class="error">{{ statisticsError }} <button class="btn secondary" type="button" @click="openStatistics">Повторить</button></p>
          <template v-else-if="statistics">
            <table class="stats-table">
              <thead>
                <tr><th scope="col">Состояние</th><th scope="col">Количество</th></tr>
              </thead>
              <tbody>
                <tr v-for="item in statistics.items" :key="item.status">
                  <th scope="row">{{ item.label }}</th>
                  <td>{{ item.count }}</td>
                </tr>
              </tbody>
              <tfoot>
                <tr><th scope="row">Всего</th><td>{{ statistics.total }}</td></tr>
              </tfoot>
            </table>
            <p v-if="exportError" role="alert" class="error">{{ exportError }}</p>
            <div class="stats-actions">
              <button class="btn secondary" type="button" :disabled="exporting" @click="openPersonalizedExport">Выгрузить пофамильно</button>
              <button class="btn" type="button" :disabled="exporting" @click="downloadStatistics">{{ exporting ? 'Скачивание…' : 'Скачать Excel' }}</button>
            </div>
          </template>
        </section>
      </div>

      <div
        v-if="personalizedExportOpen"
        class="overlay overlay-top"
        @click.self="closePersonalizedExport"
      >
        <section class="card modal export-modal" role="dialog" aria-modal="true" aria-labelledby="personalized-export-title">
          <header class="modal-header">
            <h3 id="personalized-export-title">Пофамильная выгрузка</h3>
            <button class="btn ghost" type="button" aria-label="Закрыть пофамильную выгрузку" :disabled="personalizedExporting" @click="closePersonalizedExport">×</button>
          </header>
          <label class="export-field">
            <span>Состояние</span>
            <select v-model="personalizedStatus" :disabled="personalizedExporting">
              <option value="">Все состояния</option>
              <option v-for="status in rewardStatuses" :key="status" :value="status">
                {{ getRewardStatusMeta(status).label }}
              </option>
            </select>
          </label>
          <p v-if="personalizedExportError" role="alert" class="error">{{ personalizedExportError }}</p>
          <div class="stats-actions">
            <button class="btn secondary" type="button" :disabled="personalizedExporting" @click="closePersonalizedExport">Отмена</button>
            <button class="btn" type="button" :disabled="personalizedExporting" @click="downloadPersonalizedExport">
              {{ personalizedExporting ? 'Скачивание…' : 'Скачать Excel' }}
            </button>
          </div>
        </section>
      </div>

      <div
        v-if="modalOpen"
        class="overlay"
        @click.self="closeModal"
      >
        <section
          class="card modal"
          role="dialog"
          aria-modal="true"
          :aria-label="editing ? 'Редактирование поощрения' : 'Новое поощрение'"
        >
          <header class="modal-header">
            <h3>{{ editing ? 'Редактирование поощрения' : 'Новое поощрение' }}</h3>
            <button class="btn ghost" type="button" aria-label="Закрыть" @click="closeModal">
              ×
            </button>
          </header>
          <RewardForm
            compact
            :initial="editing"
            @saved="handleSaved"
            @cancel="closeModal"
          />
        </section>
      </div>
    </Teleport>
  </section>
</template>

<style scoped>
.page {
  padding: 1rem;
  display: grid;
  gap: 1rem;
}

.page-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 0.75rem;
  flex-wrap: wrap;
}

.page-header h2 {
  margin: 0;
}

.header-actions {
  display: flex;
  gap: 0.5rem;
  flex-wrap: wrap;
}

.row-actions {
  display: flex;
  align-items: center;
  gap: 0.35rem;
}

.delete-action,
.delete-warning {
  color: var(--danger);
}

.delete-confirm {
  background: var(--danger);
  border-color: var(--danger);
  color: #fff;
}

.stats-note {
  margin: 0 0 0.75rem;
}

.stats-table {
  width: 100%;
  border-collapse: collapse;
}

.stats-table th,
.stats-table td {
  text-align: left;
  padding: 0.4rem 0.25rem;
  border-bottom: 1px solid var(--border, #e2e8f0);
}

.stats-table tfoot th,
.stats-table tfoot td {
  font-weight: 700;
}

.stats-actions {
  display: flex;
  justify-content: flex-end;
  gap: 0.5rem;
  margin-top: 0.75rem;
  flex-wrap: wrap;
}

.export-field {
  display: grid;
  gap: 0.4rem;
}

.export-field span {
  font-weight: 600;
}

.export-field select {
  width: 100%;
}

.error {
  color: var(--danger);
}

.overlay {
  position: fixed;
  inset: 0;
  background: rgba(15, 23, 42, 0.45);
  display: grid;
  place-items: center;
  padding: 1rem;
  z-index: 1000;
}

.overlay-top {
  z-index: 1010;
}

.modal {
  width: min(560px, 100%);
  max-height: calc(100vh - 2rem);
  overflow: auto;
  padding: 1rem;
}

.export-modal {
  width: min(440px, 100%);
}

.modal-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 1rem;
  margin-bottom: 0.75rem;
}

.modal-header h3 {
  margin: 0;
}

:deep(.form h3) {
  display: none;
}
</style>
