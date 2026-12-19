<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useUiStore } from '@/stores/ui'
import { useRoute, useRouter } from 'vue-router'
import { useAuthStore } from '@/stores/auth'
import CalendarFeedPanel from '@/components/CalendarFeedPanel.vue'
import DayEventsModal from '@/components/DayEventsModal.vue'
import EventDetailModal from '@/components/EventDetailModal.vue'
import MonthCalendar from '@/components/MonthCalendar.vue'
import PageState from '@/components/PageState.vue'
import { api } from '@/api/client'
import { useAsyncResource } from '@/composables/useAsyncResource'
import type { EventItem } from '@/types'
import { loadCalendarEvents } from '@/utils/calendar'
import { formatLocalDate, monthRange } from '@/utils/dates'

const auth = useAuthStore()
const route = useRoute()
const router = useRouter()

const month = ref(new Date())
const events = ref<EventItem[]>([])
const upcoming = ref<EventItem[]>([])
const selectedDate = ref<string | null>(null)
const dayModalOpen = ref(false)
const ui = useUiStore()

const calendarResource = useAsyncResource<{ events: EventItem[]; upcoming: EventItem[] }>()

const openEventId = computed(() => {
  const raw = route.query.event
  const value = Array.isArray(raw) ? raw[0] : raw
  if (typeof value === 'string' && value.trim()) {
    const parsed = Number(value)
    return Number.isFinite(parsed) ? parsed : null
  }
  return null
})

async function loadEvents() {
  const { from, to } = monthRange(month.value)
  await calendarResource.execute(async () => {
    const [monthData, upcomingData] = await Promise.all([
      loadCalendarEvents(from, to),
      api.upcomingEvents(8) as Promise<EventItem[]>,
    ])
    return {
      events: monthData,
      upcoming: upcomingData,
    }
  })
  if (calendarResource.data.value) {
    events.value = calendarResource.data.value.events
    upcoming.value = calendarResource.data.value.upcoming
  }
}

function openDay(date: Date) {
  selectedDate.value = formatLocalDate(date)
  dayModalOpen.value = true
}

function closeDayModal() {
  dayModalOpen.value = false
}

function closeEventModal() {
  const nextQuery = { ...route.query }
  delete nextQuery.event
  void router.replace({ query: nextQuery })
}

async function onDayChanged() {
  await loadEvents()
  ui.refreshAttention()
}

async function onEventChanged() {
  await loadEvents()
  ui.refreshAttention()
}

async function onFeedChanged() {
  await loadEvents()
  ui.refreshAttention()
}
watch(() => ui.calendarRevision, loadEvents)

onMounted(loadEvents)
</script>

<template>
  <div class="calendar-page">
    <p class="calendar-warning" v-if="auth.user?.role === 'viewer' && auth.user.calendar_access?.available === false" role="status">Не удалось определить ваш отдел. Обратитесь к администратору.</p>
    <PageState
      :loading="calendarResource.isLoading()"
      :refreshing="calendarResource.isRefreshing()"
      :error="calendarResource.error.value"
      @retry="loadEvents()"
    >
      <MonthCalendar
        :events="events"
        :month="month"
        :selected-date="selectedDate"
        @change-month="(value: Date) => { month = value; loadEvents() }"
        @select-day="openDay"
      />
    </PageState>
    <CalendarFeedPanel
      :events="upcoming"
      :loading="calendarResource.isBusy()"
      @changed="onFeedChanged"
    />
    <DayEventsModal
      :open="dayModalOpen"
      :date="selectedDate ?? formatLocalDate(new Date())"
      @close="closeDayModal"
      @changed="onDayChanged"
    />
    <EventDetailModal
      :open="openEventId != null"
      :event-id="openEventId"
      @close="closeEventModal"
      @changed="onEventChanged"
    />
  </div>
</template>

<style scoped>

.calendar-page { display:grid; grid-template-columns:minmax(0,1fr) clamp(300px, 25cqi, 340px); gap:16px; align-items:stretch; }
.calendar-page > * { min-width:0; }
.calendar-page > .page-state { display:grid; grid-template-columns:minmax(0,1fr); }
.calendar-warning { grid-column:1/-1; }
@container(max-width: 1090px) { .calendar-page { grid-template-columns:minmax(0,1fr); } }

</style>
