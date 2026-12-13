<script setup lang="ts">
// Premier administrateur de plateforme : jeton d'amorçage à usage unique affiché sur la console
// de l'appliance (`sudo rackloom-token`). Le serveur vérifie le jeton et la longueur du mot de passe.
const api = useApi()
const session = useSession()
const token = ref('')
const email = ref('')
const displayName = ref('')
const password = ref('')
const confirm = ref('')
const error = ref<string | null>(null)
const busy = ref(false)

async function submit() {
  error.value = null
  if (password.value !== confirm.value) {
    error.value = 'Les deux mots de passe diffèrent.'
    return
  }
  busy.value = true
  try {
    await api.post('/auth/bootstrap', {
      token: token.value.trim(),
      email: email.value.trim(),
      display_name: displayName.value.trim(),
      password: password.value,
    })
    await api.post('/auth/login', { email: email.value.trim(), password: password.value })
    session.value = await api.get<SessionInfo>('/session')
    await navigateTo('/')
  } catch (e) {
    error.value = e instanceof ApiError && e.code === 'invalid_bootstrap_token'
      ? "Jeton invalide, expiré ou déjà utilisé. Nouveau jeton sur la console : sudo rackloom-token"
      : errorText(e)
  } finally {
    busy.value = false
    password.value = ''
    confirm.value = ''
  }
}
</script>

<template>
  <AuthShell>
    <form aria-labelledby="bootstrap-title" @submit.prevent="submit">
      <h1 id="bootstrap-title">Premier administrateur</h1>
      <p class="auth-lead">
        Saisissez le jeton d'amorçage affiché sur la console de l'appliance à la fin du premier
        démarrage (usage unique, 30 minutes). Nouveau jeton : <code>sudo rackloom-token</code>.
      </p>
      <div v-if="error" class="banner bad" role="alert">{{ error }}</div>
      <div class="field">
        <label for="token">Jeton d'amorçage</label>
        <input id="token" v-model="token" type="text" class="mono" autocomplete="off" spellcheck="false" required />
      </div>
      <div class="field">
        <label for="email">Adresse e-mail</label>
        <input id="email" v-model="email" type="email" autocomplete="username" required />
      </div>
      <div class="field">
        <label for="display-name">Nom affiché</label>
        <input id="display-name" v-model="displayName" type="text" autocomplete="name" maxlength="120" required />
      </div>
      <div class="field">
        <label for="password">Mot de passe (12 caractères minimum)</label>
        <PasswordInput id="password" v-model="password" autocomplete="new-password" minlength="12" required />
      </div>
      <div class="field">
        <label for="confirm">Confirmation</label>
        <PasswordInput id="confirm" v-model="confirm" autocomplete="new-password" minlength="12" required />
        <p v-if="confirm && password !== confirm" class="field-error" role="status">Les deux mots de passe diffèrent.</p>
      </div>
      <button type="submit" class="primary auth-submit" :disabled="busy" :aria-busy="busy" data-testid="bootstrap-submit">
        {{ busy ? 'Création…' : "Créer l'administrateur" }}
      </button>
      <p class="auth-note small"><NuxtLink to="/connexion">Retour à la connexion</NuxtLink></p>
    </form>
  </AuthShell>
</template>
