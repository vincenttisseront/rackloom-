<script setup lang="ts">
// Administration › Mise à jour de l'appliance (ADR-0012). La page ne fait que
// déposer des demandes ; l'hôte vérifie la signature de l'éditeur, applique et
// revient en arrière. L'état affiché est celui que l'hôte publie.
const api = useApi()
const session = useSession()

interface Operation {
  request_id: string | null
  action: string | null
  version: string | null
  state: 'running' | 'succeeded' | 'failed' | 'rolled_back' | 'refused'
  step: string | null
  message: string | null
  started_at: string | null
  finished_at: string | null
  log: string[]
}
interface Status {
  available_feature: boolean
  reason: string | null
  current_version?: string | null
  available?: {
    version: string
    min_from_version: string | null
    newer: boolean
    compatible: boolean
    size_bytes: number | null
    notes: string
    published_at: string | null
    url: string | null
  } | null
  downloaded?: string[]
  rollback_version?: string | null
  last_check_at?: string | null
  last_check_result?: string | null
  operation?: Operation | null
  busy?: boolean
  broken?: { version: string | null; message: string | null } | null
  history?: Operation[]
}

const status = ref<Status | null>(null)
const error = ref<string | null>(null)
const restarting = ref(false)
const sending = ref(false)
const confirm = ref<'apply' | 'rollback' | null>(null)
const dialog = ref<HTMLDialogElement | null>(null)
const fileInput = ref<HTMLInputElement | null>(null)
const uploadProgress = ref<number | null>(null)
let timer: ReturnType<typeof setTimeout> | null = null
let versionAtStart: string | null = null
// Une mise à jour ou un retour arrière arrête l'API : ses erreurs sont alors attendues.
let expectRestart = false

const ACTION: Record<string, string> = {
  check: 'Vérification',
  download: 'Téléchargement',
  import: 'Import hors ligne',
  apply: 'Mise à jour',
  rollback: 'Retour arrière',
  invalid: 'Demande refusée',
}
const STATE: Record<string, { label: string; tone: string }> = {
  running: { label: 'En cours', tone: 'info' },
  succeeded: { label: 'Réussi', tone: 'ok' },
  failed: { label: 'Échec', tone: 'bad' },
  rolled_back: { label: 'Échec, version précédente rétablie', tone: 'warn' },
  refused: { label: 'Refusé', tone: 'bad' },
}

const available = computed(() => status.value?.available ?? null)
const isDownloaded = computed(() =>
  !!available.value && (status.value?.downloaded ?? []).includes(available.value.version))
const canDownload = computed(() =>
  !!available.value?.newer && available.value.compatible && !isDownloaded.value)
const canApply = computed(() => !!available.value?.newer && available.value.compatible && isDownloaded.value)
const busy = computed(() => !!status.value?.busy || sending.value || restarting.value)
const op = computed(() => status.value?.operation ?? null)

function label(o: Operation): string {
  const name = ACTION[o.action || ''] || o.action || 'Opération'
  return o.version ? `${name} ${o.version}` : name
}
function fmtDate(value: string | null | undefined): string {
  if (!value) return '—'
  const d = new Date(value)
  return Number.isNaN(d.getTime()) ? value : d.toLocaleString('fr-FR', { dateStyle: 'medium', timeStyle: 'short' })
}
function fmtSize(bytes: number | null | undefined): string {
  if (!bytes) return '—'
  return bytes >= 1024 ** 3 ? `${(bytes / 1024 ** 3).toFixed(1)} Go` : `${Math.round(bytes / 1024 ** 2)} Mo`
}

async function load() {
  try {
    const next = await api.get<Status>('/admin/appliance-update')
    if (restarting.value && versionAtStart && next.current_version && next.current_version !== versionAtStart) {
      // Nouvelle version servie : recharger l'interface elle-même.
      window.location.reload()
      return
    }
    restarting.value = false
    status.value = next
    error.value = null
    const o = next.operation
    if (expectRestart && !next.busy && o && o.state !== 'running' && (o.action === 'apply' || o.action === 'rollback')) {
      expectRestart = false
    }
  } catch (e) {
    const s = (e as { status?: number }).status
    if (expectRestart) {
      restarting.value = true
    } else if (s !== 401) {
      error.value = errorText(e)
    }
  }
  schedule()
}

function schedule() {
  if (timer) clearTimeout(timer)
  const fast = status.value?.busy || restarting.value
  timer = setTimeout(load, fast ? 3000 : 30000)
}

onMounted(load)
onBeforeUnmount(() => { if (timer) clearTimeout(timer) })

async function send(action: 'check' | 'download' | 'apply' | 'rollback', version?: string) {
  sending.value = true
  error.value = null
  try {
    versionAtStart = status.value?.current_version ?? null
    if (action === 'apply' || action === 'rollback') expectRestart = true
    await api.post('/admin/appliance-update/requests', version ? { action, version } : { action })
    await load()
  } catch (e) {
    error.value = errorText(e)
  } finally {
    sending.value = false
  }
}

function ask(kind: 'apply' | 'rollback') {
  confirm.value = kind
  nextTick(() => dialog.value?.showModal())
}
function closeDialog() {
  dialog.value?.close()
  confirm.value = null
}
async function confirmed() {
  const kind = confirm.value
  closeDialog()
  if (kind === 'apply' && available.value) await send('apply', available.value.version)
  if (kind === 'rollback') await send('rollback')
}

function upload() {
  const file = fileInput.value?.files?.[0]
  if (!file) return
  if (!/^rackloom-\d+\.\d+\.\d+-update\.tar$/.test(file.name)) {
    error.value = 'Fichier attendu : rackloom-X.Y.Z-update.tar (archive de la release GitHub).'
    return
  }
  error.value = null
  sending.value = true
  uploadProgress.value = 0
  // XMLHttpRequest : seule API du navigateur qui donne la progression d'un envoi.
  const xhr = new XMLHttpRequest()
  xhr.open('PUT', '/api/v1/admin/appliance-update/upload')
  xhr.withCredentials = true
  xhr.setRequestHeader('Content-Type', 'application/x-tar')
  if (session.value?.csrf_token) xhr.setRequestHeader('X-CSRF-Token', session.value.csrf_token)
  xhr.upload.onprogress = (ev) => {
    if (ev.lengthComputable) uploadProgress.value = Math.round((ev.loaded / ev.total) * 100)
  }
  xhr.onloadend = async () => {
    sending.value = false
    uploadProgress.value = null
    if (fileInput.value) fileInput.value.value = ''
    if (xhr.status !== 202) {
      let message = `Envoi refusé (${xhr.status || 'réseau'}).`
      try { message = JSON.parse(xhr.responseText).message || message } catch { /* corps non JSON */ }
      error.value = message
    }
    await load()
  }
  xhr.send(file)
}
</script>

<template>
  <div>
    <div class="page-head">
      <div>
        <h1>Mise à jour de l’appliance</h1>
        <p class="small muted">
            Les releases sont publiées sur GitHub et signées par l’éditeur. L’appliance vérifie la signature
            et chaque fichier avant toute installation, copie la base, puis revient d’elle-même à la version
            précédente si la mise à jour échoue. Aucune mise à jour ne crée de job ni ne touche au parc.
        </p>
      </div>
    </div>

    <p v-if="error" class="banner bad" role="alert" data-testid="update-error">{{ error }}</p>

    <p v-if="status && !status.available_feature" class="banner info" data-testid="update-unavailable">
      Non disponible : {{ status.reason }}. La mise à jour depuis la WebUI n’existe que sur l’appliance installée par l’ISO.
    </p>

    <template v-else-if="status">
      <p v-if="status.broken" class="banner bad" role="alert" data-testid="update-broken">
        Le dernier retour arrière a échoué : l’appliance doit être restaurée (procédure de sauvegarde et
        restauration). {{ status.broken.message }}
      </p>
      <p v-if="restarting" class="banner info" role="status" data-testid="update-restarting">
        L’appliance redémarre ses services. Cette page se recharge seule dès qu’elle répond.
      </p>

      <div class="grid-2 top">
        <section class="card" aria-labelledby="installee">
          <h2 id="installee">Version installée</h2>
          <p class="version" data-testid="update-current">{{ status.current_version || 'inconnue' }}</p>
          <dl class="kv">
            <dt>Dernière vérification</dt>
            <dd>{{ fmtDate(status.last_check_at) }}</dd>
            <dt>Résultat</dt>
            <dd>{{ status.last_check_result || '—' }}</dd>
          </dl>
          <div class="actions">
            <button type="button" data-testid="update-check" :disabled="busy" @click="send('check')">
              Vérifier maintenant
            </button>
            <button
              v-if="status.rollback_version"
              type="button"
              class="danger"
              data-testid="update-rollback"
              :disabled="busy"
              @click="ask('rollback')"
            >
              Revenir à {{ status.rollback_version }}
            </button>
          </div>
        </section>

        <section class="card" aria-labelledby="disponible">
          <h2 id="disponible">Version disponible</h2>
          <template v-if="available">
            <p class="version" data-testid="update-available">
              {{ available.version }}
              <span v-if="!available.newer" class="badge neutral">à jour</span>
              <span v-else-if="!available.compatible" class="badge bad">exige {{ available.min_from_version }}</span>
              <span v-else-if="isDownloaded" class="badge ok">téléchargée et vérifiée</span>
              <span v-else class="badge info">nouvelle</span>
            </p>
            <dl class="kv">
              <dt>Publiée</dt>
              <dd>{{ fmtDate(available.published_at) }}</dd>
              <dt>Taille</dt>
              <dd>{{ fmtSize(available.size_bytes) }}</dd>
              <template v-if="available.url">
                <dt>Release</dt>
                <dd><a :href="available.url" target="_blank" rel="noopener noreferrer">GitHub</a></dd>
              </template>
            </dl>
            <p v-if="available.newer && !available.compatible" class="hint">
              Installer d’abord une version intermédiaire ({{ available.min_from_version }} ou plus).
            </p>
            <div class="actions">
              <button
                v-if="canDownload"
                type="button"
                data-testid="update-download"
                :disabled="busy"
                @click="send('download', available.version)"
              >
                Télécharger {{ available.version }}
              </button>
              <button
                v-if="canApply"
                type="button"
                class="primary"
                data-testid="update-apply"
                :disabled="busy"
                @click="ask('apply')"
              >
                Mettre à jour vers {{ available.version }}
              </button>
            </div>
          </template>
          <p v-else class="muted">Aucune release connue. Lancez une vérification ou importez une archive.</p>
        </section>
      </div>

      <section v-if="op" class="card" aria-labelledby="operation" data-testid="update-operation">
        <h2 id="operation">
          {{ label(op) }}
          <span class="badge" :class="STATE[op.state]?.tone">{{ STATE[op.state]?.label || op.state }}</span>
        </h2>
        <p v-if="op.state === 'running'" role="status">{{ op.step }}</p>
        <p v-else-if="op.message" data-testid="update-message">{{ op.message }}</p>
        <details v-if="op.log.length" :open="op.state === 'running'">
          <summary>Journal</summary>
          <pre class="log">{{ op.log.join('\n') }}</pre>
        </details>
      </section>

      <section v-if="available?.notes" class="card" aria-labelledby="notes">
        <h2 id="notes">Notes de version {{ available.version }}</h2>
        <pre class="notes">{{ available.notes }}</pre>
      </section>

      <section class="card" aria-labelledby="hors-ligne">
        <h2 id="hors-ligne">Site sans Internet</h2>
        <p class="hint">
          Téléchargez <code>rackloom-X.Y.Z-update.tar</code> depuis la release GitHub sur un poste connecté,
          puis déposez-le ici. L’appliance vérifie la signature avant de le garder.
        </p>
        <div class="actions">
          <label class="button" :class="{ disabled: busy }">
            Choisir l’archive…
            <input
              ref="fileInput"
              type="file"
              accept=".tar,application/x-tar"
              class="visually-hidden"
              data-testid="update-upload"
              :disabled="busy"
              @change="upload"
            >
          </label>
          <span v-if="uploadProgress !== null" role="status">Envoi : {{ uploadProgress }} %</span>
        </div>
      </section>

      <section v-if="status.history?.length" class="card" aria-labelledby="historique">
        <h2 id="historique">Historique</h2>
        <div class="table-scroll">
          <table>
            <thead>
              <tr><th scope="col">Date</th><th scope="col">Opération</th><th scope="col">Résultat</th></tr>
            </thead>
            <tbody>
              <tr v-for="(h, i) in [...status.history].reverse()" :key="h.request_id || i">
                <td>{{ fmtDate(h.finished_at || h.started_at) }}</td>
                <td>{{ label(h) }}</td>
                <td><span class="badge" :class="STATE[h.state]?.tone">{{ STATE[h.state]?.label || h.state }}</span> {{ h.message }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>
    </template>

    <p v-else-if="!error" class="muted" role="status">Chargement…</p>

    <dialog ref="dialog" aria-labelledby="confirm-title" @cancel.prevent="closeDialog">
      <template v-if="confirm === 'apply' && available">
        <h2 id="confirm-title">Mettre à jour vers {{ available.version }} ?</h2>
        <p>
          L’appliance sera indisponible quelques minutes : arrêt des services, copie de la base,
          migrations, redémarrage. En cas d’échec, la version {{ status?.current_version }} est rétablie
          automatiquement avec sa base.
        </p>
      </template>
      <template v-else-if="confirm === 'rollback'">
        <h2 id="confirm-title">Revenir à {{ status?.rollback_version }} ?</h2>
        <p>
          La base est restaurée telle qu’elle était avant la mise à jour : <strong>tout ce qui a été écrit
          depuis (demandes, approbations, journaux) sera perdu.</strong>
        </p>
      </template>
      <div class="actions end">
        <button type="button" @click="closeDialog">Annuler</button>
        <button
          type="button"
          :class="confirm === 'rollback' ? 'danger' : 'primary'"
          data-testid="update-confirm"
          @click="confirmed"
        >
          {{ confirm === 'rollback' ? 'Revenir en arrière' : 'Mettre à jour' }}
        </button>
      </div>
    </dialog>
  </div>
</template>

<style scoped>
.top { align-items: stretch; }
.top .card { display: flex; flex-direction: column; }
.top .actions { margin-top: auto; padding-top: 1rem; }
.version { font-size: 1.28rem; font-weight: 600; letter-spacing: -0.02em; margin: 0.25rem 0 0.9rem; display: flex; align-items: center; gap: 0.6rem; flex-wrap: wrap; font-variant-numeric: tabular-nums; }
.card h2 { display: flex; align-items: center; gap: 0.6rem; flex-wrap: wrap; }
.log, .notes {
  margin: 0.5rem 0 0; padding: 0.75rem 0.9rem; background: var(--input-bg); border: 1px solid var(--border);
  border-radius: var(--radius); font-family: var(--font-mono); font-size: 0.64rem; line-height: 1.55;
  white-space: pre-wrap; overflow-wrap: anywhere; max-height: 22rem; overflow-y: auto;
}
.notes { font-family: var(--font); font-size: 0.72rem; }
.muted { color: var(--muted); }
.actions.end { justify-content: flex-end; margin-top: 1rem; }
label.button.disabled { opacity: 0.5; pointer-events: none; }
.visually-hidden { position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0 0 0 0); white-space: nowrap; }
label.button:focus-within { outline: 2px solid var(--primary-hover); outline-offset: 2px; }
table { width: 100%; border-collapse: collapse; font-size: 0.72rem; }
th, td { text-align: left; padding: 0.45rem 0.5rem; border-bottom: 1px solid var(--border); vertical-align: top; }
th { color: var(--muted); font-weight: 500; }
@media (max-width: 760px) {
  .grid-2 { grid-template-columns: minmax(0, 1fr); }
}
</style>
