<script setup lang="ts">
// Correspondance groupes ou utilisateurs → rôles (ADR-0017, ADR-0020), commune au SSO et à l'annuaire LDAPS :
// le serveur l'applique à chaque connexion SSO (source SSO) ou à chaque synchronisation (source annuaire). Un
// utilisateur se désigne par son identifiant de connexion, son e-mail ou son DN. Ajout et retrait exigent une
// preuve d'identité fraîche ; le serveur reste juge du rôle et de sa portée.
import { StepUpCancelled } from '~/composables/useStepUp'

interface Mapping { id: string; idp_group: string; role: string; project_id: string | null; subject_type?: 'group' | 'user' }
const props = defineProps<{ mappings: Mapping[]; source: 'sso' | 'ldaps' }>()
const emit = defineEmits<{ changed: [] }>()

const api = useApi()
const { guarded } = useStepUp()
const projects = ref<{ id: string; slug: string; name: string }[]>([])
const error = ref<string | null>(null)
const busy = ref(false)
const form = reactive({ subject_type: 'group' as 'group' | 'user', idp_group: '', role: 'operator', project_id: '' })
const isUser = computed(() => form.subject_type === 'user')
const placeholder = computed(() => {
  if (isUser.value) return props.source === 'ldaps' ? 'jdupont, jean.dupont@exemple.lan ou CN=Jean Dupont,OU=…' : 'jean.dupont@exemple.lan'
  return props.source === 'ldaps' ? 'Rackloom-Admins ou CN=Rackloom-Admins,OU=Groupes,DC=…' : 'rackloom-admins'
})
const groupCount = computed(() => props.mappings.filter(m => m.subject_type !== 'user').length)
const userCount = computed(() => props.mappings.filter(m => m.subject_type === 'user').length)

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
const PROJECT_ROLES = ['operator', 'approver', 'project_admin', 'connector_admin']
const GLOBAL_ROLES = ['auditor', 'template_author', 'template_publisher', 'platform_admin']
const needsProject = computed(() => PROJECT_ROLES.includes(form.role))

onMounted(async () => {
  const envs = await api.get('/admin/environments').catch(() => []) as any[]
  const seen = new Map<string, { id: string; slug: string; name: string }>()
  for (const e of envs) if (e.project && !seen.has(e.project.id)) seen.set(e.project.id, e.project)
  projects.value = [...seen.values()]
  if (!form.project_id && projects.value[0]) form.project_id = projects.value[0].id
})

function projectName(id: string | null) {
  if (!id) return 'Toute la plateforme'
  return projects.value.find(p => p.id === id)?.name || `projet ${id.slice(0, 8)}…`
}

async function add() {
  error.value = null
  busy.value = true
  try {
    await guarded(isUser.value ? 'ajouter un utilisateur' : 'ajouter une correspondance de groupe', () => api.post('/admin/oidc/mappings', {
      subject_type: form.subject_type,
      idp_group: form.idp_group.trim(),
      role: form.role,
      project_id: needsProject.value ? form.project_id || null : null,
    }))
    form.idp_group = ''
    emit('changed')
  } catch (e) {
    if (!(e instanceof StepUpCancelled)) error.value = errorText(e)
  } finally {
    busy.value = false
  }
}

async function remove(m: Mapping) {
  error.value = null
  busy.value = true
  try {
    await guarded(m.subject_type === 'user' ? 'retirer un utilisateur' : 'retirer une correspondance de groupe', () => api.del(`/admin/oidc/mappings/${m.id}`))
    emit('changed')
  } catch (e) {
    if (!(e instanceof StepUpCancelled)) error.value = errorText(e)
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <section class="card" aria-labelledby="mappings-title" data-testid="group-mappings">
    <h2 id="mappings-title">Groupes et utilisateurs → rôles</h2>
    <p class="small muted">
      <template v-if="props.source === 'ldaps'">
        Appliqués à chaque synchronisation de l’annuaire. Un groupe se désigne par son nom (CN) ou son DN complet ;
        un utilisateur par son identifiant de connexion, son e-mail ou son DN, sans tenir compte des majuscules.
        Un utilisateur ajouté ici est importé même s’il n’entre pas dans le filtre de l’annuaire.
      </template>
      <template v-else>
        Appliqués à chaque connexion SSO : les groupes d’après la revendication des groupes du jeton, les
        utilisateurs d’après leur e-mail.
      </template>
      Les rôles attribués à la main ne sont jamais retirés par cette correspondance.
    </p>
    <p v-if="error" class="banner bad" role="alert">{{ error }}</p>
    <ul v-if="props.mappings.length" class="mappings">
      <li v-for="m in props.mappings" :key="m.id" data-testid="group-mapping" :data-subject="m.subject_type || 'group'">
        <span class="badge" :class="m.subject_type === 'user' ? 'info' : 'neutral'">{{ m.subject_type === 'user' ? 'Utilisateur' : 'Groupe' }}</span>
        <code>{{ m.idp_group }}</code>
        <span aria-hidden="true" class="muted">→</span>
        <span>{{ ROLE_LABELS[m.role] || m.role }} <span class="muted small">· {{ projectName(m.project_id) }}</span></span>
        <button type="button" class="link" :disabled="busy" @click="remove(m)">
          Retirer<span class="sr-only"> {{ m.subject_type === 'user' ? 'l’utilisateur' : 'le groupe' }} {{ m.idp_group }}</span>
        </button>
      </li>
    </ul>
    <p v-if="props.mappings.length" class="small muted" data-testid="group-mappings-counts">
      {{ groupCount }} groupe{{ groupCount > 1 ? 's' : '' }}, {{ userCount }} utilisateur{{ userCount > 1 ? 's' : '' }} ajouté{{ userCount > 1 ? 's' : '' }} individuellement.
    </p>
    <p v-else class="small muted" data-testid="group-mappings-empty">
      Aucune correspondance : les comptes sont créés sans rôle et ne voient rien tant qu’on ne leur en donne pas.
    </p>
    <form class="add" @submit.prevent="add">
      <fieldset class="field kind">
        <legend>Ajouter</legend>
        <div class="segmented" role="radiogroup">
          <label :class="{ on: !isUser }">
            <input v-model="form.subject_type" type="radio" name="map-kind" value="group" data-testid="map-kind-group">
            Un groupe
          </label>
          <label :class="{ on: isUser }">
            <input v-model="form.subject_type" type="radio" name="map-kind" value="user" data-testid="map-kind-user">
            Un utilisateur
          </label>
        </div>
      </fieldset>
      <div class="field grow">
        <label for="map-group">{{ isUser ? 'Utilisateur' : 'Groupe' }}</label>
        <input
          id="map-group" v-model="form.idp_group" required maxlength="200" spellcheck="false" autocomplete="off"
          :placeholder="placeholder" data-testid="map-group" aria-describedby="map-group-hint"
        >
        <p id="map-group-hint" class="hint">
          <template v-if="isUser && props.source === 'ldaps'">Identifiant de connexion (sAMAccountName, uid), e-mail ou DN.</template>
          <template v-else-if="isUser">Adresse e-mail du compte dans le SSO.</template>
          <template v-else-if="props.source === 'ldaps'">Nom du groupe (CN) ou DN complet.</template>
          <template v-else>Valeur exacte dans la revendication des groupes.</template>
        </p>
      </div>
      <div class="field">
        <label for="map-role">Rôle</label>
        <select id="map-role" v-model="form.role" data-testid="map-role">
          <optgroup label="Dans un projet">
            <option v-for="r in PROJECT_ROLES" :key="r" :value="r">{{ ROLE_LABELS[r] }}</option>
          </optgroup>
          <optgroup label="Sur toute la plateforme">
            <option v-for="r in GLOBAL_ROLES" :key="r" :value="r">{{ ROLE_LABELS[r] }}</option>
          </optgroup>
        </select>
      </div>
      <div v-if="needsProject" class="field">
        <label for="map-project">Projet</label>
        <select id="map-project" v-model="form.project_id" required data-testid="map-project">
          <option v-for="p in projects" :key="p.id" :value="p.id">{{ p.name }}</option>
        </select>
      </div>
      <div class="field">
        <button type="submit" :disabled="busy || !form.idp_group.trim()" data-testid="map-add">Ajouter</button>
      </div>
    </form>
  </section>
</template>

<style scoped>
.mappings { list-style: none; margin: 0 0 1rem; padding: 0; display: grid; gap: 0.35rem; }
.mappings li { display: flex; flex-wrap: wrap; align-items: center; gap: 0.5rem; padding: 0.4rem 0.6rem; border: 1px solid var(--border); border-radius: 8px; background: var(--surface-2); }
.mappings code { overflow-wrap: anywhere; }
.mappings .link { margin-left: auto; }
.add { display: flex; flex-wrap: wrap; gap: 0.6rem; align-items: flex-end; }
.add .field { margin: 0; display: grid; gap: 0.3rem; }
.add .hint { margin: 0; }
.kind { border: none; padding: 0; min-width: 0; }
.kind legend { padding: 0; margin-bottom: 0.3rem; font-size: 0.72rem; font-weight: 500; }
.segmented { display: inline-flex; border: 1px solid var(--border); border-radius: 8px; overflow: hidden; }
.segmented label { display: inline-flex; align-items: center; margin: 0; padding: 0.4rem 0.75rem; cursor: pointer; font-size: 0.75rem; font-weight: 500; color: var(--muted); position: relative; }
.segmented label + label { border-left: 1px solid var(--border); }
.segmented label.on { background: var(--surface-2); color: var(--text); box-shadow: inset 0 -2px 0 var(--primary-hover); }
.segmented input { position: absolute; opacity: 0; width: 1px; height: 1px; }
.segmented label:focus-within { outline: 2px solid var(--primary-hover); outline-offset: -2px; }
.grow { flex: 1 1 16rem; }
button.link { background: none; border: none; padding: 0.15rem 0.3rem; min-height: 0; color: var(--primary-text); cursor: pointer; }
button.link:hover { color: var(--text); text-decoration: underline; }
</style>
