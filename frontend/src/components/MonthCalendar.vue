<script setup lang="ts">
import { computed } from 'vue'
import type { EventItem } from '@/types'
import { formatLocalDate, formatMonthYearLabel, humanizeDatesInText } from '@/utils/dates'
import { resolveEventStatus } from '@/utils/statuses'

const props = defineProps<{
  events: EventItem[]
  month: Date
  selectedDate?: string | null
}>()

const emit = defineEmits<{
  changeMonth: [value: Date]
  selectDay: [value: Date]
}>()

const weekdays = ['Пн', 'Вт', 'Ср', 'Чт', 'Пт', 'Сб', 'Вс']
const todayIso = formatLocalDate(new Date())

const monthLabel = computed(() => formatMonthYearLabel(props.month))
const monthNameYear = computed(() => monthLabel.value.replace(/\sг\.$/, ''))

const days = computed(() => {
  const year = props.month.getFullYear()
  const month = props.month.getMonth()
  const first = new Date(year, month, 1)
  const startOffset = (first.getDay() + 6) % 7
  const total = new Date(year, month + 1, 0).getDate()
  const cells: Array<{ date: Date | null; events: EventItem[] }> = []

  for (let i = 0; i < startOffset; i += 1) {
    cells.push({ date: null, events: [] })
  }

  for (let day = 1; day <= total; day += 1) {
    const date = new Date(year, month, day)
    const iso = formatLocalDate(date)
    cells.push({
      date,
      events: props.events.filter((event) => event.event_date === iso),
    })
  }
  return cells
})

function prevMonth() {
  emit('changeMonth', new Date(props.month.getFullYear(), props.month.getMonth() - 1, 1))
}

function nextMonth() {
  emit('changeMonth', new Date(props.month.getFullYear(), props.month.getMonth() + 1, 1))
}

function selectDay(date: Date) {
  emit('selectDay', date)
}

function dayClasses(date: Date) {
  const iso = formatLocalDate(date)
  return {
    selected: props.selectedDate === iso,
    today: todayIso === iso,
  }
}

function eventChipClasses(event: EventItem) {
  const status = resolveEventStatus(event.status, event.effective_status)
  const isOverdue = status === 'overdue'
  return {
    'event-chip--overdue': isOverdue,
    'event-chip--past': !isOverdue && event.event_date < todayIso,
  }
}
</script>

<template>
  <section class="calendar card">
    <header style="padding-bottom: 1rem;">
      <button class="btn ghost" type="button" aria-label="Предыдущий месяц" @click="prevMonth">←</button>
      <h2>{{ monthNameYear }} <span class="year-abbr">г.</span></h2>
      <button class="btn ghost" type="button" aria-label="Следующий месяц" @click="nextMonth">→</button>
    </header>

    <div class="weekdays">
      <span v-for="day in weekdays" :key="day">{{ day }}</span>
    </div>

    <Transition name="fade" mode="out-in">
    <div :key="monthLabel" class="grid">
      <article
        v-for="(cell, index) in days"
        :key="index"
        class="day"
        :class="{ muted: !cell.date }"
      >
        <button
          v-if="cell.date"
          type="button"
          class="day-button"
          :class="dayClasses(cell.date)"
          :aria-label="`Открыть ${formatLocalDate(cell.date)}`"
          @click="selectDay(cell.date)"
        >
          <div class="day-number">{{ cell.date.getDate() }}</div>
          <TransitionGroup name="fade" tag="div" class="events">
            <div
              v-for="event in cell.events.slice(0, 3)"
              :key="event.id"
              class="event-chip"
              :class="eventChipClasses(event)"
            >
              <span class="chip-title">{{ humanizeDatesInText(event.title) }}</span>
              <span v-if="event.employee_name" class="chip-person">{{ event.employee_name }}</span>
              <span v-if="eventChipClasses(event)['event-chip--overdue']" class="chip-status">Просрочено</span>
          </div>
          </TransitionGroup>
          <span v-if="cell.events.length > 3" class="more">+{{ cell.events.length - 3 }}</span>
        </button>
      </article>
    </div>
    </Transition>
  </section>
</template>

<style scoped>

.calendar { padding:16px; overflow:auto; height:100%; }
header { display:flex; align-items:center; justify-content:space-between; gap:8px; margin-bottom:8px; }
header h2 { margin:0; font-size:26px; line-height:32px; text-align:center; }
.weekdays,.grid { display:grid; grid-template-columns:repeat(7,minmax(0,1fr)); gap:6px; min-width:770px; }
.weekdays { margin-bottom:8px; }
.weekdays span { text-align:center; color:var(--muted); font-weight:600; }
.day { min-width:0; min-height:116px; }
.day.muted { background:var(--inactive-day); border-radius:10px; }
.day-button { width:100%; height:100%; min-height:116px; border:1px solid var(--border); border-radius:10px; padding:7px; background:var(--surface); text-align:left; display:flex; flex-direction:column; gap:5px; transition:border-color var(--transition),background var(--transition); }
.day-button:hover,.day-button.selected { border-color:var(--accent); box-shadow:inset 0 0 0 1px var(--accent); }
.day-button.today { background:var(--day-selected); color:white; }
.day-number { font-size:18px; font-weight:600; line-height:24px; color:var(--text); }
.day-button.today .day-number { color:white; font-size:20px; font-weight:700; }
.events { display:grid; gap:4px; width:100%; min-width:0; }
.event-chip { display:grid; gap:1px; font-size:13px; line-height:16px; padding:4px 5px; border-radius:6px; background:var(--accent-soft); color:var(--accent); min-width:0; }
.chip-title,.chip-person { overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
.chip-title { font-weight:600; }
.chip-person,.chip-status { font-size:12px; }
.event-chip--past { background:var(--neutral-soft); color:var(--muted); }
.event-chip--overdue { background:var(--danger-soft); color:var(--danger); }
.more { font-size:12px; font-weight:600; color:var(--muted); }
.today .more { color:white; }

</style>
