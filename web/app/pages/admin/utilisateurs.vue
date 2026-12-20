<script setup lang="ts">
// Comptes locaux et rôles. Attribuer un rôle est une action sensible (F12) : le serveur exige une
// preuve fraîche ; l'écran la demande alors en place, sans quitter la page.
const api = useApi()
const users = ref<any[]>([])
const projects = ref<{ id: string; slug: string; name: string }[]>([])
const error = ref<string | null>(null)
const notice = ref<string | null>(null)
const busy = ref(false)

const ROLE_LABELS: Record<string, string> = {
  operator: 'Opérateur',
  approver: 'Approbateur',
  auditor: 'Auditeur',
  project_admin: 'Administrateur de projet',
  connector_admin: 'Administrateur des connecteurs',
  template_author: 'Auteur de templates',
  template_publisher: 'Publieur de templates',
  platform_admin: 'Administrateur de plateforme',
}
const ROLE_HELP: Record<string, string> = {
  operator: 'Décrit des besoins et déploie dans un projet.',
  approver: 'Approuve les plans d’un projet.',
  auditor: 'Lit le journal d’audit (global ou par projet).',
  project_admin: 'Administre un projet et ses connecteurs.',
  connector_admin: 'Configure les connecteurs d’un projet.',
  template_author: 'Conçoit des templates dans l’atelier.',
  template_publisher: 'Publie les versions de templates.',
  platform_admin: 'Administre toute l’appliance.',
}
const ORIGIN_LABELS: Record<string, string> = { local: 'Local', sso: 'SSO', ldap: 'Annuaire', scim: 'SCIM' }
const PROJECT_ROLES = ['operator', 'approver', 'project_admin', 'connector_admin']
const GLOBAL_ROLES = ['auditor', 'template_author', 'template_publisher', 'platform_admin']

const createForm = reactive({ email: '', display_name: '', password: '' })
const grantForm = reactive({ user_id: '', role: 'operator', project_id: '' })
const needsProject = computed(() => PROJECT_ROLES.includes(grantForm.role))

const reauth = reactive({ open: false, password: '', error: '' as string })
let pending: (() => Promise<void>) | null = null

async function load() {
  users.value = await api.get('/users')
  const envs = await api.get('/admin/environments').catch(() => []) as any[]
  const seen = new Map<string, { id: string; slug: string; name: string }>()
  for (const e of envs) if (e.project && !seen.has(e.project.id)) seen.set(e.project.id, e.project)
  projects.value = [...seen.values()]
  if (!grantForm.project_id && projects.value[0]) grantForm.project_id = projects.value[0].id
}

onMounted(async () => {
  try {
    await load()
  } catch (e) {
    error.value = errorText(e)
  }
})

async function withFreshProof(action: () => Promise<void>) {
  try {
    await action()
  } catch (e) {
    if (e instanceof ApiError && (e.code === 'reauth_required' || e.code === 'reauth_stale')) {
      pending = action
      reauth.open = true
      reauth.error = ''
      return
    }
    throw e
  }
}

async function confirmReauth() {
  reauth.error = ''
  try {
    await api.post('/auth/reauth', { password: reauth.password })
    reauth.open = false
    reauth.password = ''
    const action = pending
    pending = null
    if (action) await run(action)
  } catch (e) {
    reauth.error = errorText(e)
  }
}

async function run(action: () => Promise<void>) {
  busy.value = true
  error.value = null
  notice.value = null
  try {
    await withFreshProof(action)
  } catch (e) {
    error.value = errorText(e)
  } finally {
    busy.value = false
  }
}

function createUser() {
  return run(async () => {
    const r = await api.post('/users', { ...createForm }) as { id: string }
    notice.value = `Compte ${createForm.email} créé. Attribuez-lui maintenant un rôle.`
    grantForm.user_id = r.id
    createForm.email = ''
    createForm.display_name = ''
    createForm.password = ''
    await load()
  })
}

function grantRole() {
  return run(async () => {
    await api.post('/role-bindings', {
      user_id: grantForm.user_id,
      role: grantForm.role,
      project_id: needsProject.value ? grantForm.project_id : null,
    })
    const u = users.value.find(x => x.id === grantForm.user_id)
    notice.value = `Rôle ${ROLE_LABELS[grantForm.role]} attribué à ${u?.display_name || 'l’utilisateur'}.`
    await load()
  })
}

function revoke(binding: any, user: any) {
  return run(async () => {
    await api.post(`/role-bindings/${binding.id}/revoke`, {})
    notice.value = `Rôle ${ROLE_LABELS[binding.role] || binding.role} retiré à ${user.display_name}. Ses sessions sont invalidées.`
    await load()
  })
}

function projectName(slug: string | null) {
  if (!slug) return 'Toute la plateforme'
  return projects.value.find(p => p.slug === slug)?.name || slug
}
</script>

<template>
  <div>
    <div class="page-head">
      <div>
        <h1>Utilisateurs et rôles</h1>
        <p class="small muted">
          Comptes de l’appliance. Les comptes peuvent aussi être créés par le SSO ou importés d’un annuaire LDAPS,
          avec des rôles venant de leurs groupes (<NuxtLink to="/admin/source-utilisateurs">Source des utilisateurs</NuxtLink>).
        </p>
      </div>
    </div>
    <div v-if="error" class="banner bad" role="alert">{{ error }}</div>
    <div v-if="notice" class="banner ok" role="status" data-testid="users-notice">{{ notice }}</div>

    <div class="grid-2">
      <section class="card" aria-labelledby="create-title">
        <h2 id="create-title">1. Créer un compte</h2>
        <form class="stack" @submit.prevent="createUser">
          <label>Adresse e-mail<input v-model="createForm.email" type="email" required autocomplete="off" data-testid="user-email"></label>
          <label>Nom affiché<input v-model="createForm.display_name" required maxlength="120" data-testid="user-name"></label>
          <label>
            Mot de passe initial
            <input v-model="createForm.password" type="password" required minlength="12" autocomplete="new-password" data-testid="user-password">
            <span class="small muted">12 caractères au moins ; à transmettre à la personne par un canal sûr.</span>
          </label>
          <div><button type="submit" class="primary" :disabled="busy" data-testid="user-create">Créer le compte</button></div>
        </form>
      </section>

      <section class="card" aria-labelledby="grant-title">
        <h2 id="grant-title">2. Attribuer un rôle</h2>
        <form class="stack" @submit.prevent="grantRole">
          <label>
            Utilisateur
            <select v-model="grantForm.user_id" required data-testid="grant-user">
              <option value="" disabled>Choisir…</option>
              <option v-for="u in users" :key="u.id" :value="u.id">{{ u.display_name }} ({{ u.email }})</option>
            </select>
          </label>
          <label>
            Rôle
            <select v-model="grantForm.role" data-testid="grant-role">
              <optgroup label="Dans un projet">
                <option v-for="r in PROJECT_ROLES" :key="r" :value="r">{{ ROLE_LABELS[r] }}</option>
              </optgroup>
              <optgroup label="Sur toute la plateforme">
                <option v-for="r in GLOBAL_ROLES" :key="r" :value="r">{{ ROLE_LABELS[r] }}</option>
              </optgroup>
            </select>
            <span class="small muted">{{ ROLE_HELP[grantForm.role] }}</span>
          </label>
          <label v-if="needsProject">
            Projet
            <select v-model="grantForm.project_id" required data-testid="grant-project">
              <option v-for="p in projects" :key="p.id" :value="p.id">{{ p.name }}</option>
            </select>
            <span v-if="!projects.length" class="small muted">Aucun projet n’existe encore sur l’appliance. <NuxtLink to="/admin/projets">Créer un projet</NuxtLink></span>
          </label>
          <div><button type="submit" class="primary" :disabled="busy || !grantForm.user_id" data-testid="grant-submit">Attribuer le rôle</button></div>
        </form>
      </section>
    </div>

    <section
      v-if="reauth.open"
      class="card reauth"
      role="dialog"
      aria-modal="false"
      aria-labelledby="reauth-title"
      data-testid="reauth-panel"
    >
      <h2 id="reauth-title">Confirmez votre mot de passe</h2>
      <p class="small muted">Modifier des rôles est une action sensible : Rackloom demande une preuve d’identité de moins de 5 minutes.</p>
      <form class="inline" @submit.prevent="confirmReauth">
        <label class="grow">Mot de passe<input v-model="reauth.password" type="password" required autocomplete="current-password" data-testid="reauth-password"></label>
        <button type="submit" class="primary" data-testid="reauth-confirm">Confirmer</button>
        <button type="button" @click="reauth.open = false">Annuler</button>
      </form>
      <p v-if="reauth.error" class="banner bad" role="alert">{{ reauth.error }}</p>
    </section>

    <section class="card" aria-labelledby="users-title" data-testid="users-table">
      <h2 id="users-title">Comptes ({{ users.length }})</h2>
      <div class="table-scroll">
        <table>
          <thead><tr><th scope="col">Nom</th><th scope="col">E-mail</th><th scope="col">Origine</th><th scope="col">État</th><th scope="col">Rôles</th></tr></thead>
          <tbody>
            <tr v-for="u in users" :key="u.id">
              <td>{{ u.display_name }} <span v-if="u.is_demo" class="badge neutral">Démo</span></td>
              <td class="mono small">{{ u.email }}</td>
              <td class="small" data-testid="user-origin">{{ ORIGIN_LABELS[u.provisioned_by] || 'Local' }}</td>
              <td class="small">{{ u.status === 'active' ? 'Actif' : u.status === 'disabled' ? 'Désactivé' : u.status }}</td>
              <td>
                <ul v-if="u.roles.length" class="roles">
                  <li v-for="b in u.roles" :key="b.id">
                    <span>{{ ROLE_LABELS[b.role] || b.role }} <span class="muted small">· {{ projectName(b.project) }}</span></span>
                    <button type="button" class="link" :disabled="busy" @click="revoke(b, u)">Retirer<span class="sr-only"> le rôle {{ ROLE_LABELS[b.role] }} à {{ u.display_name }}</span></button>
                  </li>
                </ul>
                <span v-else class="small muted">Aucun rôle : la personne ne voit rien.</span>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>
  </div>
</template>

<style scoped>
.stack { display: grid; gap: 0.85rem; }
.stack label, .inline label { display: grid; gap: 0.3rem; }
.inline { display: flex; gap: 0.6rem; align-items: flex-end; flex-wrap: wrap; }
.grow { flex: 1 1 14rem; }
.reauth { border-color: var(--warn-line); }
.roles { list-style: none; margin: 0; padding: 0; display: grid; gap: 0.3rem; }
.roles li { display: flex; gap: 0.6rem; align-items: center; justify-content: space-between; font-size: 0.72rem; }
button.link { background: none; border: none; padding: 0.15rem 0.3rem; min-height: 0; color: var(--primary-text); font-size: 0.656rem; cursor: pointer; }
button.link:hover { color: var(--text); text-decoration: underline; }
</style>
