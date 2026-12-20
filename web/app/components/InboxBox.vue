<script setup lang="ts">
defineProps<{ inbox: { mine: any[]; waiting: any[]; notice?: string } | null }>()
</script>

<template>
  <div v-if="inbox" class="inbox" data-testid="inbox">
    <p v-if="inbox.notice" class="small muted inbox-notice">{{ inbox.notice }}</p>
    <div class="inbox-cols">
    <section aria-labelledby="inbox-mine-title" data-testid="inbox-mine" class="inbox-col">
      <div class="inbox-head">
        <h2 id="inbox-mine-title">À moi d'agir</h2>
        <span class="count" :class="{ hot: inbox.mine.length }">{{ inbox.mine.length }}</span>
      </div>
      <ul v-if="inbox.mine.length" class="inbox-list">
        <li v-for="item in inbox.mine" :key="item.change_id" class="inbox-item" data-testid="inbox-mine-item">
          <div class="field-head">
            <NuxtLink :to="`/demandes/${item.change_id}`" data-testid="inbox-open">
              <span class="mono ref">{{ item.ref }}</span> {{ item.title }}
            </NuxtLink>
            <span v-if="item.kind_label" class="small muted kind" data-testid="inbox-kind">{{ item.kind_label }}</span>
            <StatePill :state="item.state" :label="item.state_label" />
          </div>
          <p class="small" data-testid="inbox-blocker">{{ item.blocker }}</p>
          <p class="small muted">
            Qui peut agir : {{ item.who_can_act.join(', ') || '—' }}
          </p>
          <p v-if="item.next_action" class="small">
            Action suivante :
            <NuxtLink
              class="button primary"
              :to="`/demandes/${item.change_id}`"
              data-testid="inbox-next-action"
            >
              {{ item.next_action.label }}
            </NuxtLink>
          </p>
        </li>
      </ul>
      <p v-else class="empty small" data-testid="inbox-mine-empty">Rien pour vous pour le moment.</p>
    </section>

    <section aria-labelledby="inbox-waiting-title" data-testid="inbox-waiting" class="inbox-col">
      <div class="inbox-head">
        <h2 id="inbox-waiting-title">En attente d'une autre personne</h2>
        <span class="count">{{ inbox.waiting.length }}</span>
      </div>
      <ul v-if="inbox.waiting.length" class="inbox-list">
        <li v-for="item in inbox.waiting" :key="item.change_id" class="inbox-item" data-testid="inbox-waiting-item">
          <div class="field-head">
            <NuxtLink :to="`/demandes/${item.change_id}`" data-testid="inbox-waiting-open">
              <span class="mono ref">{{ item.ref }}</span> {{ item.title }}
            </NuxtLink>
            <span v-if="item.kind_label" class="small muted kind" data-testid="inbox-kind">{{ item.kind_label }}</span>
            <StatePill :state="item.state" :label="item.state_label" />
          </div>
          <p class="small" data-testid="inbox-waiting-blocker">{{ item.blocker }}</p>
          <p class="small muted">
            Qui peut agir : {{ item.who_can_act.join(', ') || '—' }}
          </p>
        </li>
      </ul>
      <p v-else class="empty small" data-testid="inbox-waiting-empty">Aucune attente visible.</p>
    </section>
    </div>
  </div>
</template>

<style scoped>
.inbox-item .field-head a { flex: 1; min-width: 0; }
.inbox-item .kind { white-space: nowrap; }
.inbox-notice { margin: 0 0 0.75rem; }
.inbox-cols { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); gap: 1rem; }
@media (max-width: 900px) { .inbox-cols { grid-template-columns: minmax(0, 1fr); } }
.inbox-col { background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius-lg); padding: 1.1rem 1.25rem; }
.inbox-head { display: flex; align-items: center; justify-content: space-between; gap: 0.75rem; margin-bottom: 0.5rem; }
.inbox-head h2 { margin: 0; font-size: 0.8rem; }
.count { min-width: 1.6rem; height: 1.6rem; padding: 0 0.45rem; border-radius: 999px; display: inline-flex; align-items: center; justify-content: center; font-size: 0.64rem; font-weight: 600; background: var(--surface-3); color: var(--muted); font-variant-numeric: tabular-nums; }
.count.hot { background: var(--primary); color: #fff; }
.inbox-list { list-style: none; padding: 0; margin: 0; }
.inbox-item { padding: 0.75rem 0; border-top: 1px solid var(--border); }
.inbox-item:first-child { border-top: none; }
.inbox-item p { margin: 0.3rem 0 0; }
.inbox-item a:not(.button) { color: var(--text); text-decoration: none; font-weight: 500; }
.inbox-item a:not(.button):hover { color: var(--primary-text); }
.ref { color: var(--faint); font-weight: 400; margin-right: 0.3rem; }
.empty { padding: 0.25rem 0 0; margin: 0; }
</style>
