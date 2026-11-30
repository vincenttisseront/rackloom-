<script setup lang="ts">
// Demande le mot de passe quand le serveur exige une preuve fraîche, puis rejoue l'action.
import { StepUpCancelled } from '~/composables/useStepUp'

const api = useApi()
const session = useSession()
const { pending } = useStepUp()
const dialog = ref<HTMLDialogElement | null>(null)
const password = ref('')
const error = ref<string | null>(null)
const busy = ref(false)
const sso = ref(false)

watch(pending, async (p) => {
  error.value = null
  password.value = ''
  if (p) {
    try {
      sso.value = Boolean((await api.get('/auth/oidc'))?.enabled)
    } catch {
      sso.value = false
    }
    await nextTick()
    if (dialog.value && !dialog.value.open) dialog.value.showModal()
  } else if (dialog.value?.open) {
    dialog.value.close()
  }
})

async function confirm() {
  const p = pending.value
  if (!p || !password.value) return
  busy.value = true
  error.value = null
  try {
    const up = await api.post('/auth/reauth', { password: password.value })
    if (session.value && up?.csrf_token) session.value = { ...session.value, csrf_token: up.csrf_token }
    password.value = ''
    pending.value = null
    try {
      p.resolve(await p.retry())
    } catch (e) {
      p.reject(e)
    }
  } catch (e) {
    error.value = errorText(e)
  } finally {
    busy.value = false
  }
}

async function viaSso() {
  try {
    const res = await api.post(`/auth/oidc/reauth?return_to=${encodeURIComponent(location.pathname + location.hash)}`)
    if (res?.authorization_url) location.assign(res.authorization_url)
  } catch (e) {
    error.value = errorText(e)
  }
}

function cancel() {
  const p = pending.value
  pending.value = null
  p?.reject(new StepUpCancelled())
}
</script>

<template>
  <dialog ref="dialog" aria-labelledby="step-up-title" data-testid="step-up-dialog" @cancel.prevent="cancel">
    <form @submit.prevent="confirm">
      <h2 id="step-up-title">Confirmez votre identité</h2>
      <p class="hint">
        Pour {{ pending?.action || 'cette action' }}, Rackloom demande votre mot de passe
        (preuve valable cinq minutes).
      </p>
      <div class="field">
        <label for="step-up-password">Mot de passe</label>
        <input
          id="step-up-password"
          v-model="password"
          type="password"
          autocomplete="current-password"
          required
          data-testid="step-up-password"
        >
      </div>
      <p v-if="error" class="field-error" role="alert">{{ error }}</p>
      <div class="actions end">
        <button v-if="sso" type="button" class="link" @click="viaSso">Utiliser le SSO</button>
        <button type="button" @click="cancel">Annuler</button>
        <button type="submit" class="primary" :disabled="busy || !password" data-testid="step-up-confirm">
          Confirmer
        </button>
      </div>
    </form>
  </dialog>
</template>

<style scoped>
.actions.end { justify-content: flex-end; }
h2 { margin-top: 0; }
</style>
