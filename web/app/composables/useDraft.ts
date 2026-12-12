// Brouillon d'assistant repris sur n'importe quel appareil (ADR-0023, évolution n° 1).
// La saisie en cours est enregistrée côté serveur pour la personne seule, sans secret ni contenu de
// fichier. À l'ouverture, un brouillon plus récent que l'état publié est proposé, jamais imposé.
type Options = {
  wizard: string
  project?: () => string | null | undefined
  key?: () => string | null | undefined
  step: Ref<number>
  snapshot: () => Record<string, any>
  restore: (data: Record<string, any>, step: number) => void
  title?: () => string | undefined
  enabled?: () => boolean
}

function device(): string {
  if (typeof navigator === 'undefined') return 'navigateur'
  const ua = navigator.userAgent
  const kind = /Mobi|Android|iPhone/.test(ua) ? 'mobile' : /iPad|Tablet/.test(ua) ? 'tablette' : 'ordinateur'
  const browser = /Firefox\//.test(ua) ? 'Firefox' : /Edg\//.test(ua) ? 'Edge' : /Chrome\//.test(ua) ? 'Chrome' : /Safari\//.test(ua) ? 'Safari' : 'navigateur'
  return `${browser} sur ${kind}`
}

export function useDraft(opts: Options) {
  const api = useApi()
  const pending = ref<any | null>(null)
  const savedAt = ref<string | null>(null)
  const state = ref<'idle' | 'saving' | 'saved' | 'error'>('idle')
  const message = ref<string | null>(null)
  let revision: number | null = null
  let armed = false
  let timer: ReturnType<typeof setTimeout> | null = null
  let last = ''

  function query(): string {
    const q = new URLSearchParams()
    const p = opts.project?.()
    const k = opts.key?.()
    if (p) q.set('project', p)
    if (k) q.set('key', k)
    const s = q.toString()
    return s ? `?${s}` : ''
  }

  async function check(): Promise<void> {
    if (opts.enabled && !opts.enabled()) return
    try {
      const r = await api.get(`/drafts/${opts.wizard}${query()}`)
      const d = r?.draft
      if (d && JSON.stringify(d.data) !== JSON.stringify(opts.snapshot())) {
        pending.value = d
        revision = d.revision
      } else {
        revision = d?.revision ?? null
        armed = true
      }
      last = JSON.stringify(opts.snapshot())
    } catch {
      armed = true
    }
  }

  function resume(): void {
    if (!pending.value) return
    opts.restore(pending.value.data, pending.value.step)
    savedAt.value = pending.value.updated_at
    pending.value = null
    last = JSON.stringify(opts.snapshot())
    armed = true
  }

  async function discard(): Promise<void> {
    pending.value = null
    armed = true
    await clear()
  }

  async function save(): Promise<void> {
    const data = opts.snapshot()
    const text = JSON.stringify(data)
    if (text === last) return
    state.value = 'saving'
    try {
      const r = await api.put(`/drafts/${opts.wizard}${query()}`, {
        step: Math.max(0, Math.min(20, opts.step.value)),
        data,
        title: opts.title?.()?.slice(0, 120),
        device: device(),
        ...(revision !== null ? { revision } : {}),
      })
      revision = r.draft.revision
      savedAt.value = r.draft.updated_at
      last = text
      state.value = 'saved'
      message.value = null
    } catch (e: any) {
      state.value = 'error'
      message.value = e?.code === 'draft_conflict'
        ? 'Brouillon modifié sur un autre appareil : rechargez la page pour le reprendre.'
        : e?.code === 'secret_in_draft'
          ? 'Brouillon non enregistré : il ne garde jamais de secret.'
          : 'Brouillon non enregistré.'
    }
  }

  async function clear(): Promise<void> {
    if (timer) clearTimeout(timer)
    try {
      await api.del(`/drafts/${opts.wizard}${query()}`)
    } catch {
      // Un brouillon absent n'est pas une erreur.
    }
    revision = null
    savedAt.value = null
    state.value = 'idle'
    last = JSON.stringify(opts.snapshot())
  }

  watch(
    () => [JSON.stringify(opts.snapshot()), opts.step.value],
    () => {
      if (!armed || pending.value || (opts.enabled && !opts.enabled())) return
      if (timer) clearTimeout(timer)
      timer = setTimeout(save, 1200)
    },
  )
  onBeforeUnmount(() => {
    if (timer) {
      clearTimeout(timer)
      if (armed && !pending.value) void save()
    }
  })

  return { pending, savedAt, state, message, check, resume, discard, clear, save }
}
