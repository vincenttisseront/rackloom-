<script setup lang="ts">
// Hub Administration : mêmes groupes que la barre latérale (utils/navigation.ts), avec une phrase par
// écran. Les sous-pages restent les routes canoniques.
const session = useSession()
const caps = computed(() => capabilities(session.value))
const groups = computed(() => adminGroups(caps.value))
</script>

<template>
  <div class="page">
    <h1>Administration</h1>
    <p class="lead">
      Tous les écrans de configuration, regroupés comme dans le menu. Les droits sont vérifiés à chaque
      appel API ; masquer un lien n’est pas un contrôle.
    </p>

    <SetupChecklist v-if="caps.admin" compact />

    <p v-if="!groups.length" class="empty" data-testid="admin-empty" role="status">
      Aucun écran d’administration n’est disponible pour votre rôle.
    </p>
    <div v-else data-testid="admin-hub">
      <section v-for="g in groups" :id="g.id" :key="g.id" class="hub-group" :aria-labelledby="`hub-${g.id}`">
        <h2 :id="`hub-${g.id}`">{{ g.title }}</h2>
        <ul class="hub">
          <li v-for="item in g.items" :key="item.to">
            <NuxtLink :to="item.to" :data-testid="`admin-link-${item.to.split('/').pop()}`">
              <span class="title">{{ item.label }}</span>
              <span class="blurb">{{ item.blurb }}</span>
            </NuxtLink>
          </li>
        </ul>
      </section>
    </div>
  </div>
</template>

<style scoped>
.lead { color: var(--muted); margin-bottom: 1.75rem; }
.empty { color: var(--muted); }
.hub-group { margin-top: 2rem; scroll-margin-top: 1.5rem; }
.hub-group h2 { font-size: 0.95rem; color: var(--muted); font-weight: 500; }
.hub { list-style: none; padding: 0; margin: 0; display: grid; grid-template-columns: repeat(auto-fill, minmax(17rem, 1fr)); gap: 0.75rem; }
.hub a {
  display: block; height: 100%; padding: 1rem 1.15rem; background: var(--surface);
  border: 1px solid var(--border); border-radius: var(--radius-lg); text-decoration: none; color: inherit;
  transition: border-color 120ms ease, background-color 120ms ease;
}
.hub a:hover { border-color: var(--border-strong); background: var(--surface-2); color: inherit; }
.title { display: block; font-weight: 600; letter-spacing: -0.01em; }
.blurb { display: block; margin-top: 0.3rem; color: var(--muted); font-size: 0.875rem; line-height: 1.5; }
</style>
