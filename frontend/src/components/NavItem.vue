<script setup lang="ts">
defineProps<{ name: string; label: string; active?: boolean; expanded?: boolean }>()
</script>
<template>
  <RouterLink
    :to="{ name }"
    class="nav-item"
    :class="{ active, expanded }"
    :title="expanded ? undefined : label"
    :aria-current="active ? 'page' : undefined"
  >
    <span class="nav-icon">
      <slot />
    </span>
    <span v-if="expanded" class="nav-label">{{ label }}</span>
  </RouterLink>
</template>

<style scoped>

.nav-item { position:relative; display:flex; align-items:center; justify-content:center; gap:10px; padding:12px 8px; min-height:44px; border-radius:10px; color:var(--on-dark-muted); transition:background var(--transition),color var(--transition); }
.nav-item.expanded { justify-content:flex-start; padding:10px 12px; }
.nav-icon { display:grid; place-items:center; flex:0 0 22px; width:22px; height:22px; }
.nav-item :deep(.icon) { width:22px; height:22px; }
.nav-label { font-size:15px; line-height:20px; font-weight:500; overflow-wrap:anywhere; }
.nav-item:hover { color:white; background:var(--sidebar-hover); }
.nav-item.active { color:var(--on-highlight); background:var(--nav-active); font-weight:600; }
.nav-item.active .nav-label { font-weight:600; }

</style>
