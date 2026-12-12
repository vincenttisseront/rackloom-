<script setup lang="ts">
// Conteneurs et exposition (ADR-0022, vague 2) : profils d'exposition versionnés (lecture seule,
// chargés depuis le catalogue) et, par environnement, registres d'images approuvés, autorisation
// d'exposition Internet, réseaux partenaires et domaine. Chaque modification crée une version de
// la politique de l'environnement, avec motif et réauthentification.
const api = useApi()
const { guarded } = useStepUp()
const profiles = ref<any[]>([])
const selected = ref<any | null>(null)
const rows = ref<any[]>([])
const editing = ref<any | null>(null)
const error = ref<string | null>(null)
const notice = ref<string | null>(null)
const busy = ref(false)

async function load() {
  const [p, envs] = await Promise.all([api.get('/exposure-profiles'), api.get('/admin/environments')])
  profiles.value = p
  rows.value = await Promise.all(
    envs.map(async (e: any) => ({ env: e, policy: await api.get(`/admin/environments/${e.id}/containers`) })),
  )
}

onMounted(async () => {
  try {
    await load()
  } catch (e) {
    error.value = errorText(e)
  }
})

function edit(row: any) {
  editing.value = {
    env: row.env,
    before: row.policy,
    registries: row.policy.allowed_registries.join('\n'),
    public_exposure: row.policy.public_exposure,
    partner_ranges: row.policy.partner_ranges.join('\n'),
    domain: row.policy.domain || '',
    linux_admin_allowed: !!row.policy.linux_admin_allowed,
    gate: { ...(row.policy.quality_gate || { required: false, max_critical: 0, max_high: 0, max_age_days: 7 }) },
    reason: '',
  }
}

function gateText(g: any): string {
  if (!g?.required) return 'Non exigée'
  return `Exigée : ${g.max_critical} critique(s), ${g.max_high} haute(s) au plus, analyse de moins de ${g.max_age_days} jour(s)`
}

function lines(text: string): string[] {
  return text.split(/[\n,]/).map(s => s.trim()).filter(Boolean)
}

const compareRows = computed(() => {
  const e = editing.value
  if (!e) return []
  const join = (xs: string[]) => (xs.length ? xs.join(', ') : '—')
  const pairs: [string, string, string, string][] = [
    ['registries', 'Registres approuvés', join(e.before.allowed_registries), join(lines(e.registries))],
    ['public', 'Exposition Internet', e.before.public_exposure ? 'Autorisée' : 'Refusée', e.public_exposure ? 'Autorisée' : 'Refusée'],
    ['partners', 'Réseaux partenaires', join(e.before.partner_ranges), join(lines(e.partner_ranges))],
    ['domain', 'Domaine (remplace celui du profil)', e.before.domain || '—', e.domain.trim() || '—'],
    ['linux_admin', 'Accès Linux « Administration »', e.before.linux_admin_allowed ? 'Autorisé' : 'Refusé', e.linux_admin_allowed ? 'Autorisé' : 'Refusé'],
    ['quality', 'Porte de qualité des images', gateText(e.before.quality_gate), gateText(e.gate)],
  ]
  return pairs.map(([field, label, before, after]) => ({
    field, label, before, after, change: before === after ? 'unchanged' : before === '—' ? 'added' : after === '—' ? 'removed' : 'modified',
  }))
})

async function save() {
  const e = editing.value
  if (!e) return
  busy.value = true
  error.value = null
  try {
    const r: any = await guarded('modifier la politique de l’environnement', () =>
      api.post(`/admin/environments/${e.env.id}/containers`, {
        allowed_registries: lines(e.registries),
        public_exposure: e.public_exposure,
        partner_ranges: lines(e.partner_ranges),
        domain: e.domain.trim() || null,
        linux_admin_allowed: e.linux_admin_allowed,
        quality_gate: {
          required: !!e.gate.required,
          max_critical: Number(e.gate.max_critical),
          max_high: Number(e.gate.max_high),
          max_age_days: Number(e.gate.max_age_days),
        },
        reason: e.reason,
      }))
    notice.value = `Politique de ${e.env.project?.name || ''} / ${e.env.name} : version ${r.policy_version}.`
    editing.value = null
    await load()
  } catch (err) {
    error.value = errorText(err)
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <div>
    <div class="page-head">
      <div>
        <h1>Conteneurs, exposition, accès Linux et qualité</h1>
        <p class="small muted">
          Les profils traduisent l’exposition demandée (interne, partenaires, Internet) en règles Traefik ; la politique de
          chaque environnement dit quels registres d’images sont admis et si Internet est autorisé.
        </p>
      </div>
    </div>
    <div v-if="error" class="banner bad" role="alert">{{ error }}</div>
    <div v-if="notice" class="banner ok" role="status" data-testid="exposure-notice">{{ notice }}</div>

    <section class="card" aria-labelledby="profiles-title" data-testid="exposure-profiles">
      <h2 id="profiles-title">Profils d’exposition</h2>
      <p class="small muted">Chargés depuis le catalogue, immuables par version ; le résolveur lit la dernière version de chaque niveau.</p>
      <div class="table-scroll">
        <table>
          <thead>
            <tr><th scope="col">Niveau</th><th scope="col">Profil</th><th scope="col">Version</th><th scope="col">Description</th><th scope="col">Empreinte</th><th scope="col"><span class="sr-only">Détail</span></th></tr>
          </thead>
          <tbody>
            <tr v-for="p in profiles" :key="`${p.slug}@${p.version}`" :data-testid="`profile-${p.slug}`">
              <td><span class="badge info">{{ p.exposure_label }}</span></td>
              <th scope="row">{{ p.title }}</th>
              <td class="mono">{{ p.version }}</td>
              <td class="small">{{ p.description }}</td>
              <td class="mono small">{{ p.digest.slice(0, 12) }}</td>
              <td><button type="button" :data-testid="`profile-open-${p.slug}`" @click="selected = selected?.slug === p.slug ? null : p">{{ selected?.slug === p.slug ? 'Masquer' : 'Règles' }}</button></td>
            </tr>
          </tbody>
        </table>
      </div>
      <div v-if="selected" class="sub" data-testid="profile-rules">
        <h3>{{ selected.title }} <span class="mono small">{{ selected.slug }}@{{ selected.version }}</span></h3>
        <div class="table-scroll">
          <table>
            <tbody>
              <tr v-for="r in selected.rules" :key="r.label"><th scope="row">{{ r.label }}</th><td>{{ r.value }}</td></tr>
            </tbody>
          </table>
        </div>
      </div>
    </section>

    <section class="card" aria-labelledby="envs-title" data-testid="container-policies">
      <h2 id="envs-title">Politique par environnement</h2>
      <div class="table-scroll">
        <table>
          <thead>
            <tr>
              <th scope="col">Projet / environnement</th><th scope="col">Registres approuvés</th><th scope="col">Internet</th>
              <th scope="col">Réseaux partenaires</th><th scope="col">Domaine</th><th scope="col">Linux « Administration »</th><th scope="col">Porte de qualité</th><th scope="col">Politique</th><th scope="col"><span class="sr-only">Modifier</span></th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="r in rows" :key="r.env.id" :data-testid="`container-policy-${r.env.project?.slug}-${r.env.slug}`">
              <th scope="row">{{ r.env.project?.name }} / {{ r.env.name }}</th>
              <td class="mono small">{{ r.policy.allowed_registries.join(', ') || '—' }}</td>
              <td><span class="badge" :class="r.policy.public_exposure ? 'warn' : 'neutral'">{{ r.policy.public_exposure ? 'Autorisée' : 'Refusée' }}</span></td>
              <td class="mono small">{{ r.policy.partner_ranges.join(', ') || '—' }}</td>
              <td class="mono small">{{ r.policy.domain || 'du profil' }}</td>
              <td><span class="badge" :class="r.policy.linux_admin_allowed ? 'warn' : 'neutral'">{{ r.policy.linux_admin_allowed ? 'Autorisé' : 'Refusé' }}</span></td>
              <td class="small" :data-testid="`quality-gate-${r.env.project?.slug}-${r.env.slug}`">
                <span class="badge" :class="r.policy.quality_gate?.required ? 'info' : 'neutral'">{{ r.policy.quality_gate?.required ? 'Exigée' : 'Non exigée' }}</span>
                <span v-if="r.policy.quality_gate?.required" class="muted"> ≤ {{ r.policy.quality_gate.max_critical }} crit. · {{ r.policy.quality_gate.max_high }} hautes · {{ r.policy.quality_gate.max_age_days }} j</span>
              </td>
              <td class="small">v{{ r.policy.policy_version }}</td>
              <td><button type="button" :data-testid="`container-policy-edit-${r.env.project?.slug}-${r.env.slug}`" @click="edit(r)">Modifier</button></td>
            </tr>
          </tbody>
        </table>
      </div>

      <div v-if="editing" class="sub" data-testid="container-policy-form">
        <h3>{{ editing.env.project?.name }} / {{ editing.env.name }}</h3>
        <div class="form-grid">
          <label for="cp-reg">Registres approuvés (un par ligne, sans https://)</label>
          <textarea id="cp-reg" v-model="editing.registries" rows="3" class="mono" data-testid="cp-registries" />
          <label for="cp-part">Réseaux partenaires (CIDR, un par ligne)</label>
          <textarea id="cp-part" v-model="editing.partner_ranges" rows="3" class="mono" data-testid="cp-partners" />
          <label for="cp-domain">Domaine des applications (laisser vide : domaine du profil)</label>
          <input id="cp-domain" v-model="editing.domain" type="text" class="mono" data-testid="cp-domain">
          <label class="check"><input v-model="editing.public_exposure" type="checkbox" data-testid="cp-public"> Autoriser l’exposition Internet</label>
          <label class="check"><input v-model="editing.linux_admin_allowed" type="checkbox" data-testid="cp-linux-admin"> Autoriser le niveau d’accès Linux « Administration » (sudo complet)</label>
          <fieldset class="gate">
            <legend>Porte de qualité des images (verdict de la source d’analyse)</legend>
            <label class="check"><input v-model="editing.gate.required" type="checkbox" data-testid="cp-gate-required"> Exiger un verdict récent et conforme avant chaque livraison</label>
            <div class="gate-grid">
              <label for="cp-gate-crit">Critiques admises</label>
              <input id="cp-gate-crit" v-model.number="editing.gate.max_critical" type="number" min="0" max="1000" :disabled="!editing.gate.required" data-testid="cp-gate-critical">
              <label for="cp-gate-high">Hautes admises</label>
              <input id="cp-gate-high" v-model.number="editing.gate.max_high" type="number" min="0" max="1000" :disabled="!editing.gate.required" data-testid="cp-gate-high">
              <label for="cp-gate-age">Âge maximal de l’analyse (jours)</label>
              <input id="cp-gate-age" v-model.number="editing.gate.max_age_days" type="number" min="1" max="90" :disabled="!editing.gate.required" data-testid="cp-gate-age">
            </div>
            <p class="small muted">Revérifiée au démarrage effectif de chaque livraison (règle d’admission R150).</p>
          </fieldset>
        </div>
        <h4>Instantané avant modification</h4>
        <CompareTable :rows="compareRows" testid="cp-compare" />
        <label for="cp-reason" class="reason">Motif</label>
        <input id="cp-reason" v-model="editing.reason" type="text" maxlength="500" data-testid="cp-reason">
        <div class="actions">
          <button type="button" @click="editing = null">Annuler</button>
          <button type="button" class="primary" :disabled="busy || !editing.reason.trim()" data-testid="cp-save" @click="save">Enregistrer une nouvelle version</button>
        </div>
      </div>
    </section>
    <StepUpDialog />
  </div>
</template>

<style scoped>
.sub { margin-top: 1rem; padding-top: 1rem; border-top: 1px solid var(--border); }
.form-grid { display: grid; gap: 0.4rem; max-width: 42rem; }
.form-grid textarea, .form-grid input[type='text'] { width: 100%; }
.check { display: inline-flex; align-items: center; gap: 0.4rem; margin-top: 0.4rem; }
.check input { width: auto; }
.reason { display: block; margin-top: 0.8rem; font-weight: 500; }
.gate { border: 1px solid var(--border); border-radius: var(--radius); padding: 0.6rem 0.8rem; margin-top: 0.6rem; }
.gate-grid { display: grid; grid-template-columns: max-content 8rem; gap: 0.4rem 0.8rem; align-items: center; margin-top: 0.4rem; }
.sr-only { position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0 0 0 0); }
</style>
