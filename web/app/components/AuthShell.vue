<script setup lang="ts">
// Cadre commun des pages anonymes (connexion, amorçage) : panneau de marque à gauche, formulaire à droite.
// Sur mobile, le panneau se réduit au logo. Aucun h1 ici : la page pose le sien.
</script>

<template>
  <div class="auth">
    <section class="auth-brand" aria-label="Rackloom">
      <img src="/rackloom-logo-dark.svg" alt="Rackloom" width="203" height="48" class="auth-logo">
      <div class="auth-pitch">
        <p class="auth-tagline">Votre infrastructure vSphere, demandée par le besoin.</p>
        <p class="auth-sub">Vous décrivez le résultat, Rackloom choisit la technique.</p>
        <ul class="auth-points">
          <li>
            <span class="auth-dot" aria-hidden="true" />
            <span><strong>Demander</strong> un service sans écrire une ligne de technique</span>
          </li>
          <li>
            <span class="auth-dot" aria-hidden="true" />
            <span><strong>Approuver</strong> un plan figé, exécuté tel quel</span>
          </li>
          <li>
            <span class="auth-dot" aria-hidden="true" />
            <span><strong>Suivre</strong> l'état réel, chaque action journalisée</span>
          </li>
        </ul>
      </div>
      <svg class="auth-rack" viewBox="36 2 248 216" aria-hidden="true" focusable="false">
        <defs>
          <linearGradient id="auth-unit" x1="0" x2="1">
            <stop offset="0" stop-color="var(--surface-3)" />
            <stop offset="1" stop-color="var(--surface-2)" />
          </linearGradient>
        </defs>
        <rect x="40" y="6" width="240" height="208" rx="14" fill="var(--input-bg)" stroke="var(--border-strong)" />
        <g v-for="i in 6" :key="i" :transform="`translate(56 ${22 + (i - 1) * 31})`">
          <rect width="208" height="23" rx="5" fill="url(#auth-unit)" stroke="var(--border)" />
          <rect x="12" y="9" width="62" height="5" rx="2.5" fill="var(--primary-soft)" />
          <rect x="82" y="9" width="34" height="5" rx="2.5" fill="var(--border)" />
          <circle
            cx="186"
            cy="11.5"
            r="3"
            :fill="i === 3 ? 'var(--warn)' : 'var(--ok)'"
            :class="['auth-led', `d${i}`]"
          />
          <circle cx="174" cy="11.5" r="3" fill="var(--border-strong)" />
        </g>
      </svg>
      <p class="auth-foot small">Appliance sur site · aucune donnée envoyée hors de votre réseau</p>
    </section>

    <div class="auth-panel">
      <div class="auth-form">
        <img src="/rackloom-logo-dark.svg" alt="Rackloom" width="170" height="40" class="auth-logo-mobile">
        <slot />
      </div>
    </div>
  </div>
</template>

<style scoped>
.auth {
  display: grid;
  grid-template-columns: minmax(0, 1.05fr) minmax(0, 1fr);
  min-height: 100vh;
}
.auth-brand {
  position: relative;
  display: flex;
  flex-direction: column;
  gap: 2rem;
  padding: 2.5rem 3rem;
  border-right: 1px solid var(--border);
  background:
    radial-gradient(40rem 26rem at 0% 0%, var(--primary-soft), transparent 65%),
    radial-gradient(30rem 20rem at 100% 100%, var(--warn-soft), transparent 55%),
    var(--surface);
  overflow: hidden;
}
.auth-brand::before {
  content: "";
  position: absolute;
  inset: 0;
  background-image:
    linear-gradient(var(--border) 1px, transparent 1px),
    linear-gradient(90deg, var(--border) 1px, transparent 1px);
  opacity: 0.35;
  background-size: 32px 32px;
  mask-image: linear-gradient(180deg, black 0%, transparent 85%);
  pointer-events: none;
}
.auth-brand > * { position: relative; }
.auth-logo { width: 170px; height: auto; }
.auth-pitch { margin-top: auto; max-width: 30rem; }
.auth-tagline {
  font-size: 1.55rem;
  font-weight: 600;
  letter-spacing: -0.04em;
  line-height: 1.15;
  margin: 0 0 0.6rem;
  color: var(--text);
}
.auth-sub { color: var(--muted); font-size: 0.85rem; margin: 0 0 1.5rem; }
.auth-points { list-style: none; padding: 0; margin: 0; display: grid; gap: 0.7rem; }
.auth-points li { display: flex; gap: 0.65rem; align-items: baseline; color: var(--muted); }
.auth-points strong { color: var(--text); font-weight: 600; }
.auth-dot {
  flex: none;
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--primary-hover);
  box-shadow: 0 0 0 3px var(--primary-soft);
  transform: translateY(-1px);
}
.auth-rack { width: 100%; max-width: 17rem; height: auto; margin-bottom: auto; opacity: 0.9; }
.auth-led { animation: auth-blink 3.2s ease-in-out infinite; }
.auth-led.d2 { animation-delay: 0.6s; }
.auth-led.d4 { animation-delay: 1.4s; }
.auth-led.d5 { animation-delay: 2.1s; }
.auth-led.d6 { animation-delay: 0.9s; }
@keyframes auth-blink { 0%, 100% { opacity: 1; } 50% { opacity: 0.35; } }
@media (prefers-reduced-motion: reduce) { .auth-led { animation: none; } }
.auth-foot { color: var(--faint); margin: 0; }

.auth-panel { display: flex; align-items: center; justify-content: center; padding: 2.5rem 1.5rem; }
.auth-form { width: 100%; max-width: 23rem; }
.auth-logo-mobile { display: none; }

@media (max-width: 900px) {
  .auth { grid-template-columns: minmax(0, 1fr); }
  .auth-brand { display: none; }
  .auth-panel { align-items: flex-start; padding: 2rem 1.25rem 3rem; }
  .auth-logo-mobile { display: block; width: 150px; height: auto; margin: 0.5rem 0 2rem; }
}
</style>
