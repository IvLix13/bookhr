<script setup lang="ts">
import UpcomingPanel from '@/components/UpcomingPanel.vue'
import type { EventItem } from '@/types'
defineProps<{ events: EventItem[]; loading?: boolean }>()
defineEmits<{ changed: [] }>()
const today = new Date()
const month = new Intl.DateTimeFormat('ru-RU', { month: 'long' }).format(today)
const weekday = new Intl.DateTimeFormat('ru-RU', { weekday: 'long' }).format(today)
</script>
<template>
  <aside class="calendar-feed">
    <section class="date-card" aria-label="Сегодня">
      <span>Сегодня</span>
      <div class="date-number">{{ today.getDate() }}</div>
      <div class="date-caption">{{ month }}, {{ today.getFullYear() }}</div>
      <span class="weekday">{{ weekday }}</span>
    </section>
    <UpcomingPanel class="agenda" :events="events" :loading="loading" @changed="$emit('changed')" />
  </aside>
</template>
<style scoped>
.calendar-feed { display:flex; flex-direction:column; gap:16px; min-width:0; }
.date-card { position:relative; overflow:hidden; isolation:isolate; border-radius:14px; background:var(--nav-active); padding:20px 24px; color:var(--on-highlight); min-height:208px; display:flex; flex-direction:column; }
.date-card::after { content:''; position:absolute; z-index:-1; width:300px; height:220px; border-radius:50%; background:color-mix(in srgb, var(--highlight) 75%, var(--highlight-tint, white)); bottom:-125px; right:-36px; transform:rotate(-25deg); }
.date-number { font:600 92px/1 Georgia,serif; letter-spacing:-5px; }
.date-caption { font-size:20px; font-weight:600; }
.weekday { color:inherit; text-transform:capitalize; }
.agenda { flex:1; min-height:240px; }
@container (width > 1090px) {
  .agenda { contain:size; }
  .agenda :deep(.list) { max-height:none; min-height:0; }
}
@container (max-width:1090px) and (min-width:750px) { .calendar-feed { display:grid; grid-template-columns:minmax(240px,1fr) 2fr; align-items:start; } }
</style>
