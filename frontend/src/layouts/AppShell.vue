<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import LogoutDialog from '@/components/LogoutDialog.vue'
import AppearancePanel from '@/components/AppearancePanel.vue'
import { useAppearance } from '@/composables/useAppearance'
import GlobalSearch from '@/components/GlobalSearch.vue'
import Sidebar from '@/components/Sidebar.vue'
import AttentionPanel from '@/components/AttentionPanel.vue'
import ToastViewport from '@/components/ToastViewport.vue'
import { useAuthStore } from '@/stores/auth'
import { useUiStore } from '@/stores/ui'
import { storeToRefs } from 'pinia'
import { useRoute } from 'vue-router'
import { isSidebarNavItemActive, sidebarNavItems } from '@/config/sidebarNav'
import { MODULE_LABELS } from '@/utils/labels'
import Exit from '@/components/icons/Exit.vue'

const auth = useAuthStore()
const ui = useUiStore()
const appearanceOpen = ref(false)
const logoutOpen = ref(false)
const { preferences, update, reducedMotion, storageError } = useAppearance(() => auth.user?.id)
const route = useRoute()
const { sidebarExpanded } = storeToRefs(ui)
const compact = ref(false)
const attentionOpen = ref(false)
const attentionTotal = ref<number | null>(null)
const eventOpen = ref(false)
const panel = ref<InstanceType<typeof AttentionPanel> | null>(null)
const bell = ref<HTMLButtonElement | null>(null)
const profile = ref<HTMLDetailsElement | null>(null)
const attentionRoot = ref<HTMLElement | null>(null)
const expanded = computed(() => sidebarExpanded.value && !compact.value)
const title = computed(() => {
  if (route.name === 'import-employees' || route.name === 'import-rewards') return 'Импорт из Excel'
  if (route.name === 'personal-document-errors') return 'Недостатки в личном деле'
  if (route.name === 'grade-catalog') return MODULE_LABELS.gradeCatalog
  if (route.name === 'onboarding-create') return 'Создание плана'
  if (route.name === 'onboarding') return 'План работы ввода в должность'
  const item = sidebarNavItems.find(item => isSidebarNavItemActive(item, route))
  return item ? MODULE_LABELS[item.labelKey] : 'BookHR'
})
const userName = computed(() => auth.user?.full_name || auth.user?.username || '')
const initials = computed(() => userName.value.trim().split(/\s+/).slice(0,2).map(part => part[0]?.toUpperCase()).join(''))
const bellLabel = computed(() => attentionTotal.value == null ? 'Требует внимания — количество недоступно' : `Требует внимания: ${attentionTotal.value}`)

function adjustLayout() { compact.value = window.innerWidth < 760 }
function toggleSidebar() {
  if (compact.value) { compact.value = false; if (!sidebarExpanded.value) ui.toggleSidebar() }
  else ui.toggleSidebar()
}
function recordsChanged() {
  // Calendar and the attention modal already refresh via their changed events.
  if (route.name !== 'calendar' && !eventOpen.value) void panel.value?.reload()
}
function closeAttention(restoreFocus = false) {
  attentionOpen.value = false
  if (restoreFocus) bell.value?.focus()
}
function closeHeaderMenus() {
  closeAttention()
  if (profile.value) profile.value.open = false
}
function toggleAttention() {
  if (attentionOpen.value) closeAttention()
  else { attentionOpen.value = true; if (attentionTotal.value == null && !panel.value?.isBusy()) void panel.value?.reload() }
}
function outside(event: PointerEvent) {
  if (attentionOpen.value && !eventOpen.value && !attentionRoot.value?.contains(event.target as Node)) closeAttention()
}
function keyboard(event: KeyboardEvent) {
  if (event.key === 'Escape' && attentionOpen.value && !eventOpen.value) {
    closeAttention(true)
    event.preventDefault()
  }
}
function onAttentionChanged() { ui.refreshCalendar() }
watch(() => ui.attentionRevision, () => { void panel.value?.reload() })
watch(() => route.name, () => { logoutOpen.value = false; appearanceOpen.value = false; closeAttention(); void panel.value?.reload() })
watch(() => auth.user?.id, () => { logoutOpen.value = false; appearanceOpen.value = false; attentionTotal.value = null; closeAttention(); eventOpen.value = false })
onMounted(() => {
  adjustLayout()
  window.addEventListener('resize', adjustLayout)
  window.addEventListener('bookhr:records-changed', recordsChanged)
  document.addEventListener('pointerdown', outside)
  document.addEventListener('keydown', keyboard)
})
onBeforeUnmount(() => {
  window.removeEventListener('resize', adjustLayout)
  window.removeEventListener('bookhr:records-changed', recordsChanged)
  document.removeEventListener('pointerdown', outside)
  document.removeEventListener('keydown', keyboard)
})
function openLogout() {
  closeHeaderMenus()
  // The menu item is hidden once the profile closes. Restore focus to its summary instead.
  profile.value?.querySelector('summary')?.focus()
  logoutOpen.value = true
}
</script>

<template>
  <div class="shell" :class="{ 'sidebar-expanded': expanded }">
    <a class="skip-link" href="#main-content">Перейти к содержимому</a>
    <Sidebar :expanded="expanded" @toggle="toggleSidebar" />
    <main id="main-content">
      <header class="topbar">
        <h1>{{ title }}</h1>
        <div class="topbar-actions">
          <GlobalSearch @opened="closeHeaderMenus" />
          <button type="button" class="palette" title="Внешний вид" aria-label="Внешний вид"
            aria-haspopup="dialog" :aria-expanded="appearanceOpen" aria-controls="appearance-panel"
            @click="closeHeaderMenus(); appearanceOpen = true">
            <svg viewBox="0 0 24 24" width="23" height="23" fill="none" stroke="currentColor"
              stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
              <path d="M12 2a10 10 0 0 0 0 20c1.9 0 2.5-1.6 1.5-3.1a2.1 2.1 0 0 1 1.8-3.3h2.1c3 0 4.6-2 4.6-4.8C22 5.9 17.4 2 12 2Z"/>
              <g fill="currentColor" stroke="none">
                <circle cx="6.8" cy="12.5" r="1.35"/><circle cx="8.6" cy="8" r="1.35"/>
                <circle cx="13.2" cy="6.7" r="1.35"/><circle cx="17.4" cy="9.5" r="1.35"/>
              </g>
            </svg>
          </button>
          <div ref="attentionRoot" class="attention-root">
            <button ref="bell" type="button" class="bell" :aria-label="bellLabel" :title="bellLabel" :aria-expanded="attentionOpen" aria-controls="header-attention" @click="toggleAttention">
              <svg viewBox="0 0 24 24" width="23" height="23" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M18 8a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9"/><path d="M10 21h4"/></svg>
              <span v-if="attentionTotal != null && attentionTotal > 0" class="bell-count">{{ attentionTotal > 99 ? '99+' : attentionTotal }}</span>
              <span v-else-if="attentionTotal == null" class="bell-unknown">?</span>
            </button>
            <div v-show="attentionOpen" id="header-attention" class="attention-popover card">
              <AttentionPanel v-if="auth.user" :key="auth.user.id" ref="panel" @total="attentionTotal = $event" @event-open="eventOpen = $event" @changed="onAttentionChanged" />
            </div>
          </div>
          <details ref="profile" class="user-block">
            <summary :title="userName">
              <span class="avatar" aria-hidden="true">{{ initials }}</span>
              <span class="profile-name">{{ userName }}</span><span aria-hidden="true" class="chevron">⌄</span>
            </summary>
            <div class="profile-menu card">
              <button class="btn ghost" type="button" aria-haspopup="dialog" @click="openLogout">Выйти <Exit /></button>
            </div>
          </details>
        </div>
      </header>
      <RouterView v-slot="{ Component }">
        <Transition name="fade" mode="out-in"><component :is="Component" /></Transition>
      </RouterView>
    </main>
    <Teleport to="body">
      <Transition name="modal">
        <LogoutDialog v-if="logoutOpen" @close="logoutOpen = false" />
      </Transition>
      <Transition name="appearance">
        <AppearancePanel v-if="appearanceOpen" :settings="preferences" :reduced-motion="reducedMotion"
          :storage-error="storageError" @change="update" @close="appearanceOpen = false" />
      </Transition>
    </Teleport>
    <ToastViewport />
  </div>
</template>

<style scoped>
.shell { --sidebar-width:84px; min-height:100dvh; display:grid; grid-template-columns:var(--sidebar-width) minmax(0,1fr); transition:grid-template-columns var(--transition); }
.shell.sidebar-expanded { --sidebar-width:240px; }
main { min-width:0; padding:16px; container-type:inline-size; }
.skip-link { position:absolute; left:-9999px; top:0; background:var(--surface); color:var(--text); padding:8px 12px; border-radius:8px; z-index:3000; }
.skip-link:focus { left:16px; top:16px; }
.topbar { display:flex; justify-content:space-between; align-items:center; gap:16px; margin-bottom:16px; min-height:52px; }
.topbar h1 { margin:0; font-size:36px; line-height:44px; letter-spacing:-.8px; overflow-wrap:anywhere; }
.topbar-actions {
  position:relative;
  container-type:inline-size;
  display:flex;
  align-items:center;
  justify-content:flex-end;
  gap:12px;
  flex:1 0 min(100%, 490px);
  min-width:0;
}
.attention-root,.user-block { position:relative; flex:none; }
.palette, .bell { flex:none; position:relative; display:grid; place-items:center; width:44px; height:44px; background:var(--surface); border:1px solid var(--border); border-radius:10px; color:var(--text); }
.palette:hover,.palette[aria-expanded=true],.bell:hover,.bell[aria-expanded=true] { background:var(--accent-soft); color:var(--accent); }
.bell-count,.bell-unknown { position:absolute; top:-6px; right:-6px; background:var(--danger-fill); color:white; min-width:20px; height:20px; border-radius:10px; padding:0 4px; font-size:11px; font-weight:700; display:grid; place-items:center; border:1px solid var(--surface); }
.bell-unknown { background:var(--control-border); }
.attention-popover { position:absolute; right:0; top:54px; width:min(460px,calc(100vw - 24px)); z-index:1000; max-height:calc(100dvh - 100px); overflow:auto; }
.attention-popover :deep(.attention) { border:0; box-shadow:none; }
.user-block summary { display:flex; align-items:center; gap:9px; cursor:pointer; list-style:none; }
.user-block summary::-webkit-details-marker { display:none; }
.avatar { border-radius:50%; width:42px; height:42px; background:var(--nav-active); color:var(--on-highlight); font-weight:700; display:grid; place-items:center; }
.profile-name { font-weight:600; max-width:170px; overflow-wrap:anywhere; }
.chevron { color:var(--muted); }
.profile-menu { position:absolute; top:54px; right:0; z-index:1001; padding:8px; }
.profile-menu .btn { display:flex; align-items:center; gap:12px; }
@media(max-width:1250px) { .topbar h1 { font-size:28px; line-height:36px; } .profile-name { display:none; } .topbar-actions { flex-basis:min(100%, 355px); } }
@media(max-width:1000px) { .topbar { flex-wrap:wrap; } .topbar-actions { gap:8px; } .attention-popover { position:fixed; top:112px; right:12px; max-height:calc(100dvh - 124px); } }
@media(max-width:760px) { main { padding:12px; } .shell { --sidebar-width:64px; } .shell.sidebar-expanded { --sidebar-width: min(240px, 45vw); } .topbar-actions { flex-basis:100%; } .attention-popover { position:fixed; top:112px; right:12px; max-height:calc(100dvh - 124px); } }
@container (max-width: 340px) {
  .global-search.expanded ~ :is(.palette, .attention-root, .user-block) { opacity:0; pointer-events:none; }
}
@container (max-width: 220px) {
  .chevron { display:none; }
  .palette, .bell, .avatar { width:38px; height:38px; }
}
@container (max-width: 180px) {
  .global-search:not(.expanded) { width:34px; }
  .palette, .bell, .avatar { width:32px; height:34px; }
}
</style>
