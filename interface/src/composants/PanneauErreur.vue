<script setup lang="ts">
import type { ErreurLisible } from "../echange/types";

defineProps<{ erreur: ErreurLisible | null }>();
</script>

<template>
  <div v-if="erreur" class="erreur" role="alert">
    <p>{{ erreur.motif }}</p>
    <p class="meta">{{ erreur.qui_doit_agir }}</p>
    <p class="meta">{{ erreur.action_suivante }}</p>
  </div>
</template>
