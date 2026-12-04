<script setup lang="ts">
import { ref } from 'vue'
import DataTable from '@/components/DataTable.vue'
import PageState from '@/components/PageState.vue'
import StatusBadge from '@/components/StatusBadge.vue'
import { api } from '@/api/client'
import { normalizeError } from '@/api/errors'
import { useAuthStore } from '@/stores/auth'
import { useServerTable } from '@/composables/useServerTable'
import type { ColumnDef } from '@/composables/useDataTable'
import type { Paginated, PassportRow, TableQueryState } from '@/types'
import { formatShortDate } from '@/utils/dates'
import { getPassportStatusMeta } from '@/utils/statuses'

const auth = useAuthStore()
const saving = ref(false)
const saveError = ref('')

const table = useServerTable<PassportRow>({
  tableId: 'passports',
  fetcher: (params) => api.passports(params) as Promise<Paginated<PassportRow>>,
  defaultSort: { key: 'valid_until', direction: 'asc' },
})

const columns: ColumnDef<PassportRow>[] = [
  { key: 'full_name', label: 'ФИО' },
  {
    key: 'valid_until',
    label: 'Действителен до',
    getValue: (row) => row.valid_until,
    format: (value) => formatShortDate(value as string | null),
  },
  {
    key: 'days_left',
    label: 'Осталось дней',
    getValue: (row) => row.days_left,
    format: (value) => (value == null ? '—' : String(value)),
  },
  {
    key: 'status',
    label: 'Статус',
    getValue: (row) => row.status,
    format: (value) => getPassportStatusMeta(value as string | null).label,
  },
]

function onQueryUpdate(patch: Partial<TableQueryState>) {
  table.setQuery(patch)
}

async function changeStatus(row: PassportRow, event: Event) {
  const select = event.target as HTMLSelectElement
  if (saving.value || !row.passport_id) return
  const value = select.value
  if (value !== '' && value !== 'extra_1' && value !== 'extra_2') return
  saving.value = true
  saveError.value = ''
  try {
    await api.updatePassportStatus(row.passport_id, {
      manual_status: value || null,
      expected_manual_status: row.manual_status,
    })
    await table.reload()
  } catch (err) {
    select.value = row.manual_status || ''
    saveError.value = normalizeError(err)
  } finally { saving.value = false }
}
</script>

<template>
  <section class="card page">
    <header><h2>Паспорта</h2></header>
    <p v-if="saveError" class="error" role="alert">{{ saveError }}</p>
    <PageState
      :loading="table.loading.value"
      :refreshing="table.refreshing.value"
      :error="table.error.value"
      :has-data="table.rows.value.length > 0"
      @retry="table.reload()"
    >
      <DataTable
        mode="server"
        table-id="passports"
        :columns="columns"
        :rows="table.rows.value"
        row-key="person_uuid"
        :loading="table.loading.value"
        :total="table.total.value"
        :page="table.query.value.page"
        :per-page="table.query.value.per_page"
        :sort-key="table.query.value.sort"
        :sort-dir="table.query.value.direction"
        :search="table.query.value.q"
        :column-filters="table.query.value.columnFilters"
        search-placeholder="Поиск по паспортам..."
        @update:query="onQueryUpdate"
      >
        <template #cell-status="{ row }">
          <StatusBadge
            :label="getPassportStatusMeta(row.status).label"
            :variant="getPassportStatusMeta(row.status).variant"
          />
          <label v-if="auth.canEdit() && row.passport_id" class="status-select">
            <select :aria-label="`Состояние паспорта: ${row.full_name}`" :value="row.manual_status || ''" :disabled="saving || table.refreshing.value" @change="changeStatus(row, $event)">
              <option value="">По сроку действия (авто)</option>
              <option v-for="status in ['extra_1', 'extra_2']" :key="status" :value="status">{{ getPassportStatusMeta(status).label }}</option>
            </select>
          </label>
        </template>
      </DataTable>
    </PageState>
  </section>
</template>

<style scoped>
.page {
  padding: 1rem;
}
.status-select { display: block; margin-top: .5rem; }
select { max-width: 100%; padding: .4rem .6rem; border: 1px solid var(--border); border-radius: var(--radius-md); background: var(--surface); color: var(--text); }
.error { color: var(--danger); }
</style>
