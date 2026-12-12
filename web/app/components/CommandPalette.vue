<script setup lang="ts">
// Recherche globale ⌘K (ADR-0023, vague 6a, évolution 18). Pages du menu (filtrées sur place) et
// données de vos projets (projets, demandes, machines, applications) filtrées côté serveur. Clavier :
// ⌘K ou Ctrl+K pour ouvrir, flèches pour choisir, Entrée pour ouvrir, Échap pour fermer.
import type { NavGroup } from '~/utils/navigation'

const props = defineProps<{ groups: NavGroup[] }>()
const open = defineModel<boolean>('open', { default: false })
const api = useApi()
const router = useRouter()

type Item = { id: string; label: string; detail?: string; href: string; group: string; compose?: string }
const q = ref('')
const remote = ref<any | null>(null)
const error = ref<string | null>(null)
const active = ref(0)
const input = ref<HTMLInputElement | null>(null)
let timer: ReturnType<typeof setTimeout> | null = null
let seq = 0

const pages = computed<Item[]>(() => {
  const needle = q.value.trim().toLowerCase()
  const all = props.groups.flatMap(g => g.items.map(i => ({ ...i, groupTitle: g.title || 'Espace de travail' })))
  const hits = needle ? all.filter(i => i.label.toLowerCase().includes(needle) || i.blurb.toLowerCase().includes(needle)) : all.slice(0, 6)
  return hits.slice(0, 6).map(i => ({ id: `page:${i.to}`, label: i.label, detail: i.groupTitle, href: i.to, group: 'Pages' }))
})
const items = computed<Item[]>(() => {
  const out: Item[] = [...pages.value]
  for (const g of remote.value?.groups || []) {
    for (const [n, i] of g.items.entries()) out.push({ id: `${g.key}:${n}`, label: i.label, detail: i.detail, href: i.href, group: g.label })
  }
  for (const p of remote.value?.compose?.projects || []) {
    out.push({ id: `compose:${p.slug}`, label: `${remote.value.compose.label} : ${p.name}`, detail: 'Brouillon seulement : vous relisez et publiez', href: p.href, group: 'Assistant', compose: p.slug })
  }
  return out
})
const sections = computed(() => {
  const map = new Map<string, Item[]>()
  for (const i of items.value) map.set(i.group, [...(map.get(i.group) || []), i])
  return [...map.entries()].map(([label, list]) => ({ label, list }))
})
const activeItem = computed(() => items.value[active.value])

watch(q, (value) => {
  active.value = 0
  error.value = null
  if (timer) clearTimeout(timer)
  const text = value.trim()
  if (text.length < 2) {
    remote.value = null
    return
  }
  timer = setTimeout(async () => {
    const mine = ++seq
    try {
      const out = await api.get(`/search?q=${encodeURIComponent(text.slice(0, 80))}`)
      if (mine === seq) remote.value = out
    } catch (e) {
      if (mine === seq) error.value = errorText(e)
    }
  }, 150)
})
watch(open, async (value) => {
  if (value) {
    q.value = ''
    remote.value = null
    active.value = 0
    await nextTick()
    input.value?.focus()
  }
})

function onKey(e: KeyboardEvent) {
  if (e.key === 'ArrowDown') {
    e.preventDefault()
    active.value = items.value.length ? (active.value + 1) % items.value.length : 0
  } else if (e.key === 'ArrowUp') {
    e.preventDefault()
    active.value = items.value.length ? (active.value - 1 + items.value.length) % items.value.length : 0
  } else if (e.key === 'Enter' && activeItem.value) {
    e.preventDefault()
    go(activeItem.value)
  } else if (e.key === 'Escape') {
    open.value = false
  }
}
function go(item: Item) {
  if (item.compose) putPrefill('assembly', item.compose, { from: 'la recherche', values: { sentence: q.value.trim() } })
  open.value = false
  router.push(item.href)
}
function onGlobal(e: KeyboardEvent) {
  if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
    e.preventDefault()
    open.value = !open.value
  }
}
onMounted(() => window.addEventListener('keydown', onGlobal))
onBeforeUnmount(() => window.removeEventListener('keydown', onGlobal))
const indexOf = (item: Item) => items.value.indexOf(item)
</script>

<template>
  <div v-if="open" class="palette-scrim" data-testid="palette" @click.self="open = false">
    <div class="palette" role="dialog" aria-modal="true" aria-labelledby="palette-title">
      <h2 id="palette-title" class="sr-only">Rechercher dans Rackloom</h2>
      <div class="palette-input">
        <svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="11" cy="11" r="7" /><path d="m20 20-3.5-3.5" /></svg>
        <input
          ref="input"
          v-model="q"
          type="text"
          role="combobox"
          aria-expanded="true"
          aria-controls="palette-list"
          aria-autocomplete="list"
          :aria-activedescendant="activeItem ? `palette-${activeItem.id}` : undefined"
          placeholder="Une page, un projet, CHG-0012, une machine, ou une phrase…"
          maxlength="80"
          data-testid="palette-input"
          @keydown="onKey"
        >
        <kbd>Échap</kbd>
      </div>
      <div v-if="error" class="banner bad small" role="alert">{{ error }}</div>
      <ul id="palette-list" role="listbox" aria-label="Résultats" class="palette-list">
        <template v-for="s in sections" :key="s.label">
          <li role="presentation" class="palette-section">{{ s.label }}</li>
          <li
            v-for="item in s.list"
            :id="`palette-${item.id}`"
            :key="item.id"
            role="option"
            :aria-selected="activeItem?.id === item.id"
            :class="{ on: activeItem?.id === item.id }"
            :data-testid="`palette-item-${item.id}`"
            @mousemove="active = indexOf(item)"
            @click="go(item)"
          >
            <span class="palette-label">{{ item.label }}</span>
            <span v-if="item.detail" class="palette-detail">{{ item.detail }}</span>
          </li>
        </template>
        <li v-if="q.trim().length >= 2 && remote && !items.length" role="presentation" class="palette-empty">Aucun résultat dans vos projets.</li>
      </ul>
      <p class="palette-foot small muted">↑ ↓ pour choisir · Entrée pour ouvrir · seuls vos projets sont cherchés</p>
    </div>
  </div>
</template>

<style scoped>
.palette-scrim { position: fixed; inset: 0; z-index: 60; background: rgba(5, 8, 14, 0.62); display: flex; justify-content: center; align-items: flex-start; padding: 12vh 1rem 1rem; }
.palette { width: min(40rem, 100%); background: var(--surface); border: 1px solid var(--border-strong); border-radius: calc(var(--radius) + 4px); box-shadow: 0 24px 60px rgba(0, 0, 0, 0.45); overflow: hidden; }
.palette-input { display: flex; align-items: center; gap: 0.6rem; padding: 0.75rem 0.9rem; border-bottom: 1px solid var(--border); }
.palette-input svg { width: 18px; height: 18px; fill: none; stroke: var(--muted); stroke-width: 1.8; flex: none; }
.palette-input input { flex: 1; min-width: 0; border: 0; background: transparent; color: var(--text); font-size: 0.9rem; outline: none; padding: 0.2rem 0; }
.palette-input kbd { font-size: 0.62rem; color: var(--muted); border: 1px solid var(--border-strong); border-radius: 4px; padding: 0.05rem 0.35rem; }
.palette-list { list-style: none; margin: 0; padding: 0.35rem; max-height: 55vh; overflow-y: auto; }
.palette-section { font-size: 0.62rem; letter-spacing: 0.06em; text-transform: uppercase; color: var(--muted); padding: 0.6rem 0.55rem 0.25rem; }
.palette-list [role="option"] { display: flex; flex-direction: column; gap: 0.1rem; padding: 0.45rem 0.55rem; border-radius: var(--radius); cursor: pointer; }
.palette-list [role="option"].on { background: var(--primary-soft); }
.palette-label { color: var(--text); font-size: 0.8rem; }
.palette-detail { color: var(--muted); font-size: 0.68rem; }
.palette-empty { color: var(--muted); font-size: 0.75rem; padding: 0.75rem 0.55rem; }
.palette-foot { margin: 0; padding: 0.5rem 0.9rem; border-top: 1px solid var(--border); }
</style>
