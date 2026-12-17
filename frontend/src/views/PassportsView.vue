<script setup lang="ts">
import { ref } from 'vue'
import PassportEditModal from '@/components/PassportEditModal.vue'
import Edit from '@/components/icons/Edit.vue'
import Refresh from '@/components/icons/Refresh.vue'
import DataTable from '@/components/DataTable.vue'
import PageState from '@/components/PageState.vue'
import StatusBadge from '@/components/StatusBadge.vue'
import { api } from '@/api/client'
import { useServerTable } from '@/composables/useServerTable'
import type { ColumnDef } from '@/composables/useDataTable'
import type { Paginated, PassportRow, TableQueryState } from '@/types'
import { formatShortDate } from '@/utils/dates'
import { getPassportStatusMeta } from '@/utils/statuses'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const editing = ref<PassportRow | null>(null)

const table = useServerTable<PassportRow>({
  tableId: 'passports',
  fetcher: (params) => api.passports(params) as Promise<Paginated<PassportRow>>,
  defaultSort: { key: 'valid_until', direction: 'asc' },
})

const columns: ColumnDef<PassportRow>[] = [
  { key: 'full_name', label: 'ФИО', emphasis: true },
  {
    key: 'valid_from', label: 'Дата выдачи / начала действия', nowrap: true,
    format: (value) => formatShortDate(value as string | null),
  },
  {
    key: 'valid_until',
    label: 'Действителен до', nowrap: true,
    getValue: (row) => row.valid_until,
    format: (value) => formatShortDate(value as string | null),
  },
  {
    key: 'days_left',
    label: 'Осталось дней', align: 'right',
    getValue: (row) => row.days_left,
    format: (value) => (value == null ? '—' : String(value)),
  },
  {
    key: 'status',
    label: 'Статус',
    getValue: (row) => row.status,
    format: (value) => getPassportStatusMeta(value as string | null).label,
  },
  ...(auth.canEdit() ? [{ key: 'edit', label: '', sortable: false, filterable: false }] : []),
]

async function saved() {
  editing.value = null
  await table.reload()
}

function onQueryUpdate(patch: Partial<TableQueryState>) {
  table.setQuery(patch)
}
</script>

<template>
  <section class="card page">
    
    <PageState
      :error="table.error.value"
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
      <template #toolbar-actions>
        <button class="btn ghost passport-action" type="button" :disabled="table.loading.value || table.refreshing.value" @click="table.reload()">
        <Refresh :size="20" /> Обновить
      </button>
      </template>
        <template #cell-status="{ row }">
          <StatusBadge
            :label="getPassportStatusMeta(row.status).label"
            :variant="getPassportStatusMeta(row.status).variant"
          />
        </template>
        <template #cell-edit="{ row }">
          <button v-if="auth.canEdit() && row.id" type="button" class="btn secondary passport-action" @click="editing = row">
            <Edit :size="20" /> Изменить
          </button>
        </template>
      </DataTable>
    </PageState>
    <PassportEditModal v-if="editing && auth.canEdit()" :row="editing" @close="editing = null" @saved="saved" />
  </section>
</template>

<style scoped>
.page {
  padding: 1rem;
}
.page-header { display: flex; align-items: center; justify-content: space-between; gap: 1rem; }
.page-header h2 { margin-top: 0.5rem; }
.passport-action { display: inline-flex; align-items: center; gap: 5px; }
</style>

