// Réauthentification forte (F12) pour les écritures sensibles : le serveur refuse avec
// reauth_required ou reauth_stale ; l'interface demande alors le mot de passe, obtient une
// preuve fraîche (POST /auth/reauth) et rejoue l'action une seule fois. Le serveur reste juge.
import { ApiError } from './useApi'

interface Pending {
  action: string
  retry: () => Promise<unknown>
  resolve: (value: unknown) => void
  reject: (reason: unknown) => void
}

const REAUTH_CODES = ['reauth_required', 'reauth_stale']

export class StepUpCancelled extends Error {
  constructor() {
    super('Réauthentification annulée : rien n’a été enregistré.')
  }
}

export function isReauth(e: unknown): boolean {
  return e instanceof ApiError && REAUTH_CODES.includes(e.code)
}

export function useStepUp() {
  const pending = useState<Pending | null>('step-up-pending', () => null)

  async function guarded<T>(action: string, fn: () => Promise<T>): Promise<T> {
    try {
      return await fn()
    } catch (e) {
      if (!isReauth(e)) throw e
      return new Promise<T>((resolve, reject) => {
        pending.value = { action, retry: fn, resolve: resolve as (v: unknown) => void, reject }
      })
    }
  }

  return { pending, guarded }
}
