<script setup lang="ts">
import NavItem from '@/components/NavItem.vue'
import {
  isSidebarNavItemActive,
  isSidebarNavItemVisible,
  resolveSidebarNavName,
  sidebarNavItems,
} from '@/config/sidebarNav'
import { MODULE_LABELS } from '@/utils/labels'
import { useAuthStore } from '@/stores/auth'
import { computed } from 'vue'
import { useRoute } from 'vue-router'

defineProps<{
  expanded: boolean
}>()

defineEmits<{
  'update:expanded': [value: boolean]
  toggle: []
}>()

const route = useRoute()
const auth = useAuthStore()

const visibleNavItems = computed(() =>
  sidebarNavItems.filter((item) => isSidebarNavItemVisible(item, auth)),
)

</script>

<template>
  <aside
    class="sidebar card"
    :class="{ expanded }"
    aria-label="Основная навигация"
  >
    <div class="brand-div">
      <svg class="brand" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linejoin="round" aria-hidden="true"><path d="M12 6c-3-2-6-2-10-1v14c4-1 7-1 10 1 3-2 6-2 10-1V5c-4-1-7-1-10 1Z"/><path d="M12 6v14"/></svg>
      <span v-if="expanded" class="brand-label">BookHR</span>
    </div>
    <nav id="sidebar-nav" class="sidebar-nav">
      <NavItem
        v-for="item in visibleNavItems"
        :key="resolveSidebarNavName(item, auth)"
        :name="resolveSidebarNavName(item, auth)"
        :label="MODULE_LABELS[item.labelKey]"
        :expanded="expanded"
        :active="isSidebarNavItemActive(item, route)"
        style="border-radius: 10px;"
      >
        <component :is="item.icon" />
      </NavItem>
    </nav>

    <div class="btn-box">
      <button
        type="button"
        class="toggle-btn"
        :aria-expanded="expanded"
        aria-controls="sidebar-nav"
        :aria-label="expanded ? 'Свернуть меню' : 'Развернуть меню'"
        @click="$emit('toggle')"
      >
        {{ expanded ? '← Свернуть' : '→' }}
      </button>
    </div>
  </aside>
</template>

<style scoped>
 .sidebar { width:100%; padding:16px 10px; display:flex; flex-direction:column; gap:16px; position:sticky; top:0; height:100dvh; min-height:0; background:var(--sidebar-bg); border:0; border-radius:0; color:var(--on-dark); }
.brand-div { display:flex; align-items:center; justify-content:center; gap:12px; min-height:48px; flex-shrink:0; }
.brand { width:30px; height:30px; color:var(--sidebar-accent); }
.brand-label { font-size:24px; font-weight:700; letter-spacing:-.5px; }
.sidebar-nav { display:flex; flex-direction:column; gap:5px; flex:1; min-height:0; overflow-y:auto; scrollbar-width:thin; }
.sidebar-nav :deep(.nav-item) { width:100%; flex-shrink:0; }
.btn-box { flex-shrink:0; }
.toggle-btn { width:100%; min-height:42px; border:1px solid color-mix(in srgb, var(--on-dark) 25%, transparent); background:transparent; border-radius:10px; color:var(--on-dark-muted); font-weight:600; }
.toggle-btn:hover { background:var(--sidebar-hover); color:white; }
.sidebar :deep(:focus-visible) { outline-color:var(--sidebar-accent); }

</style>
