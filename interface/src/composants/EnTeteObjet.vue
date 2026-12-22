<script setup lang="ts">
import type { ObjetVisible } from "../echange/types";

defineProps<{ objet: ObjetVisible }>();
</script>

<template>
  <header>
    <h1>{{ objet.libelle }}</h1>
    <p class="meta">{{ objet.identite_lisible }}</p>
    <p class="meta">{{ objet.qui_doit_agir }}</p>
    <p class="meta">{{ objet.action_suivante }}</p>
    <p v-if="objet.niveau_preuve" class="meta">{{ objet.niveau_preuve }}</p>
    <p v-if="objet.badge_simule?.visible" class="meta">{{ objet.badge_simule.libelle }}</p>
  </header>
</template>
