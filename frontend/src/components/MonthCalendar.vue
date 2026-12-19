<script setup lang="ts">
import { computed } from 'vue'
import type { EventItem } from '@/types'
import { formatDisplayDate, formatLocalDate, formatMonthYearLabel, humanizeDatesInText } from '@/utils/dates'
import { getEventStatusMeta, resolveEventStatus } from '@/utils/statuses'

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
const visibleLimit = 3

// Colours follow the event type even when the title has been edited manually.
const calendarTypes: Record<string, { label: string; tone: 'cream' | 'gray' | 'rose' }> = {
  grade: { label: 'Грейд', tone: 'cream' },
  award: { label: 'Поощрение', tone: 'cream' },
  contract: { label: 'Договор', tone: 'gray' },
  contract_signing: { label: 'Договор', tone: 'gray' },
  passport: { label: 'Паспорт', tone: 'gray' },
  report: { label: 'Рапорт', tone: 'rose' },
  attestation: { label: 'Аттестация', tone: 'rose' },
  attestation_preparation: { label: 'Док. аттест.', tone: 'cream' },
}

function compactName(name: string) {
  const [surname, ...names] = name.split(/\s+/)
  if (names.length === 0 || names.length > 2 || names.some(part => part.includes('.'))) return name
  return [surname, ...names.map(part => part.charAt(0).toUpperCase() + '.')].join(' ')
}

function eventPreview(event: EventItem) {
  const status = resolveEventStatus(event.status, event.effective_status)
  const name = event.employee_name?.trim() || ''
  const title = humanizeDatesInText(event.title)
  const automatic = event.source === 'rule' || event.source === 'rule_engine'
  const type = calendarTypes[event.event_type]
  const label = event.grade_event_kind === 'preparation' ? 'Подг. грейда' : type?.label
  const contractToday = event.event_date === todayIso &&
    (event.event_type === 'contract' || event.event_type === 'contract_signing')
  const overdue = status === 'overdue'
  return {
    id: event.id,
    tone: overdue ? 'rose' : contractToday ? 'cream' : type?.tone,
    title: automatic && name && label ? label : title,
    person: compactName(name),
    detail: [title, name && !title.includes(name) ? name : '', getEventStatusMeta(status).label].filter(Boolean).join(' · '),
    overdue,
    past: !overdue && event.event_date < todayIso,
  }
}

const days = computed(() => {
  const year = props.month.getFullYear()
  const month = props.month.getMonth()
  const offset = (new Date(year, month, 1).getDay() + 6) % 7
  const total = new Date(year, month + 1, 0).getDate()
  const count = Math.ceil((offset + total) / 7) * 7
  const byDate = new Map<string, EventItem[]>()
  for (const event of props.events) {
    const list = byDate.get(event.event_date)
    if (list) list.push(event)
    else byDate.set(event.event_date, [event])
  }

  return Array.from({ length: count }, (_, index) => {
    const date = new Date(year, month, index - offset + 1)
    const iso = formatLocalDate(date)
    const inMonth = date.getMonth() === month
    const events = inMonth ? byDate.get(iso) ?? [] : []
    const previews = events.slice(0, visibleLimit).map(eventPreview)
    const more = events.length - previews.length
    const description = previews.map(item => item.detail)
    if (more) description.push('Ещё ' + more)
    return {
      date, iso, inMonth, previews, more,
      label: ['Открыть ' + formatDisplayDate(iso), ...description].join('. '),
    }
  })
})

function changeMonth(offset: number) {
  emit('changeMonth', new Date(props.month.getFullYear(), props.month.getMonth() + offset, 1))
}
</script>

<template>
  <section class="calendar card" aria-label="Календарь на месяц">
    <header>
      <button class="btn ghost" type="button" aria-label="Предыдущий месяц" title="Предыдущий месяц" @click="changeMonth(-1)">
        <svg viewBox="0 0 24 24" aria-hidden="true"><path d="m15 5-7 7 7 7" /></svg>
      </button>
      <h2 aria-live="polite">{{ monthNameYear }} <span class="year-abbr">г.</span></h2>
      <button class="btn ghost" type="button" aria-label="Следующий месяц" title="Следующий месяц" @click="changeMonth(1)">
        <svg viewBox="0 0 24 24" aria-hidden="true"><path d="m9 5 7 7-7 7" /></svg>
      </button>
    </header>

    <div class="calendar-scroll">
      <div class="month-sheet">
        <div class="weekdays">
          <span v-for="day in weekdays" :key="day">{{ day }}</span>
        </div>
        <Transition name="fade" mode="out-in">
          <div :key="monthLabel" class="grid">
            <div v-for="cell in days" :key="cell.iso" class="day" :class="{ muted: !cell.inMonth }">
              <button
                v-if="cell.inMonth"
                type="button"
                class="day-button"
                :class="{ selected: selectedDate === cell.iso, today: todayIso === cell.iso }"
                :aria-current="todayIso === cell.iso ? 'date' : undefined"
                :aria-pressed="selectedDate === cell.iso"
                :aria-label="cell.label"
                @click="emit('selectDay', cell.date)"
              >
                <time class="day-number" :datetime="cell.iso">{{ cell.date.getDate() }}</time>
                <span v-for="item in cell.previews" :key="item.id" class="event-chip" :data-tone="item.tone"
                  :class="{ 'event-chip--overdue': item.overdue, 'event-chip--past': item.past }" :title="item.detail">
                  <span class="marker" aria-hidden="true">{{ item.overdue ? '!' : '' }}</span>
                  <span class="chip-title">{{ item.title }}</span>
                  <span v-if="item.person" class="chip-person">{{ item.person }}</span>
                </span>
                <span v-if="cell.more" class="more">+{{ cell.more }}</span>
              </button>
              <time v-else class="day-number" :datetime="cell.iso" aria-hidden="true">{{ cell.date.getDate() }}</time>
            </div>
          </div>
        </Transition>
      </div>
    </div>
  </section>
</template>

<style scoped>
.calendar {
  --line: color-mix(in srgb, var(--muted) 27%, var(--surface));
  display: flex;
  flex-direction: column;
  padding: 20px 10px 10px;
  height: 100%;
  min-width: 0;
}
header { display: flex; align-items: center; gap: 16px; margin: 0 4px 24px; }
header h2 { margin: 0; font-size: 26px; line-height: 32px; letter-spacing: -.5px; text-align: center; }
header button { flex: none; display: grid; place-items: center; width: 46px; height: 40px; padding: 0; }
header svg { width: 20px; height: 20px; fill: none; stroke: currentColor; stroke-width: 2.5; stroke-linecap: round; stroke-linejoin: round; }
.calendar-scroll { overflow-x: auto; display: flex; flex: 1; }
.month-sheet {
  display: flex;
  flex-direction: column;
  min-width: 756px;
  width: 100%;
  overflow: hidden;
  border: 1px solid var(--line);
  border-radius: 9px;
}
.weekdays, .grid {
  display: grid;
  grid-template-columns: repeat(7, minmax(0, 1fr));
  gap: 1px;
  background: var(--line);
}
.weekdays { border-bottom: 1px solid var(--line); }
.weekdays span { padding: 12px 0; text-align: center; font-size: 17px; font-weight: 700; background: var(--surface); }
.grid { flex: 1; grid-auto-rows: minmax(clamp(100px, 12.5vh, 120px), auto); }
.day { container-type: inline-size; display: grid; min-width: 0; background: var(--surface); }
.day-button, .day.muted { padding: 6px 5px 7px; }
.day-button {
  display: flex;
  flex-direction: column;
  gap: 4px;
  min-width: 0;
  border: 0;
  text-align: left;
  background: transparent;
  color: var(--text);
  transition: box-shadow var(--transition), background-color var(--transition);
}
.day-number { display: block; padding-left: 7px; font-size: 18px; font-weight: 600; line-height: 24px; }
.day.muted { color: color-mix(in srgb, var(--muted) 68%, var(--surface)); }
.day-button:hover:not(.today) { background: color-mix(in srgb, var(--accent-soft) 46%, var(--surface)); }
.day-button.selected:not(.today) { box-shadow: inset 0 0 0 2px var(--accent); border-radius: 7px; }
.day-button:focus-visible { outline-offset: -3px; }
.day-button.today {
  background: linear-gradient(155deg, var(--day-start), var(--day-selected) 32%, var(--day-end));
  border-radius: 8px;
  padding: 8px clamp(3px, 50cqi - 50px, 7px);
  color: white;
  outline-color: white;
}
.today .day-number { font-size: 20px; font-weight: 700; }
.event-chip {
  display: grid;
  grid-template-columns: 10px minmax(0, 1fr);
  align-items: center;
  gap: 1px 5px;
  width: 100%;
  padding: 6px;
  border-radius: 7px;
  color: var(--text);
  background: var(--chip-bg, var(--accent-soft));
  font-size: 13px;
  line-height: 16px;
}
.event-chip[data-tone="cream"] { --chip-bg: #fcf0df; --dot: #c48d50; }
.event-chip[data-tone="gray"] { --chip-bg: #eceff1; --dot: #9f9f9f; }
.event-chip[data-tone="rose"] { --chip-bg: #fee5e4; --dot: #bc655a; }
html[data-theme="dark"] .event-chip[data-tone="cream"] { --chip-bg: var(--warning-soft); --dot: #eeb674; }
html[data-theme="dark"] .event-chip[data-tone="gray"] { --chip-bg: var(--neutral-soft); --dot: #b2b9c4; }
html[data-theme="dark"] .event-chip[data-tone="rose"] { --chip-bg: var(--danger-soft); --dot: #f4968a; }
.marker {
  width: 9px;
  height: 9px;
  border-radius: 50%;
  background: var(--dot, color-mix(in srgb, var(--accent) 70%, var(--highlight)));
}
.chip-title, .chip-person { grid-column: 2; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.chip-title { font-weight: 600; letter-spacing: -.2px; }
.chip-person { font-size: 12px; }
.event-chip--past { background: var(--chip-bg, var(--neutral-soft)); color: var(--muted); }
.event-chip--past .marker { background: var(--dot, var(--muted)); }
.event-chip--overdue .marker {
  width: 11px;
  height: 11px;
  background: var(--danger);
  color: var(--surface);
  text-align: center;
  font: bold 10px/11px system-ui, sans-serif;
}
.more { padding-left: 7px; font-size: 12px; font-weight: 600; }
.today .more { align-self: flex-start; padding: 1px 7px; background: var(--day-end); border-radius: 6px; }
@container (max-width: 125px) {
  .day-button { padding-inline: 3px; }
  .event-chip { padding-inline: 3px; column-gap: 3px; }
  .chip-person { letter-spacing: -.2px; }
}
@container (max-width: 460px) {
  .calendar { padding-top: 12px; }
  header { gap: 6px; margin: 0 0 12px; justify-content: space-between; }
  header h2 { font-size: 18px; line-height: 22px; }
  header button { width: 40px; }
}
</style>
