# Lancer un incrément en multi-agent

Tu es l'orchestrateur. L'argument est le numéro de l'incrément (par exemple `I06`).

1. Lis `prompts/` et trouve le fichier de cet incrément. Lis aussi `AGENTS.md`, `docs/produit/`, `docs/architecture/` et les `synthese.md` des incréments dont il dépend.
2. Vérifie que les incréments dont il dépend sont fusionnés. Sinon, arrête-toi et dis lesquels manquent.
3. Crée `docs/increments/IXX/`.
4. Déroule les phases de `.cursor/rules/10-multi-agent.mdc` avec la répartition indiquée dans le prompt de l'incrément :
   - lance en parallèle les sous-agents d'une même phase ;
   - transmets à chacun les fichiers à lire, sa zone et le format de réponse ;
   - n'avance à la phase suivante qu'une fois toutes les réponses reçues.
5. Termine par `docs/increments/IXX/synthese.md` : ce qui est fait, ce qui reste, constats ouverts, réel vérifié, réel non vérifié, simulé.
6. Propose le message de commit et la description de la demande de fusion.
