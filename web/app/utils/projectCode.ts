// Code court proposé d'après le nom du projet : 2 à 6 lettres minuscules sans accent ni chiffre (même règle que le
// serveur, qui revalide). Les mots génériques ne comptent pas : « Projet EASM - iBanFirst » donne « easmib ».
const GENERIC = new Set(['projet', 'project', 'de', 'du', 'des', 'la', 'le', 'les', 'et', 'the', 'of', 'and', 'd', 'l'])

export function suggestProjectCode(name: string): string {
  const words = name
    .normalize('NFKD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase()
    .split(/[^a-z0-9]+/)
    .filter(Boolean)
  const kept = words.filter(w => !GENERIC.has(w))
  const letters = (kept.length ? kept : words).join('').replace(/[^a-z]/g, '').slice(0, 6)
  return letters.length >= 2 ? letters : ''
}
