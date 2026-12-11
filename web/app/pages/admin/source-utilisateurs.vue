<script setup lang="ts">
// Administration › Source des utilisateurs (ADR-0017). Deux sources possibles, une seule active :
// le SSO (comptes créés à la première connexion) ou l'annuaire LDAPS (comptes importés et synchronisés
// par le worker). La connexion par SSO reste possible dans les deux cas. Le mot de passe du compte de
// service part une fois vers le serveur, qui le scelle ; il n'est jamais renvoyé.
import { StepUpCancelled } from '~/composables/useStepUp'

interface Job {
  id: string; state: string; dry_run: boolean; scheduled: boolean; created_at: string | null; finished_at: string | null
  message: string | null; code: string | null
  counts: Record<string, number> | null; skipped: Record<string, number> | null
  samples: Record<string, string[]> | null
  groups: { name: string; members: number; mapped: boolean }[] | null
  individuals: { name: string; found: boolean; account: string | null }[] | null
  safety: { code: string; message: string } | null
  tls_verified: boolean | null; certificate_sha256: string | null
}
interface View {
  source: 'sso' | 'ldaps'
  sso: { enabled: boolean; issuer_url: string | null; groups_claim: string }
  ldaps: {
    url: string | null; bind_dn: string | null; base_dn: string | null; user_filter: string | null
    attr_id: string | null; attr_email: string | null; attr_name: string | null; attr_groups: string | null
    attr_login: string | null; preset: string | null; sync_interval_minutes: number; configured: boolean; password: string | null
    ca_imported: boolean; verify_certificate: boolean; ready: boolean
    last_test_at: string | null; last_test_result: { status: string; message?: string; code?: string } | null
  }
  presets: Record<string, Record<string, string>>
  running: Job | null
  last_preview: Job | null
  last_sync: Job | null
  next_sync_at: string | null
  users_by_source: Record<string, number>
  mappings: { id: string; idp_group: string; role: string; project_id: string | null; subject_type: 'group' | 'user' }[]
}

const api = useApi()
const { guarded } = useStepUp()
const view = ref<View | null>(null)
const error = ref<string | null>(null)
const notice = ref<string | null>(null)
const busy = ref(false)
const fieldErrors = reactive<Record<string, string>>({})
const form = reactive({
  preset: 'active_directory', url: '', bind_dn: '', password: '', base_dn: '',
  user_filter: '', attr_id: '', attr_email: '', attr_name: '', attr_groups: '', attr_login: '',
  caPem: '', verify: true, interval: 0,
})
let timer: ReturnType<typeof setTimeout> | null = null

const PRESET_LABELS: Record<string, string> = { active_directory: 'Active Directory', openldap: 'OpenLDAP' }
const INTERVALS: [number, string][] = [[0, 'Manuelle seulement'], [15, 'Toutes les 15 minutes'], [60, 'Toutes les heures'],
  [240, 'Toutes les 4 heures'], [1440, 'Une fois par jour']]
const SOURCE_LABELS: Record<string, string> = { local: 'créés à la main', sso: 'créés par le SSO', ldap: 'importés de l’annuaire', scim: 'reçus par SCIM' }
const SKIP_LABELS: Record<string, string> = {
  no_email: 'sans adresse e-mail', duplicate_email: 'e-mail en double', disabled_in_directory: 'désactivés dans l’annuaire',
  service_identity: 'identités de service', invalid_domain: 'domaine .invalid (production)', email_conflict: 'e-mail déjà pris par un autre compte',
}
const COUNT_LABELS: [string, string][] = [['entries', 'Entrées lues'], ['create', 'À créer'], ['update', 'À mettre à jour'],
  ['unchanged', 'Inchangés'], ['takeover', 'Comptes locaux repris'], ['deactivate', 'À désactiver'], ['reactivate', 'À réactiver']]

const running = computed(() => Boolean(view.value?.running))
const unverified = computed(() => view.value?.ldaps.configured && view.value?.ldaps.verify_certificate === false)
const ldapsActive = computed(() => view.value?.source === 'ldaps')
const shownJob = computed<Job | null>(() => {
  const v = view.value
  if (!v) return null
  const a = v.last_preview, b = v.last_sync
  if (!a) return b
  if (!b) return a
  return (a.finished_at || a.created_at || '') > (b.finished_at || b.created_at || '') ? a : b
})

function fill(v: View) {
  view.value = v
  const l = v.ldaps
  form.preset = l.preset || form.preset
  form.url = l.url || form.url
  form.bind_dn = l.bind_dn || form.bind_dn
  form.base_dn = l.base_dn || form.base_dn
  form.user_filter = l.user_filter || form.user_filter
  form.attr_id = l.attr_id || form.attr_id
  form.attr_email = l.attr_email || form.attr_email
  form.attr_name = l.attr_name || form.attr_name
  form.attr_groups = l.attr_groups || form.attr_groups
  form.attr_login = l.attr_login || form.attr_login
  form.verify = l.configured ? l.verify_certificate !== false : form.verify
  form.interval = l.sync_interval_minutes
  if (!l.configured && !form.user_filter) applyPreset()
}

function applyPreset() {
  const p = view.value?.presets[form.preset]
  if (!p) return
  form.user_filter = p.user_filter ?? ''
  form.attr_id = p.attr_id ?? ''
  form.attr_email = p.attr_email ?? ''
  form.attr_name = p.attr_name ?? ''
  form.attr_groups = p.attr_groups ?? ''
  form.attr_login = p.attr_login ?? ''
}

function schedule() {
  if (timer) clearTimeout(timer)
  if (running.value) timer = setTimeout(() => load().catch(() => {}), 1500)
}

async function load() {
  fill(await api.get<View>('/admin/identity-source'))
  schedule()
}

onMounted(() => load().catch((e) => { error.value = errorText(e) }))
onBeforeUnmount(() => { if (timer) clearTimeout(timer) })

function clearMessages() {
  error.value = null
  notice.value = null
  for (const k of Object.keys(fieldErrors)) delete fieldErrors[k]
}

async function act(label: string, fn: () => Promise<unknown>, done?: string) {
  clearMessages()
  busy.value = true
  try {
    const r = await guarded(label, fn) as any
    if (r && 'source' in r) {
      fill(r as View)
      schedule()
    }
    else await load()
    if (done) notice.value = done
  } catch (e) {
    if (e instanceof StepUpCancelled) return
    if (e instanceof ApiError && e.field) fieldErrors[e.field.replace(/^\//, '')] = e.message
    else error.value = errorText(e)
  } finally {
    busy.value = false
  }
}

function chooseSource(source: 'sso' | 'ldaps') {
  return act(
    source === 'ldaps' ? 'faire de l’annuaire la source des utilisateurs' : 'faire du SSO la source des utilisateurs',
    () => api.put('/admin/identity-source', { source }),
    source === 'ldaps'
      ? 'L’annuaire est maintenant la source des utilisateurs : une première synchronisation est lancée.'
      : 'Le SSO est maintenant la source : les comptes se créent à la première connexion.',
  )
}

function save() {
  const body: Record<string, unknown> = {
    preset: form.preset, url: form.url.trim(), bind_dn: form.bind_dn.trim(), base_dn: form.base_dn.trim(),
    user_filter: form.user_filter.trim(), attr_id: form.attr_id.trim(), attr_email: form.attr_email.trim(),
    attr_name: form.attr_name.trim(), attr_groups: form.attr_groups.trim(),
    attr_login: form.attr_login.trim(),
    verify_certificate: form.verify, sync_interval_minutes: form.interval,
  }
  if (form.password) body.password = form.password
  if (form.caPem.trim()) body.ca_pem = form.caPem.trim()
  return act('enregistrer l’annuaire LDAPS', async () => {
    const v = await api.put<View>('/admin/directory', body)
    form.password = ''
    form.caPem = ''
    return v
  }, 'Annuaire enregistré. Lancez un aperçu pour vérifier la connexion et ce qui serait importé.')
}

function preview() {
  return act('prévisualiser l’annuaire', () => api.post('/admin/directory/preview'))
}

function syncNow() {
  return act('synchroniser les utilisateurs', () => api.post('/admin/directory/sync'))
}

function intervalLabel(m: number) {
  return INTERVALS.find(([v]) => v === m)?.[1] || `Toutes les ${m} minutes`
}
</script>

<template>
  <div>
    <StepUpDialog />
    <header class="page-head">
      <h1>Source des utilisateurs</h1>
      <p>
        D’où viennent les comptes et leurs rôles : du SSO de l’entreprise à la première connexion, ou d’un annuaire
        LDAPS synchronisé. Dans les deux cas, la connexion peut passer par le
        <NuxtLink to="/admin/sso">SSO OIDC</NuxtLink>. Avec l’annuaire, on peut aussi se connecter sur la page de
        connexion avec son identifiant et son mot de passe de l’annuaire.
      </p>
    </header>

    <p v-if="error" class="banner bad" role="alert" data-testid="source-error">{{ error }}</p>
    <p v-if="notice" class="banner ok" role="status" data-testid="source-notice">{{ notice }}</p>
    <p v-if="unverified" class="banner warn" role="status" data-testid="annuaire-tls-disabled">
      <strong>Vérification du certificat de l’annuaire désactivée.</strong> L’identité du serveur LDAPS n’est pas
      garantie, et les mots de passe saisis à la connexion lui sont envoyés. Importez son autorité puis réactivez
      la vérification.
    </p>
    <p v-if="view && ldapsActive" class="banner info" role="status" data-testid="source-login-ldap">
      Connexion : identifiant de l’annuaire (ou adresse e-mail) et mot de passe de l’annuaire, vérifié par
      l’annuaire lui-même<template v-if="view.sso.enabled">, ou bouton SSO</template>. Un compte local qui a la même
      adresse e-mail qu’un compte de l’annuaire est repris par l’annuaire à la synchronisation : son ancien mot de
      passe Rackloom ne sert plus qu’en accès d’urgence.
    </p>

    <section v-if="view" class="card" aria-labelledby="source-title" data-testid="source-choice">
      <h2 id="source-title">Source</h2>
      <div class="choices">
        <article class="choice" :class="{ active: view.source === 'sso' }" data-testid="source-sso">
          <header>
            <h3>SSO de l’entreprise</h3>
            <span v-if="view.source === 'sso'" class="badge ok">Source active</span>
          </header>
          <p class="small">
            Automatique : le compte est créé à la première connexion SSO, et ses rôles sont recalculés à chaque
            connexion depuis les groupes du jeton. Aucun import préalable, aucun départ détecté entre deux connexions.
          </p>
          <p class="small muted">
            SSO : <strong>{{ view.sso.enabled ? 'activé' : 'non configuré' }}</strong>
            <template v-if="view.sso.issuer_url"> · <span class="mono">{{ view.sso.issuer_url }}</span></template>
          </p>
          <button
            v-if="view.source !== 'sso'" type="button" :disabled="busy" data-testid="source-use-sso"
            @click="chooseSource('sso')"
          >Utiliser le SSO</button>
        </article>
        <article class="choice" :class="{ active: view.source === 'ldaps' }" data-testid="source-ldaps">
          <header>
            <h3>Annuaire LDAPS</h3>
            <span v-if="view.source === 'ldaps'" class="badge ok">Source active</span>
          </header>
          <p class="small">
            Les comptes sont importés de l’annuaire (Active Directory, OpenLDAP), mis à jour et désactivés quand ils
            quittent l’annuaire. Les rôles suivent ses groupes, ou sont donnés utilisateur par utilisateur. On se connecte
            avec son identifiant et son mot de passe de l’annuaire, ou par le SSO, qui ne crée alors plus de compte.
            Un compte local de même adresse e-mail est repris par l’annuaire.
          </p>
          <p class="small muted">
            Annuaire : <strong>{{ view.ldaps.ready ? 'prêt' : view.ldaps.configured ? 'mot de passe manquant' : 'non configuré' }}</strong>
          </p>
          <button
            v-if="view.source !== 'ldaps'" type="button" class="primary" :disabled="busy || !view.ldaps.ready"
            data-testid="source-use-ldaps" @click="chooseSource('ldaps')"
          >Utiliser l’annuaire</button>
          <p v-if="view.source !== 'ldaps' && !view.ldaps.ready" class="hint">Configurez d’abord l’annuaire ci-dessous.</p>
        </article>
      </div>
      <p class="small muted counts" data-testid="source-counts">
        Comptes actifs :
        <template v-for="(n, k, i) in view.users_by_source" :key="k">{{ i ? ', ' : '' }}{{ n }} {{ SOURCE_LABELS[k] || k }}</template>.
      </p>
    </section>

    <section v-if="view" id="annuaire" class="card" aria-labelledby="annuaire-title">
      <h2 id="annuaire-title">Annuaire LDAPS</h2>
      <form novalidate data-testid="annuaire-form" @submit.prevent="save">
        <div class="grid-2">
          <div class="field">
            <label for="ld-preset">Type d’annuaire</label>
            <select id="ld-preset" v-model="form.preset" data-testid="annuaire-preset" @change="applyPreset">
              <option v-for="(label, key) in PRESET_LABELS" :key="key" :value="key">{{ label }}</option>
            </select>
            <p class="hint">Remplit le filtre et les attributs ci-dessous ; modifiables ensuite.</p>
          </div>
          <div class="field">
            <label for="ld-url">Adresse</label>
            <input
              id="ld-url" v-model="form.url" type="text" inputmode="url" autocomplete="off" spellcheck="false"
              placeholder="ldaps://dc01.exemple.lan" data-testid="annuaire-url" :aria-invalid="Boolean(fieldErrors.url)"
              aria-describedby="ld-url-hint ld-url-err"
            >
            <p id="ld-url-hint" class="hint">LDAPS uniquement (port 636 par défaut). LDAP en clair et StartTLS refusés.</p>
            <p v-if="fieldErrors.url" id="ld-url-err" class="field-error">{{ fieldErrors.url }}</p>
          </div>
        </div>
        <div class="grid-2">
          <div class="field">
            <label for="ld-bind">Compte de service (DN)</label>
            <input
              id="ld-bind" v-model="form.bind_dn" type="text" autocomplete="off" spellcheck="false"
              placeholder="CN=svc-rackloom,OU=Services,DC=exemple,DC=lan" data-testid="annuaire-bind-dn"
              :aria-invalid="Boolean(fieldErrors.bind_dn)"
            >
            <p class="hint">Un compte en lecture seule suffit.</p>
            <p v-if="fieldErrors.bind_dn" class="field-error">{{ fieldErrors.bind_dn }}</p>
          </div>
          <div class="field">
            <label for="ld-password">
              Mot de passe
              <span v-if="view.ldaps.password" class="badge ok" data-testid="annuaire-password-set">défini</span>
            </label>
            <input
              id="ld-password" v-model="form.password" type="password" autocomplete="new-password"
              data-testid="annuaire-password" :placeholder="view.ldaps.password ? 'laisser vide pour conserver' : ''"
            >
            <p class="hint">Scellé côté serveur, lu par le seul worker, jamais réaffiché.</p>
          </div>
        </div>
        <div class="field">
          <label for="ld-base">Base de recherche des utilisateurs</label>
          <input
            id="ld-base" v-model="form.base_dn" type="text" autocomplete="off" spellcheck="false"
            placeholder="OU=Utilisateurs,DC=exemple,DC=lan" data-testid="annuaire-base-dn"
            :aria-invalid="Boolean(fieldErrors.base_dn)"
          >
          <p v-if="fieldErrors.base_dn" class="field-error">{{ fieldErrors.base_dn }}</p>
        </div>
        <details class="field" :open="Boolean(fieldErrors.user_filter || fieldErrors.attr_id || fieldErrors.attr_email || fieldErrors.attr_name || fieldErrors.attr_groups || fieldErrors.attr_login)">
          <summary>Filtre et attributs</summary>
          <div class="field">
            <label for="ld-filter">Filtre des utilisateurs</label>
            <input id="ld-filter" v-model="form.user_filter" class="mono" spellcheck="false" data-testid="annuaire-filter" :aria-invalid="Boolean(fieldErrors.user_filter)">
            <p class="hint">Pour limiter aux membres d’un groupe : ajoutez <code>(memberOf=CN=Rackloom,OU=Groupes,DC=…)</code>.</p>
            <p v-if="fieldErrors.user_filter" class="field-error">{{ fieldErrors.user_filter }}</p>
          </div>
          <div class="grid-4">
            <div class="field"><label for="ld-id">Identifiant stable</label><input id="ld-id" v-model="form.attr_id" class="mono" spellcheck="false"></div>
            <div class="field"><label for="ld-mail">E-mail</label><input id="ld-mail" v-model="form.attr_email" class="mono" spellcheck="false"></div>
            <div class="field"><label for="ld-name">Nom affiché</label><input id="ld-name" v-model="form.attr_name" class="mono" spellcheck="false"></div>
            <div class="field"><label for="ld-groups">Groupes</label><input id="ld-groups" v-model="form.attr_groups" class="mono" spellcheck="false"></div>
            <div class="field"><label for="ld-login">Identifiant de connexion</label><input id="ld-login" v-model="form.attr_login" class="mono" spellcheck="false" data-testid="annuaire-attr-login"></div>
          </div>
          <p class="hint">L’identifiant de connexion sert à désigner un utilisateur ajouté individuellement (plus bas).</p>
          <p v-for="k in ['attr_id', 'attr_email', 'attr_name', 'attr_groups', 'attr_login']" v-show="fieldErrors[k]" :key="k" class="field-error">{{ fieldErrors[k] }}</p>
        </details>
        <TlsVerifyToggle id="annuaire" v-model="form.verify" server="de l’annuaire" :saved="view.ldaps.configured ? view.ldaps.verify_certificate : null" />
        <details class="field" :open="view.last_preview?.code === 'unknown_ca'">
          <summary>
            Certificat de l’autorité (CA)
            <span v-if="view.ldaps.ca_imported" class="badge ok" data-testid="annuaire-ca-imported">importé</span>
            <span v-else class="badge neutral">non importé</span>
          </summary>
          <p class="hint">
            Un annuaire d’entreprise présente souvent un certificat signé par l’autorité interne (AD CS). Collez ici son
            certificat racine au format PEM.
          </p>
          <label for="ld-ca" class="sr-only">Certificat de l’autorité, au format PEM</label>
          <textarea id="ld-ca" v-model="form.caPem" rows="5" spellcheck="false" class="mono" placeholder="-----BEGIN CERTIFICATE-----" data-testid="annuaire-ca" />
          <p v-if="fieldErrors.ca_pem" class="field-error">{{ fieldErrors.ca_pem }}</p>
        </details>
        <div class="field">
          <label for="ld-interval">Synchronisation automatique</label>
          <select id="ld-interval" v-model.number="form.interval" data-testid="annuaire-interval">
            <option v-for="[m, label] in INTERVALS" :key="m" :value="m">{{ label }}</option>
          </select>
          <p class="hint">Seulement quand l’annuaire est la source active.</p>
        </div>
        <div class="actions">
          <button type="submit" class="primary" :disabled="busy" data-testid="annuaire-save">Enregistrer</button>
          <button type="button" :disabled="busy || running || !view.ldaps.ready" data-testid="annuaire-preview" @click="preview">
            Aperçu sans rien importer
          </button>
          <button
            v-if="ldapsActive" type="button" :disabled="busy || running" data-testid="annuaire-sync" @click="syncNow"
          >Synchroniser maintenant</button>
        </div>
      </form>
    </section>

    <section v-if="view && (shownJob || view.running)" class="card" aria-labelledby="sync-title" data-testid="annuaire-result">
      <h2 id="sync-title">
        {{ view.running ? (view.running.dry_run ? 'Aperçu en cours' : 'Synchronisation en cours') : shownJob?.dry_run ? 'Dernier aperçu' : 'Dernière synchronisation' }}
      </h2>
      <p v-if="view.running" class="small" role="status">
        <span class="badge info">en cours</span> Lecture de l’annuaire par le worker…
      </p>
      <template v-else-if="shownJob">
        <div class="result-line" role="status">
          <span class="badge" :class="shownJob.state === 'succeeded' ? (shownJob.tls_verified === false ? 'warn' : 'ok') : 'bad'">
            {{ shownJob.state === 'succeeded' ? (shownJob.dry_run ? 'aperçu, rien importé' : 'synchronisé') : 'échec' }}
          </span>
          <span data-testid="annuaire-result-message">{{ shownJob.message }}</span>
          <span class="muted small">{{ dateTime(shownJob.finished_at) }}</span>
        </div>
        <p v-if="shownJob.safety" class="banner warn" data-testid="annuaire-safety">{{ shownJob.safety.message }}</p>
        <dl v-if="shownJob.counts" class="counts-grid">
          <div v-for="[k, label] in COUNT_LABELS" :key="k" :class="{ warn: k === 'deactivate' && shownJob.counts[k] }">
            <dt>{{ label }}</dt><dd>{{ shownJob.counts[k] ?? 0 }}</dd>
          </div>
        </dl>
        <p v-if="shownJob.skipped && Object.keys(shownJob.skipped).length" class="small muted">
          Ignorés :
          <template v-for="(n, k, i) in shownJob.skipped" :key="k">{{ i ? ', ' : '' }}{{ n }} {{ SKIP_LABELS[k] || k }}</template>.
        </p>
        <details v-if="shownJob.samples && (shownJob.samples.create?.length || shownJob.samples.deactivate?.length)" class="field">
          <summary>Exemples</summary>
          <p v-if="shownJob.samples.create?.length" class="small"><strong>Créés :</strong> <span class="mono">{{ shownJob.samples.create.join(', ') }}</span></p>
          <p v-if="shownJob.samples.deactivate?.length" class="small"><strong>Désactivés :</strong> <span class="mono">{{ shownJob.samples.deactivate.join(', ') }}</span></p>
        </details>
        <div v-if="shownJob.groups?.length" class="groups">
          <h3 class="small">Groupes vus dans l’annuaire</h3>
          <ul>
            <li v-for="g in shownJob.groups" :key="g.name">
              <code>{{ g.name }}</code> <span class="muted small">{{ g.members }}</span>
              <span class="badge" :class="g.mapped ? 'ok' : 'neutral'">{{ g.mapped ? 'donne un rôle' : 'sans rôle' }}</span>
            </li>
          </ul>
        </div>
        <div v-if="shownJob.individuals?.length" class="groups" data-testid="annuaire-individuals">
          <h3 class="small">Utilisateurs ajoutés individuellement</h3>
          <ul>
            <li v-for="i in shownJob.individuals" :key="i.name" :data-found="i.found">
              <code>{{ i.name }}</code>
              <span v-if="i.found && i.account && i.account !== i.name.toLowerCase()" class="muted small">{{ i.account }}</span>
              <span class="badge" :class="i.found ? 'ok' : 'warn'">{{ i.found ? 'trouvé' : 'introuvable' }}</span>
            </li>
          </ul>
        </div>
        <p v-if="shownJob.certificate_sha256" class="fingerprint small">
          <span class="muted">Empreinte SHA-256 du certificat présenté</span> <code>{{ shownJob.certificate_sha256 }}</code>
        </p>
      </template>
      <p v-if="view.next_sync_at" class="small muted" data-testid="annuaire-next">
        Prochaine synchronisation automatique : {{ dateTime(view.next_sync_at) }} ({{ intervalLabel(view.ldaps.sync_interval_minutes).toLowerCase() }}).
      </p>
    </section>

    <GroupMappings v-if="view" :mappings="view.mappings" :source="view.source" @changed="load" />
  </div>
</template>

<style scoped>
.choices { display: grid; grid-template-columns: repeat(auto-fit, minmax(16rem, 1fr)); gap: 0.75rem; }
.choice { border: 1px solid var(--border); border-radius: 10px; padding: 0.9rem 1rem; display: grid; gap: 0.5rem; align-content: start; background: var(--surface-2); }
.choice.active { border-color: var(--ok-line); box-shadow: inset 0 0 0 1px var(--ok-line); }
.choice header { display: flex; align-items: center; justify-content: space-between; gap: 0.5rem; }
.choice h3 { margin: 0; font-size: 0.9rem; }
.choice p { margin: 0; }
.choice button { justify-self: start; }
.counts { margin: 0.75rem 0 0; }
.grid-4 { display: grid; grid-template-columns: repeat(auto-fit, minmax(9rem, 1fr)); gap: 0.6rem; }
.counts-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(7.5rem, 1fr)); gap: 0.5rem; margin: 0.75rem 0; }
.counts-grid div { border: 1px solid var(--border); border-radius: 8px; padding: 0.5rem 0.65rem; background: var(--surface-2); }
.counts-grid div.warn { border-color: var(--warn-line); background: var(--warn-soft); }
.counts-grid dt { font-size: 0.7rem; color: var(--muted); }
.counts-grid dd { margin: 0; font-size: 1.1rem; font-variant-numeric: tabular-nums; }
.groups ul { list-style: none; padding: 0; margin: 0.25rem 0 0; display: flex; flex-wrap: wrap; gap: 0.4rem; }
.groups li { display: inline-flex; align-items: center; gap: 0.35rem; border: 1px solid var(--border); border-radius: 999px; padding: 0.15rem 0.3rem 0.15rem 0.6rem; }
.groups h3 { margin: 0.5rem 0 0; }
.result-line { display: flex; flex-wrap: wrap; align-items: center; gap: 0.5rem; margin: 0.25rem 0 0; overflow-wrap: anywhere; }
.fingerprint { display: grid; gap: 0.2rem; margin: 0.6rem 0 0; }
.fingerprint code { font-family: var(--font-mono); font-size: 0.6rem; overflow-wrap: anywhere; }
.actions { display: flex; flex-wrap: wrap; gap: 0.5rem; }
</style>
