# oski-ai-lab — module compagnon du livre « L'IA à l'intérieur, côté code »

Branche **`livre`** : le code du livre, construit chapitre par chapitre sur Odoo 20 Community. Un *tag* Git par
chapitre donne l'état exact du module à la fin de ce chapitre.

| Tag | Ce que le chapitre ajoute |
|---|---|
| `ch02` | le bac à sable « Demandes », le fournisseur d'IA (simulé, API compatible OpenAI) |
| `ch03` | le bouton « Rédiger avec l'IA » du compositeur de messages |
| `ch04` | le champ rempli par l'IA : consigne, bouton à côté du champ, action planifiée |
| `ch05` | l'action serveur « Remplir un champ avec l'IA », utilisable dans une règle d'automatisation |
| `ch06` | les outils de lecture (liste blanche, droits de l'utilisateur) et la boucle d'agent |
| `ch07` | l'assistant de la barre système, les modifications confirmées par l'utilisateur |
| `ch08` | le serveur MCP minimal `/ailab/mcp`, avec sa portée de clé d'API |
| `ch09` | le journal des appels, le plafond par utilisateur |
| `ch10` | ce fichier, l'intégration continue |

```bash
git clone -b livre https://github.com/stagenie/oski-ai-lab.git
cd oski-ai-lab
git checkout ch02    # l'état du module à la fin du chapitre 2
```

Le module `oski_ai_lab/` s'installe sur Odoo 20 Community (`-i oski_ai_lab --with-demo`). Licence : LGPL-3
(voir `LICENSE`). Rien n'y est repris du code d'Odoo Enterprise.

## Sans clé, sans réseau

Le fournisseur « Simulé » est livré actif : il répond par un texte fixe, calculé dans le serveur. Tous les tests
passent par lui ; aucun n'appelle un service extérieur. Pour un vrai modèle, créer un fournisseur de type
« API compatible OpenAI » : un modèle local servi par Ollama (`http://127.0.0.1:11434/v1`) suffit à tout le livre.

## Tests

```bash
odoo-bin -c <conf> -d <base> -i oski_ai_lab --with-demo --test-tags /oski_ai_lab --stop-after-init
```

Les tours pilotent un navigateur : il faut Chrome ou Chromium sur la machine. Chaque envoi sur `livre` et chaque
tag `ch*` lancent `.github/workflows/tests.yml`, qui installe Odoo 20, le module et sa démonstration, joue la suite
et refuse un journal où figure une ligne `ERROR`.
