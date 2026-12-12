<script setup lang="ts">
// Heure d'exécution demandée (ADR-0023, évolution 10). Un « pas avant » visible de l'approbateur, modifiable
// tant que la demande n'est pas approuvée ; le démarrage attend aussi la fenêtre suivante, et l'admission
// revérifie tout au démarrage réel.
const props = defineProps<{ changeId: string, project: string, state?: string }>()
const api = useApi()
const data = ref<any | null>(null)
const error = ref<string | null>(null)
const busy = ref(false)
const editing = ref(false)
const form = reactive({ at: '', remind: 60, reason: '' })
const REMIND: Record<number, string> = { 0: 'aucun rappel', 15: '15 minutes avant', 60: '1 heure avant', 240: '4 heures avant', 1440: 'la veille' }

function localInput(d: Date) {
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`
}
async function load() {
  data.value = await api.get(`/changes/${props.changeId}/schedule`)
}
onMounted(() => load().catch((e) => { error.value = errorText(e) }))
watch(() => props.state, () => load().catch(() => {}))

function edit() {
  const base = data.value?.not_before ? new Date(data.value.not_before) : new Date(Date.now() + 2 * 3600_000)
  form.at = localInput(base)
  form.remind = data.value?.remind_minutes ?? 60
  form.reason = ''
  editing.value = true
}
async function save(clear = false) {
  busy.value = true
  error.value = null
  try {
    data.value = await api.put(`/changes/${props.changeId}/schedule`, {
      not_before: clear ? null : new Date(form.at).toISOString(),
      remind_minutes: Number(form.remind),
      reason: form.reason.trim() || (clear ? 'Dès que possible' : ''),
    })
    editing.value = false
  } catch (e) {
    error.value = errorText(e)
  } finally {
    busy.value = false
  }
}
const coachValues = computed(() => (form.reason ? { reason: form.reason } : {}))
</script>

<template>
  <section v-if="data" class="card" aria-labelledby="schedule-title" data-testid="schedule-panel">
    <h2 id="schedule-title">Heure d’exécution</h2>
    <div v-if="error" class="banner bad" role="alert">{{ error }}</div>
    <dl class="kv">
      <dt>Demandée</dt>
      <dd data-testid="schedule-not-before">{{ data.not_before ? `pas avant ${dateTime(data.not_before)}` : 'dès que possible' }}<span v-if="data.set_by" class="small muted"> · par {{ data.set_by }}<template v-if="data.reason"> : {{ data.reason }}</template></span></dd>
      <dt>Démarrage prévu</dt>
      <dd data-testid="schedule-effective">{{ data.effective_start ? dateTime(data.effective_start) : '—' }}<span class="small muted"> · après approbation, si l’admission l’accepte</span></dd>
      <template v-if="data.not_before"><dt>Rappel</dt><dd>{{ REMIND[data.remind_minutes] || data.remind_minutes }}</dd></template>
    </dl>
    <p v-if="data.note" class="small muted" data-testid="schedule-note">{{ data.note }}</p>
    <p v-if="data.locked_reason" class="small muted" data-testid="schedule-locked">{{ data.locked_reason }}.</p>
    <div v-if="data.editable && !editing" class="actions">
      <button type="button" data-testid="schedule-edit" @click="edit">{{ data.not_before ? 'Changer l’heure' : 'Planifier plus tard' }}</button>
      <button v-if="data.not_before" type="button" :disabled="busy" data-testid="schedule-clear" @click="save(true)">Dès que possible</button>
    </div>
    <div v-if="editing" class="question" data-testid="schedule-form">
      <div class="q-main">
        <div class="row2">
          <div><label for="sch-at" class="q-label">Pas avant</label><input id="sch-at" v-model="form.at" type="datetime-local" data-testid="schedule-at"></div>
          <div>
            <label for="sch-remind" class="q-label">Rappel</label>
            <select id="sch-remind" v-model.number="form.remind" data-testid="schedule-remind">
              <option v-for="m in data.remind_choices" :key="m" :value="m">{{ REMIND[m] || m }}</option>
            </select>
          </div>
        </div>
        <p class="small muted">Heure de votre navigateur ; l’environnement suit {{ data.timezone }}.</p>
        <label for="sch-reason" class="q-label">Motif <span class="small muted">(requis, visible de l’approbateur)</span></label>
        <input id="sch-reason" v-model="form.reason" type="text" maxlength="300" placeholder="Trafic faible le soir, utilisateurs prévenus" data-testid="schedule-reason">
        <div class="actions">
          <button type="button" @click="editing = false">Annuler</button>
          <button type="button" class="primary" :disabled="busy || !form.at || form.reason.trim().length < 3" data-testid="schedule-save" @click="save()">Enregistrer l’heure</button>
        </div>
      </div>
      <StepCoach wizard="planification" step="heure" title="Heure d’exécution" :project="project" :values="coachValues" @apply="(f: string, v: any) => { if (f === 'reason') form.reason = v }" />
    </div>
  </section>
</template>

<style scoped>
.question { display: grid; grid-template-columns: minmax(0, 3fr) minmax(0, 2fr); gap: 1rem; padding: 0.85rem 0; border-top: 1px solid var(--border); }
.q-label { display: block; font-weight: 500; margin: 0.6rem 0 0.35rem; }
.q-main { min-width: 0; }
.row2 { display: grid; grid-template-columns: 1fr 1fr; gap: 0.75rem; }
.actions { margin-top: 0.75rem; }
@media (max-width: 720px) {
  .question, .row2 { grid-template-columns: minmax(0, 1fr); }
}
</style>
