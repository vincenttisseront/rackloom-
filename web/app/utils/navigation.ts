// Architecture de l'information de la WebUI : une seule source pour la barre latérale, le hub
// /admin, le fil d'Ariane et le parcours « Premiers pas ». Masquer une entrée n'est pas un
// contrôle : chaque page revérifie les droits côté serveur.
import type { SessionInfo } from '~/composables/useApi'

export interface NavItem {
  to: string
  label: string
  blurb: string
  icon?: string
  /** Préfixe de route qui garde l'entrée active (pages de détail). */
  match?: string
}

export interface NavGroup {
  id: string
  title: string
  items: NavItem[]
}

export interface Capabilities {
  admin: boolean
  publisher: boolean
  author: boolean
  auditor: boolean
  /** Auditeur de toute la plateforme (l'auditeur d'un projet ne lit que le journal de son projet). */
  globalAuditor: boolean
  connectors: boolean
}

export function capabilities(session: SessionInfo | null): Capabilities {
  const admin = hasRole(session, 'platform_admin')
  return {
    admin,
    publisher: hasRole(session, 'template_publisher'),
    author: hasRole(session, 'template_author'),
    auditor: hasRole(session, 'auditor'),
    globalAuditor: !!session?.roles.some(r => r.role === 'auditor' && r.project_id === null),
    connectors: admin || hasRole(session, 'connector_admin') || hasRole(session, 'project_admin'),
  }
}

export function navGroups(c: Capabilities): NavGroup[] {
  const groups: NavGroup[] = []

  const work: NavItem[] = [
    { to: '/', label: 'Accueil', icon: 'home', blurb: 'Vos actions en attente, vos projets et la santé de la plateforme.' },
    { to: '/deployer', label: 'Déployer une application', icon: 'deploy', blurb: 'Une phrase pour déployer une application sur une VM existante : prérequis, plan, une seule approbation.' },
    { to: '/tableau-de-bord', label: 'Tableau de bord', icon: 'chart', blurb: 'Santé de vos projets : demandes par étape, services, écarts, mises à jour, gels, délai médian.' },
    { to: '/delais', label: 'Délais', icon: 'clock', blurb: 'Délai de bout en bout des demandes abouties, étape par étape.' },
    { to: '/capacite', label: 'Capacité et coût', icon: 'gauge', blurb: 'Allocation, demandes en attente, coût déclaré et marge de la plateforme.' },
    { to: '/dependances', label: 'Dépendances', icon: 'deps', blurb: 'Ce qui dépend de quoi : réseaux, datastores, templates, certificats.' },
  ]
  groups.push({ id: 'travail', title: '', items: work })

  const catalog: NavItem[] = []
  if (c.author || c.publisher || c.admin) {
    catalog.push({ to: '/atelier', match: '/atelier', label: 'Atelier de templates', icon: 'atelier', blurb: 'Concevoir un template à partir d’une base publiée, le tester, le proposer.' })
  }
  if (c.publisher) {
    catalog.push(
      { to: '/admin/templates', label: 'Templates publiés', icon: 'layers', blurb: 'Versions publiées, contrats et impact avant publication.' },
      { to: '/admin/images', label: 'Fabrique d’images', icon: 'image', blurb: 'Provenance, tests, promotion et dépréciation des images.' },
    )
  }
  if (c.author || c.publisher || c.admin) {
    catalog.push({ to: '/admin/suites', label: 'Suites de questions', icon: 'spark', blurb: 'Questions et accompagnements versionnés du cadrage et des demandes.' })
  }
  // L'auditeur sans rôle d'auteur la retrouve à côté du journal d'audit (premier groupe ouvert pour lui).
  const aiQuality: NavItem = { to: '/admin/qualite-ia', label: 'Qualité de l’IA', icon: 'spark', blurb: 'Refus du serveur, suggestions retenues ou écartées par étape, banc d’évaluation. Comptes seulement.' }
  if (c.author || c.admin) catalog.push(aiQuality)
  if (c.author || c.admin) {
    catalog.push({ to: '/admin/import-awx', label: 'Import de rôles AWX', icon: 'puzzle', blurb: 'Analyser un rôle Ansible existant et le transformer en composant Rackloom à publier.' })
  }
  if (catalog.length) groups.push({ id: 'catalogue', title: 'Catalogue', items: catalog })

  const config: NavItem[] = []
  if (c.admin) config.push({ to: '/admin/premiers-pas', label: 'Premiers pas', icon: 'flag', blurb: 'Les étapes pour rendre l’appliance utilisable, dans l’ordre.' })
  if (c.admin) config.push({ to: '/admin/projets', label: 'Projets', icon: 'folder', blurb: 'Créer un projet et ses environnements, désigner le référent ; chaque modification est une version motivée.' })
  if (c.connectors) config.push({ to: '/admin/vcenter', label: 'vCenter', icon: 'server', blurb: 'Adresse, compte de service, autorité de certification, test et collecte d’inventaire.' })
  if (c.admin) config.push({ to: '/admin/inventaire', label: 'Inventaire', icon: 'grid', blurb: 'Ce que le vCenter contient : capacité des clusters, stockage, réseaux et machines, avec recherche et filtres.' })
  if (c.admin) config.push({ to: '/admin/decouverte', label: 'Découverte des conteneurs', icon: 'radar', blurb: 'Compte SSH en lecture seule sur les Linux, clés d’hôte, test de connexion : conteneurs Docker et pods Kubernetes lus automatiquement.' })
  if (c.admin) config.push({ to: '/admin/assistant', label: 'Assistant IA', icon: 'spark', blurb: 'Serveur Ollama (local ou externe), modèle, test et activation.' })
  if (c.admin) config.push({ to: '/admin/environnements', label: 'Environnements', icon: 'stack', blurb: 'Politiques et gel d’urgence par environnement.' })
  if (c.admin) config.push({ to: '/admin/exposition', label: 'Conteneurs et exposition', icon: 'globe', blurb: 'Profils d’exposition, registres d’images approuvés, autorisation Internet, accès Linux « Administration » et porte de qualité par environnement.' })
  if (c.admin) config.push({ to: '/admin/ci', label: 'Intégration continue', icon: 'plug', blurb: 'Émetteurs OIDC des CI (sans secret long), sources d’analyse des images (Scanoria), organisations GitHub et gabarits de dépôt.' })
  if (c.admin) config.push({ to: '/admin/notifications', label: 'Notifications', icon: 'bell', blurb: 'Canaux Teams, Slack et e-mail : destination scellée, essai, envois des 7 derniers jours.' })
  if (c.connectors) config.push({ to: '/admin/connecteurs', label: 'Autres connecteurs', icon: 'plug', blurb: 'Matrice de capacités, Rudder, banc d’évaluation de l’assistant.' })
  if (config.length) groups.push({ id: 'configuration', title: 'Configuration', items: config })

  const access: NavItem[] = []
  if (c.admin) {
    access.push(
      { to: '/admin/utilisateurs', label: 'Utilisateurs et rôles', icon: 'users', blurb: 'Créer des comptes locaux et attribuer les rôles par projet.' },
      { to: '/admin/source-utilisateurs', label: 'Source des utilisateurs', icon: 'users', blurb: 'Comptes créés par le SSO ou importés d’un annuaire LDAPS, groupes → rôles.' },
      { to: '/admin/sso', label: 'SSO OIDC', icon: 'key', blurb: 'Connexion par le fournisseur d’identité de l’entreprise.' },
      { to: '/admin/identites', label: 'Identités et audit', icon: 'id', blurb: 'SCIM, revue d’accès, copie d’audit, alertes certificats TLS.' },
      { to: '/admin/gouvernance', label: 'Gouvernance', icon: 'scale', blurb: 'Bundle de politiques, exceptions, droits temporaires, accès d’urgence.' },
    )
  }
  if (c.auditor || c.admin) access.push({ to: '/audit', label: 'Journal d’audit', icon: 'audit', blurb: 'Qui a fait quoi, quand, sur quel projet et quelle demande ; filtrable, en ajout seul.' })
  if (c.globalAuditor && !c.author && !c.admin) access.push(aiQuality)
  if (c.admin || c.globalAuditor) access.push({ to: '/admin/secrets', label: 'Secrets', icon: 'key', blurb: 'Âge et échéance des identifiants des connecteurs, renouvellement guidé avec retour possible.' })
  if (access.length) groups.push({ id: 'acces', title: 'Accès et sécurité', items: access })

  if (c.admin) {
    groups.push({
      id: 'appliance',
      title: 'Appliance',
      items: [
        { to: '/admin/mise-a-jour', label: 'Mise à jour', icon: 'update', blurb: 'Version installée, release signée disponible, mise à jour et retour arrière.' },
        { to: '/admin/telemetry', label: 'Agents de télémétrie', icon: 'pulse', blurb: 'Agents mTLS, quotas et rétention par projet.' },
        { to: '/admin/bundles', label: 'Bundles hors ligne', icon: 'box', blurb: 'Lots signés pour sites déconnectés : contenu, intégrité, import.' },
        { to: '/admin/adaptateurs', label: 'Adaptateurs', icon: 'puzzle', blurb: 'Soumission, approbation et installation d’adaptateurs avec provenance.' },
      ],
    })
  }
  return groups
}

/** Groupes affichés dans le hub /admin (tout sauf l'espace de travail). */
export function adminGroups(c: Capabilities): NavGroup[] {
  return navGroups(c).filter(g => g.id !== 'travail')
}

export function findNav(groups: NavGroup[], path: string): { group: NavGroup; item: NavItem } | null {
  for (const group of groups) {
    for (const item of group.items) {
      if (item.to === path || (item.match && path.startsWith(item.match))) return { group, item }
    }
  }
  return null
}
