<script setup lang="ts">
// Hub Administration : /admin n'avait pas de page (404 Nuxt), alors que la section
// produit s'appelle « Administration ». Les sous-pages restent les routes canoniques.
const session = useSession()

const isAdmin = computed(() => hasRole(session.value, 'platform_admin'))
const isPublisher = computed(() => hasRole(session.value, 'template_publisher'))
const canConnectors = computed(() =>
  isAdmin.value
  || hasRole(session.value, 'connector_admin')
  || hasRole(session.value, 'project_admin'),
)

const links = computed(() => {
  const items: { to: string; title: string; blurb: string }[] = []
  if (isPublisher.value) {
    items.push(
      {
        to: '/admin/templates',
        title: 'Templates',
        blurb: 'Versions publiées, contrats et impact avant publication.',
      },
      {
        to: '/admin/images',
        title: 'Fabrique d’images',
        blurb: 'Pipeline de fabrication : provenance, tests, promotion et dépréciation.',
      },
    )
  }
  if (canConnectors.value) {
    items.push({
      to: '/admin/connecteurs',
      title: 'Connecteurs',
      blurb: 'Configuration, matrice de capacités, assistant (écriture seule des secrets).',
    })
  }
  if (isAdmin.value) {
    items.push(
      {
        to: '/admin/environnements',
        title: 'Environnements',
        blurb: 'Politiques et gel d’urgence par environnement.',
      },
      {
        to: '/admin/gouvernance',
        title: 'Gouvernance',
        blurb: 'Bundle de politiques, exceptions, droits temporaires, accès d’urgence.',
      },
      {
        to: '/admin/sso',
        title: 'SSO OIDC',
        blurb: 'Issuer, client PKCE, mapping groupes → rôles (Dex local ; IdP entreprise non vérifié).',
      },
      {
        to: '/admin/identites',
        title: 'Identités',
        blurb: 'SCIM, revue d’accès, copie d’audit, alertes certificats TLS.',
      },
      {
        to: '/admin/bundles',
        title: 'Bundles hors ligne',
        blurb: 'Lots signés pour sites déconnectés : contenu exact, intégrité, import sans Internet.',
      },
      {
        to: '/admin/telemetry',
        title: 'Télémétrie',
        blurb: 'Agents mTLS, quotas et rétention par projet (passerelle F23).',
      },
      {
        to: '/admin/adaptateurs',
        title: 'Adaptateurs',
        blurb: 'SDK F30 : soumission, approbation et installation avec contrôle de provenance.',
      },
      {
        to: '/admin/mise-a-jour',
        title: 'Mise à jour de l’appliance',
        blurb: 'Version installée, release signée disponible, mise à jour et retour arrière.',
      },
    )
  }
  return items
})
</script>

<template>
  <div class="page">
    <h1>Administration</h1>
    <p class="lead">
      Section réservée aux rôles habilités. Les droits sont vérifiés à chaque appel API ;
      masquer un lien n’est pas un contrôle.
    </p>
    <p v-if="!links.length" class="empty" data-testid="admin-empty" role="status">
      Aucun écran d’administration n’est disponible pour votre rôle.
    </p>
    <ul v-else class="hub" data-testid="admin-hub">
      <li v-for="item in links" :key="item.to">
        <NuxtLink :to="item.to" :data-testid="`admin-link-${item.to.split('/').pop()}`">
          <span class="title">{{ item.title }}</span>
          <span class="blurb">{{ item.blurb }}</span>
        </NuxtLink>
      </li>
    </ul>
  </div>
</template>

<style scoped>
.lead { color: var(--muted); margin-bottom: 2rem; }
.empty { color: var(--muted); }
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
