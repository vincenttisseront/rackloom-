<script setup lang="ts">
import type { ActionOfferte } from "../echange/types";
import { cleAction } from "../echange/actions";

defineProps<{ actions?: ActionOfferte[] }>();
const emit = defineEmits<{ choisir: [action: ActionOfferte] }>();
</script>

<template>
  <div class="actions">
    <button
      v-for="action in actions ?? []"
      :key="cleAction(action)"
      type="button"
      @click="emit('choisir', action)"
    >
      {{ action.libelle }}
    </button>
  </div>
</template>
