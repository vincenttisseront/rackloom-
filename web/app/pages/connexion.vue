<script setup lang="ts">
const api = useApi()
const session = useSession()
const route = useRoute()
const email = ref('')
const password = ref('')
const error = ref<string | null>(null)
const busy = ref(false)
const oidc = ref<{ enabled: boolean; sso_available: boolean; login_path: string } | null>(null)
const setup = ref<{ profile: string; bootstrap_required: boolean; directory_login?: boolean } | null>(null)
// ADR-0021 : avec l'annuaire comme source, l'identifiant de l'annuaire (sAMAccountName, uid) est accepté.
const directoryLogin = computed(() => Boolean(setup.value?.directory_login))
const ssoReady = computed(() => Boolean(oidc.value?.enabled && oidc.value.sso_available))
const modes = computed(() => {
  const m: string[] = []
  if (ssoReady.value) m.push('SSO')
  if (directoryLogin.value) m.push('Annuaire')
  m.push('Compte local')
  return m.length > 1 ? m : []
})

onMounted(async () => {
  try {
    setup.value = await api.get('/auth/setup')
  } catch {
    setup.value = null
  }
  try {
    oidc.value = await api.get('/auth/oidc')
  } catch {
    oidc.value = null
  }
  const err = typeof route.query.oidc_error === 'string' ? route.query.oidc_error : null
  if (err) error.value = `Connexion SSO refusée (${err}).`
})

async function login() {
  busy.value = true
  error.value = null
  try {
    await api.post('/auth/login', { email: email.value.trim(), password: password.value })
    session.value = await api.get<SessionInfo>('/session')
    const next = typeof route.query.suite === 'string' && route.query.suite.startsWith('/') && !route.query.suite.startsWith('//') ? route.query.suite : '/'
    await navigateTo(next)
  } catch (e) {
    error.value = e instanceof ApiError && e.status === 401
      ? (directoryLogin.value ? 'Identifiant ou mot de passe incorrect.' : 'Identifiants incorrects.')
      : errorText(e)
  } finally {
    busy.value = false
    password.value = ''
  }
}

function ssoLogin() {
  const suite = typeof route.query.suite === 'string' ? route.query.suite : '/'
  const q = suite.startsWith('/') && !suite.startsWith('//') ? `?return_to=${encodeURIComponent(suite)}` : ''
  window.location.href = `/api/v1/auth/oidc/login${q}`
}
</script>

<template>
  <AuthShell>
    <form aria-labelledby="login-title" @submit.prevent="login">
      <h1 id="login-title">Connexion</h1>
      <p class="auth-lead">Accédez à votre espace Rackloom.</p>
      <p v-if="modes.length" class="auth-modes small" data-testid="login-modes">
        Modes disponibles : {{ modes.join(' · ') }}
      </p>

      <div v-if="setup?.bootstrap_required" class="banner warn" role="status" data-testid="bootstrap-banner">
        Aucun administrateur n'existe encore.
        <NuxtLink to="/amorcage">Créer l'administrateur avec le jeton d'amorçage</NuxtLink>
        affiché sur la console de l'appliance.
      </div>
      <div v-if="error" class="banner bad" role="alert">{{ error }}</div>
      <div
        v-if="oidc?.enabled && !oidc.sso_available"
        class="banner warn"
        role="status"
        data-testid="sso-down-banner"
      >
        SSO indisponible. Utilisez un compte local autorisé par une intervention d'urgence (F14),
        ou contactez un opérateur console.
      </div>

      <template v-if="ssoReady">
        <button type="button" class="primary auth-sso" data-testid="oidc-login" @click="ssoLogin">
          <svg viewBox="0 0 24 24" width="16" height="16" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3 4 6v6c0 4.4 3.4 8.3 8 9 4.6-.7 8-4.6 8-9V6l-8-3Z" /><path d="m9 12 2 2 4-4" /></svg>
          Se connecter avec SSO
        </button>
        <p class="auth-sep">ou avec un compte {{ directoryLogin ? "de l'annuaire ou local" : 'local' }}</p>
      </template>

      <div class="field">
        <label for="email">{{ directoryLogin ? 'Identifiant ou adresse e-mail' : 'Adresse e-mail' }}</label>
        <input
          id="email"
          v-model="email"
          :type="directoryLogin ? 'text' : 'email'"
          autocomplete="username"
          autocapitalize="none"
          spellcheck="false"
          required
          :placeholder="directoryLogin ? 'jdupont ou jdupont@exemple.fr' : 'prenom.nom@exemple.fr'"
          :aria-describedby="directoryLogin ? 'directory-hint' : undefined"
        />
        <p v-if="directoryLogin" id="directory-hint" class="hint" data-testid="directory-login-hint">
          Compte de l’annuaire : votre identifiant habituel (par exemple celui de votre session Windows) et son mot de
          passe. Compte local : adresse e-mail et mot de passe Rackloom.
        </p>
      </div>
      <div class="field">
        <label for="password">Mot de passe</label>
        <PasswordInput id="password" v-model="password" required />
      </div>
      <button
        type="submit"
        :class="['auth-submit', ssoReady ? '' : 'primary']"
        :disabled="busy"
        :aria-busy="busy"
        data-testid="local-login"
      >
        {{ busy ? 'Connexion…' : 'Se connecter' }}
      </button>

      <div class="auth-note small">
        <p>Accès réservé aux opérateurs autorisés. Chaque connexion est journalisée.</p>
        <details v-if="setup?.profile === 'demo'" data-testid="demo-note" open>
          <summary>Démonstration locale</summary>
          Identités en <code>@demo.invalid</code>, mots de passe générés à l'installation
          (<code>.lab/demo-credentials.txt</code>). SSO OIDC : IdP Dex local (mot de passe IdP
          <code>rackloom-oidc-lab</code>).
        </details>
      </div>
    </form>
  </AuthShell>
</template>
