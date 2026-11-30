<script setup lang="ts">
const session = useSession()
const api = useApi()
const route = useRoute()

const isAdmin = computed(() => hasRole(session.value, 'platform_admin'))
const isPublisher = computed(() => hasRole(session.value, 'template_publisher'))
const isAuthor = computed(() => hasRole(session.value, 'template_author'))
const isAuditor = computed(() => hasRole(session.value, 'auditor'))
const canConnectors = computed(() =>
  isAdmin.value
  || hasRole(session.value, 'connector_admin')
  || hasRole(session.value, 'project_admin'),
)

// Tracés d'icônes (24 × 24, trait) : décoratifs, le libellé porte le sens.
const ICONS: Record<string, string> = {
  home: 'M3 10.5 12 3l9 7.5V20a1 1 0 0 1-1 1h-5v-6h-6v6H4a1 1 0 0 1-1-1z',
  deps: 'M6 3v6m0 6v6M6 9a3 3 0 1 0 0 6 3 3 0 0 0 0-6zm12-6a3 3 0 1 0 0 6 3 3 0 0 0 0-6zm0 6v3a3 3 0 0 1-3 3H9',
  atelier: 'M14.7 6.3a4 4 0 0 0-5.4 5.4L3 18l3 3 6.3-6.3a4 4 0 0 0 5.4-5.4l-2.5 2.5-2.4-.6-.6-2.4z',
  admin: 'M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6zm7.4-3a7.4 7.4 0 0 0-.1-1.2l2-1.6-2-3.4-2.4 1a7.5 7.5 0 0 0-2-1.2L14.5 3h-5l-.4 2.6a7.5 7.5 0 0 0-2 1.2l-2.4-1-2 3.4 2 1.6a7.4 7.4 0 0 0 0 2.4l-2 1.6 2 3.4 2.4-1a7.5 7.5 0 0 0 2 1.2l.4 2.6h5l.4-2.6a7.5 7.5 0 0 0 2-1.2l2.4 1 2-3.4-2-1.6c.1-.4.1-.8.1-1.2z',
  audit: 'M9 12l2 2 4-4M12 3l8 3v6c0 4.5-3.4 8.3-8 9-4.6-.7-8-4.5-8-9V6z',
  chev: 'M9 6l6 6-6 6',
  menu: 'M4 7h16M4 12h16M4 17h16',
  close: 'M6 6l12 12M18 6 6 18',
}

const adminLinks = computed(() => {
  const items: { to: string; label: string }[] = []
  if (isPublisher.value || canConnectors.value || isAdmin.value) items.push({ to: '/admin', label: "Vue d'ensemble" })
  if (isPublisher.value) items.push({ to: '/admin/templates', label: 'Templates' }, { to: '/admin/images', label: "Fabrique d'images" })
  if (canConnectors.value) items.push({ to: '/admin/connecteurs', label: 'Connecteurs' })
  if (isAdmin.value) {
    items.push(
      { to: '/admin/environnements', label: 'Environnements' },
      { to: '/admin/gouvernance', label: 'Gouvernance' },
      { to: '/admin/identites', label: 'Identités' },
      { to: '/admin/sso', label: 'SSO OIDC' },
      { to: '/admin/bundles', label: 'Bundles hors ligne' },
      { to: '/admin/telemetry', label: 'Télémétrie' },
      { to: '/admin/adaptateurs', label: 'Adaptateurs' },
      { to: '/admin/mise-a-jour', label: "Mise à jour de l'appliance" },
    )
  }
  return items
})

const inAdmin = computed(() => route.path === '/admin' || route.path.startsWith('/admin/'))
const adminOpen = ref(inAdmin.value)
watch(inAdmin, (v) => { if (v) adminOpen.value = true })

const menuOpen = ref(false)
watch(() => route.fullPath, () => { menuOpen.value = false })

const initials = computed(() => {
  const name = session.value?.user.display_name || ''
  return name.split(/\s+/).filter(Boolean).slice(0, 2).map(w => w[0]?.toUpperCase()).join('') || '?'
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
        <button
          type="button"
          :aria-expanded="menuOpen"
          aria-controls="barre-laterale"
          @click="menuOpen = !menuOpen"
        >
          <svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"><path :d="menuOpen ? ICONS.close : ICONS.menu" /></svg>
          <span class="sr-only">{{ menuOpen ? 'Fermer le menu' : 'Ouvrir le menu' }}</span>
        </button>
      </header>
      <button v-if="menuOpen" type="button" class="scrim" tabindex="-1" aria-hidden="true" @click="menuOpen = false" />

      <aside id="barre-laterale" class="sidebar" :class="{ open: menuOpen }" @keydown.esc="menuOpen = false">
        <NuxtLink to="/" class="brand brand-desktop"><img src="/rackloom-mark.svg" alt="" width="28" height="28" class="brand-mark">Rackloom</NuxtLink>
        <nav class="side-nav" aria-label="Navigation principale">
          <div class="nav-group">
            <ul>
              <li>
                <NuxtLink to="/"><svg viewBox="0 0 24 24" aria-hidden="true"><path :d="ICONS.home" /></svg>Accueil</NuxtLink>
              </li>
              <li>
                <NuxtLink to="/dependances"><svg viewBox="0 0 24 24" aria-hidden="true"><path :d="ICONS.deps" /></svg>Dépendances</NuxtLink>
              </li>
              <li v-if="isAuthor || isPublisher || isAdmin">
                <NuxtLink to="/atelier" :class="{ active: route.path.startsWith('/atelier') }"><svg viewBox="0 0 24 24" aria-hidden="true"><path :d="ICONS.atelier" /></svg>Atelier</NuxtLink>
              </li>
            </ul>
          </div>

          <div v-if="adminLinks.length || isAuditor || isAdmin" class="nav-group">
            <span class="nav-group-title">Plateforme</span>
            <ul>
              <li v-if="adminLinks.length">
                <button
                  type="button"
                  class="nav-toggle"
                  :aria-expanded="adminOpen"
                  aria-controls="nav-administration"
                  @click="adminOpen = !adminOpen"
                >
                  <svg viewBox="0 0 24 24" aria-hidden="true"><path :d="ICONS.admin" /></svg>
                  Administration
                  <svg class="chev" viewBox="0 0 24 24" aria-hidden="true"><path :d="ICONS.chev" /></svg>
                </button>
                <ul v-show="adminOpen" id="nav-administration" class="nav-sub">
                  <li v-for="l in adminLinks" :key="l.to">
                    <NuxtLink :to="l.to">{{ l.label }}</NuxtLink>
                  </li>
                </ul>
              </li>
              <li v-if="isAuditor || isAdmin">
                <NuxtLink to="/audit"><svg viewBox="0 0 24 24" aria-hidden="true"><path :d="ICONS.audit" /></svg>Audit</NuxtLink>
              </li>
            </ul>
          </div>
        </nav>
        <div class="who">
          <span class="avatar" aria-hidden="true">{{ initials }}</span>
          <span class="who-name">{{ session.user.display_name }}</span>
          <button type="button" @click="logout">Se déconnecter</button>
        </div>
      </aside>
    </template>

    <main id="contenu" :key="route.path" tabindex="-1">
      <slot />
    </main>
  </div>
</template>
