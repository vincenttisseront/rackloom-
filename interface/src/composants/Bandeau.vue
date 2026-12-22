<script setup lang="ts">
import type { Bandeau } from "../echange/types";

defineProps<{ bandeau?: Bandeau | null }>();
</script>

<template>
  <div v-if="bandeau?.visible" class="bandeau" role="status">{{ bandeau.libelle }}</div>
</template>
