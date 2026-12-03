<script setup lang="ts">
// Correspondance groupes → rôles (ADR-0017), commune au SSO et à l'annuaire LDAPS : le serveur l'applique
// à chaque connexion SSO (source SSO) ou à chaque synchronisation (source annuaire). Ajout et retrait
// exigent une preuve d'identité fraîche ; le serveur reste juge du rôle et de sa portée.
import { StepUpCancelled } from '~/composables/useStepUp'

interface Mapping { id: string; idp_group: string; role: string; project_id: string | null }
const props = defineProps<{ mappings: Mapping[]; source: 'sso' | 'ldaps' }>()
const emit = defineEmits<{ changed: [] }>()

const api = useApi()
const { guarded } = useStepUp()
const projects = ref<{ id: string; slug: string; name: string }[]>([])
const error = ref<string | null>(null)
const busy = ref(false)
const form = reactive({ idp_group: '', role: 'operator', project_id: '' })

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
    await guarded('ajouter une correspondance de groupe', () => api.post('/admin/oidc/mappings', {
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
    await guarded('retirer une correspondance de groupe', () => api.del(`/admin/oidc/mappings/${m.id}`))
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
    <h2 id="mappings-title">Groupes → rôles</h2>
    <p class="small muted">
      <template v-if="props.source === 'ldaps'">
        Appliqués à chaque synchronisation de l’annuaire. Indiquez le nom du groupe (CN) ou son DN complet,
        sans tenir compte des majuscules.
      </template>
      <template v-else>
        Appliqués à chaque connexion SSO, d’après la revendication des groupes du jeton.
      </template>
      Les rôles attribués à la main ne sont jamais retirés par cette correspondance.
    </p>
    <p v-if="error" class="banner bad" role="alert">{{ error }}</p>
    <ul v-if="props.mappings.length" class="mappings">
      <li v-for="m in props.mappings" :key="m.id" data-testid="group-mapping">
        <code>{{ m.idp_group }}</code>
        <span aria-hidden="true" class="muted">→</span>
        <span>{{ ROLE_LABELS[m.role] || m.role }} <span class="muted small">· {{ projectName(m.project_id) }}</span></span>
        <button type="button" class="link" :disabled="busy" @click="remove(m)">
          Retirer<span class="sr-only"> la correspondance {{ m.idp_group }}</span>
        </button>
      </li>
    </ul>
    <p v-else class="small muted" data-testid="group-mappings-empty">
      Aucune correspondance : les comptes sont créés sans rôle et ne voient rien tant qu’on ne leur en donne pas.
    </p>
    <form class="add" @submit.prevent="add">
      <div class="field grow">
        <label for="map-group">Groupe</label>
        <input
          id="map-group" v-model="form.idp_group" required maxlength="200" spellcheck="false" autocomplete="off"
          :placeholder="props.source === 'ldaps' ? 'Rackloom-Admins ou CN=Rackloom-Admins,OU=Groupes,DC=…' : 'rackloom-admins'"
          data-testid="map-group"
        >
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
.grow { flex: 1 1 16rem; }
button.link { background: none; border: none; padding: 0.15rem 0.3rem; min-height: 0; color: var(--primary-text); cursor: pointer; }
button.link:hover { color: var(--text); text-decoration: underline; }
</style>
