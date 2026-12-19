<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { api } from '@/api/client'
import { normalizeError } from '@/api/errors'
import { MODULE_LABELS } from '@/utils/labels'
import type { SearchResult } from '@/types'
import SearchIco from '@/components/icons/Search.vue'

const emit = defineEmits<{ opened: [] }>()
const router = useRouter()
const route = useRoute()
const root = ref<HTMLElement | null>(null)
const trigger = ref<HTMLButtonElement | null>(null)
const input = ref<HTMLInputElement | null>(null)
const open = ref(false)
const query = ref('')
const term = computed(() => query.value.trim())
const results = ref<SearchResult[]>([])
const loading = ref(false)
const error = ref('')
const activeIndex = ref(-1)
const listboxId = 'global-search-listbox'
let previousFocus: HTMLElement | null = null

// Invalidate both the debounce and any pending response as soon as the query changes.
watch(term, (value, _, onCleanup) => {
  results.value = []
  activeIndex.value = -1
  error.value = ''
  loading.value = value.length >= 2
  if (!loading.value) return

  let current = true
  const timer = setTimeout(async () => {
    try {
      const response = await api.search(value)
      if (!current) return
      results.value = response.results
      activeIndex.value = results.value.length ? 0 : -1
    } catch (err) {
      if (current) error.value = normalizeError(err)
    } finally {
      if (current) loading.value = false
    }
  }, 300)
  onCleanup(() => {
    current = false
    clearTimeout(timer)
  })
}, { flush: 'sync' })

function typeLabel(type: string): string {
  const labels: Record<string, string> = {
    employee: MODULE_LABELS.employees,
    event: MODULE_LABELS.events,
    contract: MODULE_LABELS.contracts,
    passport: MODULE_LABELS.passports,
    grade: MODULE_LABELS.grades,
  }
  return labels[type] ?? type
}

function resolveRoute(result: SearchResult): string {
  if (result.route) return result.route
  switch (result.type) {
    case 'employee':
      return '/employees'
    case 'event':
      return '/events'
    case 'contract':
      return '/contracts'
    case 'passport':
      return '/passports'
    case 'grade':
      return '/grades'
    default:
      return '/'
  }
}

function openSearch() {
  if (!open.value) {
    previousFocus = document.activeElement instanceof HTMLElement ? document.activeElement : null
    open.value = true
    emit('opened')
  }
  void nextTick(() => input.value?.focus())
}

function closeSearch(restoreFocus = false) {
  if (!open.value) return
  open.value = false
  query.value = ''
  const target = previousFocus
  previousFocus = null
  if (restoreFocus) {
    void nextTick(() => {
      const focus = target?.isConnected && target !== document.body ? target : trigger.value
      focus?.focus()
    })
  }
}

function selectResult(result: SearchResult) {
  closeSearch()
  void router.push(resolveRoute(result))
}

function onOutside(event: Event) {
  if (open.value && !root.value?.contains(event.target as Node)) closeSearch()
}

function onGlobalShortcut(event: KeyboardEvent) {
  if (event.defaultPrevented || event.isComposing || !(event.metaKey || event.ctrlKey)) return
  if (event.code !== 'KeyK' && event.key.toLowerCase() !== 'k') return
  if (document.querySelector('dialog[open], [aria-modal="true"]:not([hidden])')) return
  event.preventDefault()
  openSearch()
}

function onInputKeydown(event: KeyboardEvent) {
  if (event.isComposing || !results.value.length) return
  if (event.key === 'Enter') {
    event.preventDefault()
    const result = results.value[activeIndex.value]
    if (result) selectResult(result)
    return
  }
  if (event.key !== 'ArrowDown' && event.key !== 'ArrowUp') return
  event.preventDefault()
  const next = activeIndex.value + (event.key === 'ArrowDown' ? 1 : -1)
  activeIndex.value = Math.max(0, Math.min(next, results.value.length - 1))
  root.value?.querySelectorAll<HTMLElement>('[role="option"]')[activeIndex.value]?.scrollIntoView?.({ block: 'nearest' })
}

watch(() => route.fullPath, () => closeSearch())
onMounted(() => {
  window.addEventListener('keydown', onGlobalShortcut)
  document.addEventListener('pointerdown', onOutside, true)
  document.addEventListener('focusin', onOutside)
})
onUnmounted(() => {
  window.removeEventListener('keydown', onGlobalShortcut)
  document.removeEventListener('pointerdown', onOutside, true)
  document.removeEventListener('focusin', onOutside)
})
</script>

<template>
  <div ref="root" class="global-search" :class="{ expanded: open }" role="search"
    @keydown.esc.stop.prevent="closeSearch(true)">
    <div class="search-field">
      <SearchIco :size="20" class="search-icon" />
      <button v-if="!open" ref="trigger" class="search-trigger" type="button" aria-label="Открыть поиск"
        aria-keyshortcuts="Control+k Meta+k" title="Открыть поиск (Ctrl+K)" @click="openSearch">
        <span>Поиск</span>
      </button>
      <template v-else>
        <input ref="input" v-model="query" class="search-input" type="search" role="combobox"
          aria-label="Глобальный поиск" placeholder="Поиск…" autocomplete="off"
          aria-autocomplete="list" :aria-expanded="results.length > 0"
          :aria-controls="results.length ? listboxId : undefined"
          :aria-activedescendant="activeIndex >= 0 ? 'search-result-' + activeIndex : undefined"
          @keydown="onInputKeydown" />
        <button type="button" class="close-btn" aria-label="Закрыть поиск" title="Закрыть поиск (Esc)"
          @click="closeSearch(true)">
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor"
            stroke-width="2" stroke-linecap="round" aria-hidden="true"><path d="M6 6l12 12M6 18L18 6"/></svg>
        </button>
      </template>
    </div>

    <div v-if="open && term" class="search-panel card">
      <div v-if="!results.length" class="search-state" role="status">
        <span v-if="term.length < 2">Введите хотя бы два символа</span>
        <span v-else-if="loading">Поиск…</span>
        <span v-else-if="error" class="error">{{ error }}</span>
        <span v-else>Ничего не найдено</span>
      </div>
      <ul v-else :id="listboxId" class="search-results" role="listbox" aria-label="Результаты поиска">
        <li v-for="(result, index) in results" :id="'search-result-' + index" :key="result.type + '-' + result.id"
          role="option" :aria-selected="index === activeIndex" :class="{ active: index === activeIndex }"
          @mousemove="activeIndex = index" @mousedown.prevent @click="selectResult(result)">
          <div class="result-main">
            <strong>{{ result.title }}</strong>
            <span v-if="result.subtitle" class="result-subtitle">{{ result.subtitle }}</span>
          </div>
          <span class="badge">{{ typeLabel(result.type) }}</span>
        </li>
      </ul>
    </div>
  </div>
</template>

<style scoped>
.global-search {
  position: relative;
  width: 104px;
  min-width: 0;
  transition: width 240ms var(--ease-out);
}
.global-search.expanded { width: 420px; }
.search-field {
  position: relative;
  display: flex;
  align-items: center;
  height: 40px;
  overflow: hidden;
  color: var(--muted);
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: var(--radius-md);
  transition: color var(--transition), border-color var(--transition),
    box-shadow var(--transition), background var(--transition);
}
.search-field:hover, .search-field:focus-within {
  color: var(--accent);
  border-color: var(--accent);
}
.global-search:not(.expanded) .search-field:hover { background: var(--accent-soft); }
.search-field:focus-within { box-shadow: 0 0 0 3px color-mix(in srgb, var(--accent) 14%, transparent); }
.search-icon { position: absolute; left: 12px; pointer-events: none; }
.search-trigger, .search-input, .close-btn {
  border: 0;
  color: inherit;
  background: transparent;
}
.search-trigger, .search-input {
  width: 100%;
  height: 100%;
  padding: 0 0 0 40px;
  text-align: left;
  outline: none;
}
.search-input { flex: 1; padding-right: 4px; caret-color: var(--accent); }
.search-input::placeholder { color: var(--muted); text-overflow: ellipsis; }
.search-input::-webkit-search-cancel-button { display: none; }
.close-btn {
  flex: 0 0 32px;
  height: 32px;
  margin-right: 3px;
  display: grid;
  place-items: center;
  color: var(--muted);
  border-radius: var(--radius-sm);
  outline-offset: -2px;
}
.close-btn:hover { color: var(--accent); background: var(--accent-soft); }
.search-panel {
  position: absolute;
  z-index: 1000;
  top: calc(100% + 8px);
  right: 0;
  width: max(100%, 320px);
  padding: 6px;
  animation: reveal 180ms var(--ease-out);
}
@keyframes reveal {
  from { opacity: 0; transform: translateY(-4px); }
  to { opacity: 1; transform: translateY(0); }
}
.search-state { color: var(--muted); padding: 10px 12px; font-size: 14px; overflow-wrap: anywhere; }
.error { color: var(--danger); }
.search-results {
  list-style: none;
  margin: 0;
  padding: 0;
  max-height: min(360px, 50dvh);
  overflow: auto;
  overscroll-behavior: contain;
}
.search-results li {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 12px;
  padding: 10px 12px;
  border-radius: var(--radius-md);
  cursor: pointer;
}
.search-results li.active { background: var(--accent-soft); }
.search-results .badge { flex: none; animation: none; }
.result-main { display: grid; gap: 3px; min-width: 0; font-size: 15px; }
.result-main strong { overflow-wrap: anywhere; font-weight: 600; }
.result-subtitle { color: var(--muted); font-size: 13px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }

@media (max-width: 760px) {
  .global-search:not(.expanded) { width: 40px; }
  .global-search:not(.expanded) .search-icon { left: 9px; }
  .search-trigger span { display: none; }
}
@container (max-width: 550px) {
  .global-search { position: static; }
  .search-panel { width: 100%; }
}
@container (max-width: 340px) {
  .global-search { position: absolute; left: 0; z-index: 1; }
  .global-search.expanded { width: 100%; }
  .search-results li { align-items: flex-start; flex-direction: column; gap: 4px; }
  .result-main { width: 100%; }
}
</style>

