// Préremplissage d'un assistant depuis un autre écran (lecture du dépôt, dossier de dépôts, plan d'assemblage).
// Une suggestion n'est qu'un point de départ : l'assistant revalide tout et montre l'instantané.
type Prefill = { from?: string; values: any }
export type PrefillKind = 'app' | 'fiche' | 'ci' | 'demande' | 'access' | 'repos' | 'assembly'

// La mise en page recrée la page au changement de chemin : la valeur prise reste lisible
// quelques secondes pour l'instance réellement affichée, puis disparaît.
const taken = new Map<string, { value: Prefill; at: number }>()

function key(kind: string, project: string): string {
  return `rackloom:prefill:${kind}:${project}`
}

export function putPrefill(kind: PrefillKind, project: string, value: Prefill): void {
  taken.delete(key(kind, project))
  sessionStorage.setItem(key(kind, project), JSON.stringify(value))
}

export function takePrefill(kind: PrefillKind, project: string): Prefill | null {
  if (typeof sessionStorage === 'undefined') return null
  const k = key(kind, project)
  const recent = taken.get(k)
  if (recent && Date.now() - recent.at < 5000) return recent.value
  const raw = sessionStorage.getItem(k)
  if (!raw) return null
  sessionStorage.removeItem(k)
  try {
    const value = JSON.parse(raw) as Prefill
    taken.set(k, { value, at: Date.now() })
    return value
  } catch {
    return null
  }
}
