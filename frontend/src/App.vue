<script setup lang="ts">
import { RouterLink, RouterView } from 'vue-router'
</script>

<template>
  <div class="app-shell">
    <header class="app-header">
      <span class="brand">InterviewLoop</span>
      <nav>
        <RouterLink to="/">首页</RouterLink>
      </nav>
    </header>
    <RouterView />
  </div>
</template>

<style scoped>
.app-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 0 32px;
  height: 56px;
  border-bottom: 1px solid var(--color-border);
}

.brand {
  font-size: 18px;
  font-weight: 600;
}

nav a {
  color: var(--color-text);
  text-decoration: none;
  font-size: 14px;
}

nav a.router-link-exact-active {
  font-weight: 600;
}
</style>
