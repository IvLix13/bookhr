<script setup lang="ts">
import { ref } from 'vue'
import EventDetailModal from '@/components/EventDetailModal.vue'
import type { EventItem } from '@/types'
import { formatShortDate } from '@/utils/dates'
import { labelEventType } from '@/utils/labels'

withDefaults(
  defineProps<{
    events: EventItem[]
    loading?: boolean
    embedded?: boolean
  }>(),
  { embedded: false },
)

const emit = defineEmits<{
  changed: []
}>()

const openEventId = ref<number | null>(null)

function openEvent(id: number) {
  openEventId.value = id
}

function closeEvent() {
  openEventId.value = null
}

function onEventChanged() {
  emit('changed')
}
</script>

<template>
  <section class="upcoming" :class="{ card: !embedded, embedded }">
    <header v-if="!embedded">
      <h3>Ближайшие события</h3>
    </header>
    <div v-if="loading" class="empty">Загрузка...</div>
    <div v-else-if="!events.length" class="empty">Нет ближайших событий</div>
    <TransitionGroup v-else name="slide-up" tag="ul" class="list">
      <li v-for="event in events" :key="event.id">
        <button type="button" class="item" @click="openEvent(event.id)">
          <div>
            <p class="event-title">{{ event.title }}</p>
            <p>{{ event.employee_name ?? 'Без сотрудника' }}</p>
          </div>
          <div class="meta">
            <span class="badge">{{ labelEventType(event.event_type) }}</span>
            <time style="font-size: 14px;">{{ formatShortDate(event.event_date) }}</time>
          </div>
        </button>
      </li>
    </TransitionGroup>

    <EventDetailModal
      :open="openEventId != null"
      :event-id="openEventId"
      @close="closeEvent"
      @changed="onEventChanged"
    />
  </section>
</template>

<style scoped>

.upcoming { background:var(--agenda-bg); border:0; color:white; padding:20px; display:flex; flex-direction:column; min-width:0; }
header h3 { margin:0 0 12px; font-size:20px; }
.list { list-style:none; margin:0; padding:0; display:grid; gap:8px; max-height:525px; overflow:auto; }
.item { width:100%; display:grid; gap:8px; text-align:left; color:inherit; background:#303234; border:1px solid #434547; border-radius:10px; padding:12px; }
.item:hover { background:#40403E; }
.item:focus-visible { outline-color:var(--sidebar-accent); }
.item p,.empty { margin:0; color:var(--on-dark-muted); font-size:13px; }
.item .event-title { font-size:14px; color:white; font-weight:600; }
.meta { display:flex; gap:8px; flex-wrap:wrap; justify-content:space-between; align-items:center; color:var(--on-dark-muted); }
.meta .badge { color:var(--sidebar-accent); background:color-mix(in srgb, var(--accent-fill) 20%, var(--agenda-bg)); }

</style>
