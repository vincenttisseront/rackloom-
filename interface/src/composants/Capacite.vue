<script setup lang="ts">
import type { CapaciteIndisponible } from "../echange/types";

defineProps<{ capacite: CapaciteIndisponible }>();
</script>

<template>
  <p>
    <span v-if="capacite.nom || capacite.libelle">{{ capacite.nom || capacite.libelle }}</span>
    <span v-if="(capacite.nom || capacite.libelle) && capacite.niveau_libelle"> </span>
    <span v-if="capacite.niveau_libelle" class="indisponible">{{ capacite.niveau_libelle }}</span>
  </p>
</template>
