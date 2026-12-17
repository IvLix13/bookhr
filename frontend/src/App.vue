<script setup lang="ts">
import { RouterView } from 'vue-router'
</script>

<template>
  <div style="position: fixed; inset: 0; z-index: -1;">
    
  </div>
  <RouterView class="content"/>
</template>

<style>
body {
  scrollbar-width:thin;
  scrollbar-color: var(--accent) #f5f7fa;
  background-color: none;
}

.content{
  position: relative;
  z-index: 1;
}
</style>
