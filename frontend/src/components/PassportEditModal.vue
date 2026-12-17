<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, ref } from 'vue'
import { api } from '@/api/client'
import { normalizeError } from '@/api/errors'
import { useFocusTrap } from '@/composables/useFocusTrap'
import type { PassportRow } from '@/types'
import { formatShortDate } from '@/utils/dates'
import { passportDates } from '@/utils/passports'
import { getPassportStatusMeta, MANUAL_PASSPORT_STATUSES, type ManualPassportStatus } from '@/utils/statuses'

const props = defineProps<{ row: PassportRow }>()
const emit = defineEmits<{ close: []; saved: [] }>()
const modal = ref<HTMLElement | null>(null)
const mode = ref<ManualPassportStatus | ''>(props.row.manual_status ?? '')
// Returning from manual mode requires a date entered for this edit.
const validFrom = ref(props.row.manual_status ? '' : props.row.valid_from ?? '')
const submitting = ref(false)
const error = ref('')
const requiresDate = computed(() => Boolean(props.row.manual_status) && !mode.value)
const dates = computed(() => validFrom.value
  ? passportDates(validFrom.value, props.row.validity_years, props.row.preparation_months)
  : null)
const expiry = computed(() => dates.value?.validUntil ?? props.row.valid_until)
const preparation = computed(() => dates.value?.preparationDate ?? props.row.preparation_date)
const { activate } = useFocusTrap(modal, () => true)

function close() {
  if (!submitting.value) emit('close')
}
function keydown(event: KeyboardEvent) {
  if (event.key === 'Escape') { event.preventDefault(); close() }
}
onMounted(async () => { document.addEventListener('keydown', keydown); await nextTick(); activate() })
onUnmounted(() => document.removeEventListener('keydown', keydown))

async function save() {
  if (submitting.value || !props.row.id || !props.row.updated_at) return
  error.value = ''
  if (requiresDate.value && !validFrom.value) {
    error.value = 'Укажите дату начала действия паспорта'
    return
  }
  if (validFrom.value && !dates.value) {
    error.value = 'Проверьте дату начала действия паспорта'
    return
  }
  submitting.value = true
  try {
    await api.updatePassport(props.row.id, {
      manual_status: mode.value || null,
      ...(validFrom.value ? { valid_from: validFrom.value } : {}),
      expected_updated_at: props.row.updated_at,
    })
    emit('saved')
  } catch (err) {
    error.value = normalizeError(err)
  } finally {
    submitting.value = false
  }
}
</script>

<template>
  <Teleport to="body">
    <div class="passport-overlay" @click.self="close">
      <section ref="modal" class="card passport-modal" role="dialog" aria-modal="true"
        aria-labelledby="passport-edit-title" tabindex="-1" :aria-busy="submitting">
        <header>
          <div>
            <h3 id="passport-edit-title">Редактирование паспорта</h3>
            <p>{{ row.full_name ?? 'Сотрудник' }}</p>
          </div>
          <button type="button" class="btn ghost" aria-label="Закрыть" :disabled="submitting" @click="close">×</button>
        </header>
        <form @submit.prevent="save">
          <label for="passport-mode">Статус паспорта</label>
          <select id="passport-mode" v-model="mode" :disabled="submitting">
            <option value="">По сроку действия (авто)</option>
            <option v-for="status in MANUAL_PASSPORT_STATUSES" :key="status" :value="status">
              {{ getPassportStatusMeta(status).label }}
            </option>
          </select>
          <p v-if="!mode" class="hint">
            По датам автоматически определяется один из трёх статусов —
            «{{ getPassportStatusMeta('ok').label }}», «{{ getPassportStatusMeta('requires_preparation').label }}»
            или «{{ getPassportStatusMeta('expired').label }}».
          </p>
          <p v-else class="hint">Статус сохраняется вручную. Автоматические мероприятия и напоминания приостановлены.</p>

          <label for="passport-valid-from">Дата выдачи / начала действия паспорта<span v-if="requiresDate"> *</span></label>
          <input id="passport-valid-from" v-model="validFrom" type="date" :disabled="submitting"
            :required="requiresDate" max="9994-12-31" aria-describedby="passport-date-hint" />
          <p id="passport-date-hint" class="hint">
            <template v-if="requiresDate">Для возврата к автоматическому расчёту укажите дату начала действия.</template>
            <template v-else-if="!validFrom">Можно оставить прежнюю дату окончания. Новая дата начала пересчитает срок действия.</template>
            Срок действия — {{ row.validity_years }} лет.
          </p>
          <p v-if="row.manual_status && row.valid_from" class="hint">Сохранённая дата начала: {{ formatShortDate(row.valid_from) }}</p>

          <dl class="passport-dates">
            <div><dt>Действителен до</dt><dd>{{ formatShortDate(expiry) }}</dd></div>
            <div><dt>{{ mode ? 'Подготовка при автоматическом расчёте' : 'Подготовка документов' }}</dt><dd>{{ formatShortDate(preparation) }}</dd></div>
          </dl>
          <p v-if="error" class="state error" role="alert">{{ error }}</p>
          <footer>
            <button type="button" class="btn ghost" :disabled="submitting" @click="close">Отмена</button>
            <button type="submit" class="btn" :disabled="submitting">{{ submitting ? 'Сохранение…' : 'Сохранить' }}</button>
          </footer>
        </form>
      </section>
    </div>
  </Teleport>
</template>

<style scoped>
.passport-overlay { position: fixed; inset: 0; z-index: 1000; background: rgba(15, 23, 42, .45); display: grid; place-items: center; padding: 1rem; }
.passport-modal { width: min(640px, 100%); max-height: calc(100dvh - 2rem); overflow: auto; padding: 1.5rem; }
header { display: flex; justify-content: space-between; align-items: flex-start; gap: 1rem; margin-bottom: 1.25rem; }
h3, header p { margin: 0; }
header p { margin-top: .35rem; color: var(--muted); }
form { display: grid; gap: .65rem; }
label { font-weight: 600; }
input, select { width: 100%; padding: .65rem .75rem; border: 1px solid var(--border); border-radius: 8px; background: var(--surface, #fff); color: inherit; font: inherit; }
.hint { margin: 0 0 .5rem; font-size: .875rem; color: var(--muted); }
.passport-dates { display: grid; gap: .75rem; padding: 1rem; border: 1px solid var(--border); border-radius: 10px; margin: .25rem 0; }
.passport-dates div { display: flex; justify-content: space-between; gap: 1rem; flex-wrap: wrap; }
dt { color: var(--muted); }
dd { margin: 0; font-weight: 600; }
footer { display: flex; justify-content: flex-end; gap: .5rem; margin-top: .75rem; }
</style>
