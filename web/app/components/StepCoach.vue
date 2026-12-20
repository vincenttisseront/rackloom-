<script setup lang="ts">
// Accompagnement d'une étape d'assistant (ADR-0023) : l'aide fixe de l'étape, puis, à la demande,
// les conseils de l'assistant. Le serveur ne lui transmet que le besoin, revalide chaque suggestion
// et la consigne ; « Appliquer » ne fait que remplir le champ, la publication reste la seule décision.
const props = defineProps<{
  wizard: string
  step: string
  title?: string
  project?: string | null
  values?: Record<string, any>
  observed?: string[]
  help?: string[] | string | null
  readonly?: boolean
}>()
const emit = defineEmits<{ apply: [field: string, value: any, list: boolean] }>()

const api = useApi()
const guides = useState<Record<string, any>>('coach-guides', () => ({}))
const busy = ref(false)
const error = ref<string | null>(null)
const turn = ref<any | null>(null)
const decided = reactive<Record<number, 'applied' | 'dismissed'>>({})

const guideKey = computed(() => `${props.wizard}:${props.project || ''}`)
const guidance = computed<string | null>(() => {
  const g = guides.value[guideKey.value]
  return g?.steps?.find((s: any) => s.id === props.step)?.guidance || null
})
const helpLines = computed<string[]>(() => (Array.isArray(props.help) ? props.help : props.help ? [props.help] : []))
const open = computed(() => turn.value && turn.value.step === props.step)

onMounted(async () => {
  if (guides.value[guideKey.value]) return
  try {
    const q = props.project ? `?project=${encodeURIComponent(props.project)}` : ''
    guides.value = { ...guides.value, [guideKey.value]: await api.get(`/coach/wizards/${props.wizard}${q}`) }
  } catch {
    // L'aide fixe de l'étape reste affichée ; l'accompagnement est un plus, jamais un prérequis.
  }
})

watch(() => props.step, () => {
  error.value = null
})

async function ask() {
  busy.value = true
  error.value = null
  try {
    turn.value = await api.post('/coach/assist', {
      wizard: props.wizard,
      step: props.step,
      ...(props.project ? { project: props.project } : {}),
      values: props.values || {},
      observed: (props.observed || []).filter(c => /^[a-z][a-z0-9_]{1,40}$/.test(c)).slice(0, 20),
    })
    for (const k of Object.keys(decided)) delete decided[Number(k)]
  } catch (e) {
    error.value = errorText(e)
  } finally {
    busy.value = false
  }
}

async function decide(s: any, decision: 'applied' | 'dismissed') {
  if (!turn.value || decided[s.index]) return
  if (decision === 'applied') emit('apply', s.field, s.value, s.list)
  decided[s.index] = decision
  try {
    await api.post(`/coach/turns/${turn.value.turn_id}/feedback`, { index: s.index, decision })
  } catch {
    // La décision locale reste visible ; une décision déjà consignée n'est pas réécrite.
  }
}

function fix(c: any) {
  emit('apply', c.field, c.fix, false)
}
</script>

<template>
  <aside class="coach" :aria-label="`Accompagnement : ${title || step}`" data-testid="step-coach">
    <div class="coach-head">
      <span class="coach-title">Accompagnement</span>
      <SimBadge v-if="open && turn.simulated" title="Assistant fictif : conseils déterministes, aucun modèle réel" />
    </div>
    <p v-for="(h, i) in helpLines" :key="`h${i}`" class="small">{{ h }}</p>
    <p v-if="guidance && !helpLines.length" class="small">{{ guidance }}</p>

    <button
      v-if="!readonly"
      type="button"
      class="coach-ask"
      :disabled="busy"
      :data-testid="`coach-ask-${step}`"
      @click="ask"
    >
      <span aria-hidden="true">✦</span> {{ busy ? 'L’assistant relit l’étape…' : open ? 'Redemander conseil' : 'Demander conseil' }}
    </button>
    <p v-if="error" class="small bad-text" role="alert">{{ error }}</p>

    <div v-if="open" class="coach-body" role="status" aria-live="polite" data-testid="coach-turn">
      <p v-if="turn.notice" class="small coach-notice" :class="turn.outcome === 'rejected' ? 'bad-text' : 'muted'" data-testid="coach-notice">
        {{ turn.notice }}
      </p>
      <ul v-if="turn.checks.length" class="coach-list" aria-label="Contrôles du serveur">
        <li v-for="(c, i) in turn.checks" :key="`c${i}`" class="coach-check" data-testid="coach-check">
          <span class="badge warn">{{ c.label || c.field }}</span>
          <span class="small">{{ c.message }}</span>
          <button v-if="c.fix !== null && c.fix !== undefined && !readonly" type="button" class="link small" @click="fix(c)">
            Corriger : <span class="mono">{{ typeof c.fix === 'string' ? c.fix : JSON.stringify(c.fix) }}</span>
          </button>
        </li>
      </ul>
      <ul v-if="turn.tips.length" class="coach-list" aria-label="Conseils">
        <li v-for="(t, i) in turn.tips" :key="`t${i}`" class="small">{{ t }}</li>
      </ul>
      <ul v-if="turn.questions.length" class="coach-list" aria-label="Questions de l’assistant">
        <li v-for="(q, i) in turn.questions" :key="`q${i}`" class="small coach-question">{{ q }}</li>
      </ul>
      <ul v-if="turn.suggestions.length" class="coach-list" aria-label="Suggestions">
        <li v-for="s in turn.suggestions" :key="s.index" class="coach-sugg" :data-testid="`coach-suggestion-${s.field}`">
          <div>
            <span class="badge prov suggestion">Suggestion</span>
            <strong class="small">{{ s.label || s.field }}</strong>
            <span class="small mono">{{ s.list ? '+ ' : '' }}{{ s.display }}</span>
          </div>
          <p class="small muted">{{ s.why }}</p>
          <div v-if="!decided[s.index] && !readonly" class="row">
            <button type="button" class="small-btn" :data-testid="`coach-apply-${s.field}`" @click="decide(s, 'applied')">Appliquer</button>
            <button type="button" class="link small" :data-testid="`coach-dismiss-${s.field}`" @click="decide(s, 'dismissed')">Écarter</button>
          </div>
          <p v-else-if="decided[s.index]" class="small muted">
            {{ decided[s.index] === 'applied' ? 'Appliquée : relisez le champ, rien n’est publié.' : 'Écartée.' }}
          </p>
        </li>
      </ul>
      <p v-if="!turn.tips.length && !turn.questions.length && !turn.suggestions.length && !turn.checks.length && turn.outcome === 'ok'" class="small muted">
        Rien à signaler pour cette étape.
      </p>
      <p class="small muted coach-foot">
        Conseil consigné{{ turn.suite ? ` (suite ${turn.suite.slug}@${turn.suite.version})` : '' }} ; vos choix « Appliquer » et « Écarter » sont inscrits au journal d’audit. L’assistant ne publie, n’approuve et ne déclenche rien.
      </p>
    </div>
  </aside>
</template>
