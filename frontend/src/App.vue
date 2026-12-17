<script setup lang="ts">
import { RouterView } from 'vue-router'
import LiquidGrid from './components/LiquidGrid.vue';
</script>

<template>
  <div style="position: fixed; inset: 0; z-index: -1;">
    
  </div>
  <RouterView class="content"/>
</template>

<style>
body {
  scrollbar-width:thin;
  scrollbar-color: #2f6fed #f5f7fa;
  background-color: none;
}

.content{
  position: relative;
  z-index: 1;
}
</style>