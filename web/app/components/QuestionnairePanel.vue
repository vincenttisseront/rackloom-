<script setup lang="ts">
// Questionnaire dérivé du template (ADR-0022) : les seules questions que le service rend nécessaires,
// avec leur accompagnement. Une suggestion tirée de la fiche projet reste à confirmer dans le formulaire.
const props = defineProps<{ project: string; template: string | null; environment: string | null; inputs: Record<string, any> }>()
const emit = defineEmits<{ apply: [p: { path: string; value: any }] }>()
const api = useApi()
const q = ref<any | null>(null)
const error = ref<string | null>(null)
let timer: ReturnType<typeof setTimeout> | null = null

async function refresh() {
  if (!props.template) { q.value = null; return }
  try {
    q.value = await api.post(`/projects/${props.project}/questionnaire`, {
      template: props.template,
      ...(props.environment ? { environment: props.environment } : {}),
      inputs: props.inputs,
    })
    error.value = null
  } catch (e) {
    error.value = errorText(e)
  }
}
watch(() => [props.template, props.environment, JSON.stringify(props.inputs)], () => {
  if (timer) clearTimeout(timer)
  timer = setTimeout(refresh, 250)
}, { immediate: true })
const tone: Record<string, string> = { answered: 'ok', missing: 'bad', optional: 'neutral' }
const label: Record<string, string> = { answered: 'Répondu', missing: 'À répondre', optional: 'Facultatif' }
</script>

<template>
  <section v-if="props.template" class="card" aria-labelledby="questionnaire-title" data-testid="questionnaire">
    <h2 id="questionnaire-title">Questions de cadrage</h2>
    <p v-if="error" class="small muted">{{ error }}</p>
    <template v-else-if="q">
      <p class="small">
        <span class="badge" :class="q.remaining ? 'warn' : 'ok'" data-testid="questionnaire-remaining">
          {{ q.remaining ? `${q.remaining} question(s) restante(s)` : 'Toutes les questions requises ont une réponse' }}
        </span>
        <span v-if="q.context_version" class="small muted"> · fiche projet v{{ q.context_version }} prise en compte</span>
        <NuxtLink v-else :to="`/projets/${props.project}/cadrage`" class="small"> · remplir la fiche projet</NuxtLink>
      </p>
      <div class="table-scroll">
        <table>
          <thead><tr><th scope="col">Question</th><th scope="col">État</th><th scope="col">Accompagnement</th></tr></thead>
          <tbody>
            <tr v-for="x in q.questions" :key="x.field" :data-testid="`question-${x.field.split('/').pop()}`" :class="{ next: x.field === q.next_question }">
              <td>
                {{ x.question }}
                <div v-if="x.answer_label" class="small muted">{{ x.answer_label }}</div>
              </td>
              <td><span class="badge" :class="tone[x.status]">{{ label[x.status] }}</span></td>
              <td class="small">
                {{ x.help }}
                <div v-if="x.suggestion && x.status !== 'answered'">
                  <button type="button" class="small" :data-testid="`use-suggestion-${x.field.split('/').pop()}`"
                          @click="emit('apply', { path: x.field, value: x.suggestion.value })">
                    Reprendre « {{ x.suggestion.value }} » ({{ x.suggestion.source }})
                  </button>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </template>
  </section>
</template>

<style scoped>
tr.next td { background: var(--warn-soft); }
</style>
