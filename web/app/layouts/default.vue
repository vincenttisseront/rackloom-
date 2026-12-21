<script setup lang="ts">
const session = useSession()
const api = useApi()
const route = useRoute()

const caps = computed(() => capabilities(session.value))
const groups = computed(() => navGroups(caps.value))
const current = computed(() => findNav(groups.value, route.path))
// Fil d'Ariane des sections de plateforme ; les pages projet ont déjà le leur (.crumbs).
const trail = computed(() => {
  const hit = current.value
  if (!hit || !hit.group.title) return null
  return hit
})

// Tracés d'icônes (24 × 24, trait) : décoratifs, le libellé porte le sens.
const ICONS: Record<string, string> = {
  deploy: 'M12 3v12M7 8l5-5 5 5M4 15v5h16v-5',
  home: 'M3 10.5 12 3l9 7.5V20a1 1 0 0 1-1 1h-5v-6h-6v6H4a1 1 0 0 1-1-1z',
  deps: 'M6 3v6m0 6v6M6 9a3 3 0 1 0 0 6 3 3 0 0 0 0-6zm12-6a3 3 0 1 0 0 6 3 3 0 0 0 0-6zm0 6v3a3 3 0 0 1-3 3H9',
  atelier: 'M14.7 6.3a4 4 0 0 0-5.4 5.4L3 18l3 3 6.3-6.3a4 4 0 0 0 5.4-5.4l-2.5 2.5-2.4-.6-.6-2.4z',
  layers: 'M12 3 3 8l9 5 9-5zM3 13l9 5 9-5M3 17.5l9 5 9-5',
  image: 'M4 5h16v14H4zM4 15l4-4 4 4 3-3 5 5M15 9.5h.01',
  flag: 'M5 21V4m0 0h11l-2 4 2 4H5',
  server: 'M4 4h16v6H4zM4 14h16v6H4zM8 7h.01M8 17h.01',
  radar: 'M12 3a9 9 0 1 0 9 9M12 7a5 5 0 1 0 5 5M12 12l7-7M12 12h.01',
  spark: 'M12 3v4M12 17v4M3 12h4M17 12h4M6 6l2.5 2.5M15.5 15.5 18 18M6 18l2.5-2.5M15.5 8.5 18 6',
  stack: 'M4 6h16M4 12h16M4 18h16M8 6v12',
  folder: 'M3 6a1 1 0 0 1 1-1h5l2 2h9a1 1 0 0 1 1 1v10a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1z',
  plug: 'M9 3v5M15 3v5M6 8h12v3a6 6 0 0 1-12 0zM12 17v4',
  users: 'M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM2 21a7 7 0 0 1 14 0M17 3.5a4 4 0 0 1 0 7.5M22 21a7 7 0 0 0-4-6.3',
  key: 'M15 7a4 4 0 1 1-3.9 4.9L4 19v2h3v-2h2v-2h2l1.1-1.1A4 4 0 0 1 15 7zm1.5 1.5h.01',
  id: 'M3 5h18v14H3zM8 11a2 2 0 1 0 0-4 2 2 0 0 0 0 4zM5 16a3 3 0 0 1 6 0M14 9h4M14 13h4',
  scale: 'M12 3v18M7 21h10M5 7h14M5 7l-3 6a3 3 0 0 0 6 0zM19 7l-3 6a3 3 0 0 0 6 0z',
  audit: 'M9 12l2 2 4-4M12 3l8 3v6c0 4.5-3.4 8.3-8 9-4.6-.7-8-4.5-8-9V6z',
  update: 'M4 12a8 8 0 0 1 14-5.3L20 9M20 4v5h-5M20 12a8 8 0 0 1-14 5.3L4 15M4 20v-5h5',
  pulse: 'M3 12h4l3-8 4 16 3-8h4',
  box: 'M3 7.5 12 3l9 4.5v9L12 21l-9-4.5zM3 7.5l9 4.5 9-4.5M12 12v9',
  puzzle: 'M10 3h4v3a2 2 0 1 0 4 0V3h3v7h-3a2 2 0 1 0 0 4h3v7h-7v-3a2 2 0 1 0-4 0v3H3v-7h3a2 2 0 1 0 0-4H3V3z',
  globe: 'M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM3 12h18M12 3c2.5 2.5 3.5 5.5 3.5 9s-1 6.5-3.5 9c-2.5-2.5-3.5-5.5-3.5-9s1-6.5 3.5-9z',
  chart: 'M4 20V11M10 20V5M16 20v-6M21 20H3',
  clock: 'M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM12 7v5l3 2',
  gauge: 'M4 18a8 8 0 1 1 16 0M12 18l4-6M4 18h16',
  bell: 'M6 16V11a6 6 0 1 1 12 0v5l1.5 2h-15zM10 20a2 2 0 0 0 4 0',
  grid: 'M4 4h7v7H4zM13 4h7v7h-7zM4 13h7v7H4zM13 13h7v7h-7z',
  menu: 'M4 7h16M4 12h16M4 17h16',
  close: 'M6 6l12 12M18 6 6 18',
}

const menuOpen = ref(false)
const paletteOpen = ref(false)
const shortcut = ref('Ctrl K')
onMounted(() => {
  if (/Mac|iPhone|iPad/.test(navigator.platform || navigator.userAgent)) shortcut.value = '⌘K'
})
watch(paletteOpen, (v) => { if (v) menuOpen.value = false })
watch(() => route.fullPath, () => { menuOpen.value = false })

// Menu en accordéon : un seul groupe titré ouvert à la fois, pour que la barre tienne dans
// un écran quel que soit le nombre de pages accessibles. Le groupe de la page courante s'ouvre
// à chaque navigation ; ailleurs (accueil), le dernier groupe ouvert est conservé, sinon le
// premier. Valeur '' : l'utilisateur a tout replié.
const OPEN_KEY = 'rackloom.nav.open'
const openGroup = ref<string | null>(null)
onMounted(() => {
  if (openGroup.value === null) openGroup.value = localStorage.getItem(OPEN_KEY)
})
watch(() => current.value?.group.id, (id) => {
  if (id && id !== 'travail') openGroup.value = id
}, { immediate: true })
watch(openGroup, (id) => {
  if (id !== null) localStorage.setItem(OPEN_KEY, id)
})
const openId = computed(() => {
  const titled = groups.value.filter(g => g.title)
  if (openGroup.value === '') return ''
  if (titled.some(g => g.id === openGroup.value)) return openGroup.value as string
  return titled[0]?.id ?? ''
})
function toggleGroup(id: string) {
  openGroup.value = openId.value === id ? '' : id
}
const isOpen = (g: { id: string; title: string }) => !g.title || openId.value === g.id

const initials = computed(() => {
  const name = session.value?.user.display_name || ''
  // Seuls les mots qui commencent par une lettre comptent : « Alice (opératrice) » donne « AO », pas « A( ».
  const words = name.split(/\s+/).map(w => w.replace(/^[^\p{L}]+/u, '')).filter(Boolean)
  return words.slice(0, 2).map(w => w[0]!.toUpperCase()).join('') || '?'
})

async function logout() {
  try {
    await api.post('/auth/logout')
  } finally {
    session.value = null
    await navigateTo('/connexion')
  }
}
</script>

<template>
  <div class="shell" :class="{ authed: !!session }">
    <a class="skip-link" href="#contenu">Aller au contenu</a>

    <template v-if="session">
      <header class="mobile-bar">
        <NuxtLink to="/" class="brand"><img src="/rackloom-mark.svg" alt="" width="26" height="26" class="brand-mark">Rackloom</NuxtLink>
        <span class="mobile-actions">
        <button type="button" data-testid="open-palette-mobile" @click="paletteOpen = true">
          <svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"><circle cx="11" cy="11" r="7" /><path d="m20 20-3.5-3.5" /></svg>
          <span class="sr-only">Rechercher</span>
        </button>
        <button
          type="button"
          :aria-expanded="menuOpen"
          aria-controls="barre-laterale"
          @click="menuOpen = !menuOpen"
        >
          <svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"><path :d="menuOpen ? ICONS.close : ICONS.menu" /></svg>
          <span class="sr-only">{{ menuOpen ? 'Fermer le menu' : 'Ouvrir le menu' }}</span>
        </button>
        </span>
      </header>
      <button v-if="menuOpen" type="button" class="scrim" tabindex="-1" aria-hidden="true" @click="menuOpen = false" />

      <aside id="barre-laterale" class="sidebar" :class="{ open: menuOpen }" @keydown.esc="menuOpen = false">
        <NuxtLink to="/" class="brand brand-desktop"><img src="/rackloom-mark.svg" alt="" width="28" height="28" class="brand-mark">Rackloom</NuxtLink>
        <button type="button" class="search-open" data-testid="open-palette" @click="menuOpen = false; paletteOpen = true">
          <svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="11" cy="11" r="7" /><path d="m20 20-3.5-3.5" /></svg>
          <span>Rechercher…</span><kbd aria-hidden="true">{{ shortcut }}</kbd>
        </button>
        <nav class="side-nav" aria-label="Navigation principale">
          <div v-for="g in groups" :key="g.id" class="nav-group" :data-testid="`nav-${g.id}`">
            <button
              v-if="g.title"
              :id="`nav-title-${g.id}`"
              type="button"
              class="nav-group-title"
              :class="{ 'has-active': current?.group.id === g.id }"
              :aria-expanded="isOpen(g)"
              :aria-controls="`nav-list-${g.id}`"
              @click="toggleGroup(g.id)"
            ><span class="nav-group-label">{{ g.title }}</span><span class="nav-count" aria-hidden="true">{{ g.items.length }}</span><svg class="chev" viewBox="0 0 24 24" aria-hidden="true"><path d="M9 6l6 6-6 6" /></svg></button>
            <ul v-show="isOpen(g)" :id="`nav-list-${g.id}`" :aria-labelledby="g.title ? `nav-title-${g.id}` : undefined">
              <li v-for="item in g.items" :key="item.to">
                <NuxtLink
                  :to="item.to"
                  :class="{ active: current?.item.to === item.to }"
                  :aria-current="current?.item.to === item.to ? 'page' : undefined"
                ><svg viewBox="0 0 24 24" aria-hidden="true"><path :d="ICONS[item.icon || 'home']" /></svg>{{ item.label }}</NuxtLink>
              </li>
            </ul>
          </div>
        </nav>
        <div class="who">
          <span class="avatar" aria-hidden="true">{{ initials }}</span>
          <span class="who-name">{{ session.user.display_name }}<NuxtLink to="/mes-notifications" class="who-link" data-testid="my-notifications">Mes notifications</NuxtLink></span>
          <button type="button" @click="logout">Se déconnecter</button>
        </div>
      </aside>
    </template>

    <CommandPalette v-if="session" v-model:open="paletteOpen" :groups="groups" />
    <main id="contenu" :key="route.path" tabindex="-1">
      <nav v-if="session && trail" class="trail" aria-label="Fil d’Ariane" data-testid="trail">
        <NuxtLink v-if="caps.admin || caps.publisher || caps.connectors" :to="`/admin#${trail.group.id}`">{{ trail.group.title }}</NuxtLink>
        <span v-else>{{ trail.group.title }}</span>
        <span aria-hidden="true"> › </span>
        <span aria-current="page">{{ trail.item.label }}</span>
      </nav>
      <JourneyBar v-if="session && route.query.parcours" />
      <slot />
    </main>
  </div>
</template>
