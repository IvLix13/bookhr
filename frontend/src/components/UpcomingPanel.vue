<script setup lang="ts">
import { computed, ref } from 'vue'
import EventDetailModal from '@/components/EventDetailModal.vue'
import type { EventItem } from '@/types'
import { calendarEventSummary } from '@/utils/calendarEvent'

const props = withDefaults(
  defineProps<{
    events: EventItem[]
    loading?: boolean
    embedded?: boolean
  }>(),
  { embedded: false },
)

const emit = defineEmits<{ changed: [] }>()
const openEventId = ref<number | null>(null)
const months = ['янв', 'фев', 'мар', 'апр', 'мая', 'июн', 'июл', 'авг', 'сен', 'окт', 'ноя', 'дек']

function compactDate(iso: string) {
  const [year, month, day] = iso.slice(0, 10).split('-').map(Number)
  if (!year || !month || !day || !months[month - 1]) return iso
  return [day, months[month - 1], year].join(' ')
}

const items = computed(() => props.events.map(event => ({
  ...calendarEventSummary(event),
  date: event.event_date,
  dateLabel: compactDate(event.event_date),
})))
</script>

<template>
  <section class="upcoming" :class="{ card: !embedded, embedded }">
    <h3 v-if="!embedded">Ближайшие события</h3>
    <div v-if="loading" class="empty" role="status">Загрузка…</div>
    <div v-else-if="!items.length" class="empty" role="status">Нет ближайших событий</div>
    <TransitionGroup v-else name="slide-up" tag="ul" class="list">
      <li v-for="item in items" :key="item.id">
        <button type="button" class="item" aria-haspopup="dialog" :title="item.detail"
          :aria-label="[item.dateLabel, item.detail].join(' · ')" @click="openEventId = item.id">
          <svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="currentColor"
            stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
            <rect x="2.5" y="4" width="19" height="17.5" rx="2.5" />
            <path d="M7.5 2v4m9-4v4M3 9h18" />
          </svg>
          <span class="summary">
            <time :datetime="item.date">{{ item.dateLabel }}</time>
            <span class="event-title">{{ item.title }}</span>
            <span v-if="item.person" class="person">{{ item.person }}</span>
          </span>
        </button>
      </li>
    </TransitionGroup>

    <EventDetailModal
      :open="openEventId != null"
      :event-id="openEventId"
      @close="openEventId = null"
      @changed="emit('changed')"
    />
  </section>
</template>

<style scoped>
.upcoming {
  --detail: color-mix(in srgb, var(--sidebar-accent) 70%, white);
  --light: color-mix(in srgb, var(--day-start) 78%, var(--sidebar-accent));
  container-type: inline-size;
  display: flex;
  flex-direction: column;
  min-width: 0;
  padding: 24px 12px 18px;
  color: var(--on-dark);
  background:
    radial-gradient(ellipse 42% 94px at 69% -6px, var(--light), transparent 82%),
    radial-gradient(ellipse 66% 154px at 60% -30px, var(--day-start), transparent 95%),
    linear-gradient(175deg, rgb(255 235 215 / 18%), transparent 105px),
    var(--agenda-bg);
  border: 0;
}
h3 {
  flex: none;
  margin: 2px 10px 21px;
  font-size: clamp(20px, 7.8cqi, 25px);
  font-weight: 700;
  letter-spacing: -.5px;
  line-height: 1.24;
  text-shadow: 0 1px 5px rgb(0 0 0 / 35%);
}
.empty { margin: 8px 10px; color: var(--on-dark-muted); }
.list {
  list-style: none;
  margin: 0;
  padding: 0;
  overflow-y: auto;
  overscroll-behavior: contain;
  scrollbar-width: thin;
  scrollbar-color: color-mix(in srgb, var(--detail) 45%, transparent) transparent;
  min-height: 0;
  max-height: var(--agenda-list-limit, 525px);
}
.item {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr);
  gap: clamp(12px, 6cqi, 22px);
  width: 100%;
  padding: 10px;
  text-align: left;
  color: inherit;
  background: transparent;
  border: 1px solid transparent;
  border-radius: var(--radius-md);
  transition: background-color var(--transition), border-color var(--transition);
}
.item:hover, .item:focus-visible {
  border-color: var(--detail);
  background-color: rgb(255 255 255 / 5%);
}
.item:focus-visible { outline: 2px solid var(--detail); outline-offset: -2px; }
.item svg { margin-top: 8px; color: var(--detail); }
.summary { display: grid; align-content: start; gap: 2px; overflow-wrap: anywhere; }
time { color: var(--detail); font-size: 15px; line-height: 20px; font-weight: 600; }
.event-title { font-size: 20px; font-weight: 700; line-height: 24px; letter-spacing: -.3px; }
.person { color: var(--on-dark-muted); font-size: 16px; line-height: 21px; }
@container (max-width: 290px) {
  h3 { margin-block: 0 14px; }
  .item { padding-block: 7px; }
}
@container (max-width: 250px) {
  h3 { margin-inline: 5px; }
  .item { padding-inline: 4px; gap: 10px; }
  .item svg { width: 21px; }
  .event-title { font-size: 17px; line-height: 22px; }
  .person { font-size: 14px; }
}
</style>
