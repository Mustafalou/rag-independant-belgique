# Étape 9 : mise en ligne sur Azure

Commandes à lancer dans PowerShell, après `az login`. À la fin, tu auras :

- l'image Docker de la démo publiée sur `ghcr.io` par GitHub Actions ;
- une Container App `ca-ragbe` dans `rg-docassist`, qui tourne dans **l'environnement
  Container Apps de Job Radar** (l'abonnement n'en autorise qu'un) ;
- une identité managée pour l'app : aucune clé, aucun mot de passe ;
- un déploiement automatique à chaque push sur `main` ;
- une alerte de budget ;
- l'adresse `https://demo-ia.mynextgen.be`.

## 1. Variables

```powershell
$RG = "rg-docassist"
$APP = "ca-ragbe"
$SEARCH = "srch-ragbe-may"
$FOUNDRY = "fdy-jobradar"
$JR_RG = "rg-jobradar"
$GH_REPO = "Mustafalou/rag-independant-belgique"
$IMAGE = "ghcr.io/mustafalou/rag-independant-belgique:latest"   # tout en minuscules

# L'environnement de Job Radar (on le retrouve par son groupe)
$ENV_ID = az containerapp env list -g $JR_RG --query "[0].id" -o tsv
$ENV_ID
```

## 2. Première image (GitHub)

1. Commit et push : le workflow **CI** lance les tests puis construit l'image (2 à 3 minutes).
   Le job `deploy` est ignoré pour l'instant, c'est normal.
2. Rends l'image publique : sur GitHub, ton profil > **Packages** > `rag-independant-belgique` >
   **Package settings** > **Change visibility** > **Public**.
   Sans ça, Azure ne peut pas télécharger l'image. Le code est déjà public, l'image ne contient
   aucun secret.

## 3. Créer l'app dans l'environnement de Job Radar

```powershell
az extension add --name containerapp --upgrade --only-show-errors

az containerapp create -n $APP -g $RG --environment $ENV_ID --image $IMAGE `
  --ingress external --target-port 8000 `
  --min-replicas 0 --max-replicas 1 --cpu 0.25 --memory 0.5Gi `
  --system-assigned `
  --env-vars APP_ENV=prod `
    AZURE_OPENAI_ENDPOINT=https://fdy-jobradar.cognitiveservices.azure.com/ `
    SEARCH_ENDPOINT=https://srch-ragbe-may.search.windows.net
```

- `--environment $ENV_ID` : l'app est rangée dans `rg-docassist` (coûts séparés), mais tourne
  dans l'environnement de Job Radar. Les deux apps restent indépendantes.
- `--min-replicas 0` : sans visiteur, l'app s'éteint et ne coûte presque rien. Le premier
  visiteur attend quelques secondes.
- `--max-replicas 1` : obligatoire, car les compteurs de limite sont en mémoire.
- `--system-assigned` : Azure crée une identité pour l'app. On lui donne des droits juste après.

## 4. Droits de l'app (identité managée)

```powershell
$APP_PID = az containerapp show -n $APP -g $RG --query identity.principalId -o tsv
$SEARCH_ID = az search service show -n $SEARCH -g $RG --query id -o tsv
$FOUNDRY_ID = az cognitiveservices account show -n $FOUNDRY -g $JR_RG --query id -o tsv

az role assignment create --assignee-object-id $APP_PID --assignee-principal-type ServicePrincipal `
  --role "Search Index Data Reader" --scope $SEARCH_ID
az role assignment create --assignee-object-id $APP_PID --assignee-principal-type ServicePrincipal `
  --role "Cognitive Services OpenAI User" --scope $FOUNDRY_ID
az role assignment create --assignee-object-id $APP_PID --assignee-principal-type ServicePrincipal `
  --role "Cognitive Services User" --scope $FOUNDRY_ID
```

L'app peut seulement **lire** l'index (Reader, pas Contributor) et appeler les modèles.
C'est le principe du moindre privilège : même piratée, elle ne pourrait pas modifier l'index.

Attends 2 à 5 minutes que les droits se propagent, puis redémarre l'app :

```powershell
$REV = az containerapp revision list -n $APP -g $RG --query "[0].name" -o tsv
az containerapp revision restart -n $APP -g $RG --revision $REV
$FQDN = az containerapp show -n $APP -g $RG --query properties.configuration.ingress.fqdn -o tsv
"https://$FQDN"
```

Ouvre l'adresse affichée et pose une question.

## 5. Déploiement automatique depuis GitHub (OIDC)

GitHub se connecte à Azure **sans mot de passe** : Azure fait confiance aux jetons signés par
GitHub, mais seulement pour ce dépôt et la branche `main`.

```powershell
$SUB_ID = az account show --query id -o tsv
$TENANT_ID = az account show --query tenantId -o tsv
$CLIENT_ID = az ad app create --display-name gh-ragbe-deploy --query appId -o tsv
az ad sp create --id $CLIENT_ID
az role assignment create --assignee $CLIENT_ID --role Contributor `
  --scope (az group show -n $RG --query id -o tsv)

# Ton compte GitHub utilise le format avec identifiants (vu pour Job Radar)
$REPO_ID = (Invoke-RestMethod https://api.github.com/repos/$GH_REPO).id
$OWNER_ID = (Invoke-RestMethod https://api.github.com/repos/$GH_REPO).owner.id
$SUBJECT = "repo:Mustafalou@$OWNER_ID/rag-independant-belgique@${REPO_ID}:ref:refs/heads/main"
(Get-Content deploy/github-oidc.json) -replace "__SUBJECT__", $SUBJECT | Set-Content $env:TEMP\oidc.json
az ad app federated-credential create --id $CLIENT_ID --parameters "@$env:TEMP\oidc.json"

"AZURE_CLIENT_ID=$CLIENT_ID"; "AZURE_TENANT_ID=$TENANT_ID"; "AZURE_SUBSCRIPTION_ID=$SUB_ID"
```

Le groupe `rg-jobradar` n'est pas touché : GitHub n'a des droits que sur `rg-docassist`.

Sur GitHub : **Settings > Secrets and variables > Actions**.

| Onglet | Nom | Valeur |
| --- | --- | --- |
| Secrets | `AZURE_CLIENT_ID` | affiché ci-dessus |
| Secrets | `AZURE_TENANT_ID` | affiché ci-dessus |
| Secrets | `AZURE_SUBSCRIPTION_ID` | affiché ci-dessus |
| Variables | `AZURE_RESOURCE_GROUP` | `rg-docassist` |
| Variables | `AZURE_APP` | `ca-ragbe` |

Relance le workflow (**Actions > CI > Run workflow**) : le job `deploy` doit passer au vert.

## 6. Alerte de budget

Portail Azure > **Gestion des coûts > Budgets > Ajouter** :
- Étendue : groupe de ressources `rg-docassist`
- Montant : 10 € par mois
- Alertes : 50 % et 100 % du réel, 100 % de la prévision, vers ton adresse email

Les appels aux modèles sont facturés sur `fdy-jobradar` (dans `rg-jobradar`). Le budget de
5 € de Job Radar les voit donc aussi : garde les deux.

## 7. Sous-domaine demo-ia.mynextgen.be

```powershell
$VERIF = az containerapp show -n $APP -g $RG --query properties.customDomainVerificationId -o tsv
$FQDN; $VERIF
```

Chez PlanetHoster (zone DNS de `mynextgen.be`), ajoute deux enregistrements :

| Type | Nom | Valeur |
| --- | --- | --- |
| CNAME | `demo-ia` | la valeur de `$FQDN` |
| TXT | `asuid.demo-ia` | la valeur de `$VERIF` |

Le TXT prouve à Azure que le domaine est à toi. Attends quelques minutes
(`nslookup demo-ia.mynextgen.be` doit répondre), puis :

```powershell
az containerapp hostname add -n $APP -g $RG --hostname demo-ia.mynextgen.be
az containerapp hostname bind -n $APP -g $RG --hostname demo-ia.mynextgen.be `
  --environment $ENV_ID --validation-method CNAME
```

Azure crée un certificat HTTPS gratuit et le renouvelle seul. Cela peut prendre jusqu'à 20 minutes.

## 8. Problèmes fréquents

| Symptôme | Cause probable | Solution |
| --- | --- | --- |
| L'app ne démarre pas, erreur de téléchargement d'image | image ghcr privée | étape 2, point 2 |
| La page s'affiche mais « service momentanément indisponible » | droits pas encore propagés, ou rôle manquant | attendre, vérifier les 3 rôles de l'étape 4, redémarrer la révision |
| Journaux : `401` sur les embeddings | rôle sur le mauvais niveau | les rôles Cognitive Services vont sur le **compte** `fdy-jobradar` |
| GitHub : `AADSTS700213 No matching federated identity record` | le subject ne correspond pas | copier le subject exact affiché dans l'erreur dans l'identité fédérée (Entra ID > Inscriptions d'applications > `gh-ragbe-deploy` > Certificats et secrets) |
| `hostname bind` échoue | DNS pas encore propagé | attendre, vérifier avec `nslookup` |

Voir les journaux de l'app :

```powershell
az containerapp logs show -n $APP -g $RG --tail 50
```

## 9. Lire les questions des visiteurs

L'app écrit une ligne JSON par question (question, réponse, refus, sources, durée), sans
adresse IP. Container Apps les envoie dans l'espace Log Analytics de l'environnement.

Le plus simple, depuis la racine du dépôt :

```powershell
.\scripts\journal.ps1            # 7 derniers jours, heure de Bruxelles
.\scripts\journal.ps1 -Jours 30
```

Trois pièges rencontrés le 03/12 :
- Chaque ligne de journal commence par `F ` avant le JSON : un filtre `startswith "{"` ne trouve rien.
  On coupe avant la première accolade avec `substring(Log_s, indexof(Log_s, '{'))`.
- Les journaux sont dans la table `ContainerAppConsoleLogs_CL` de l'espace Log Analytics de
  `cae-jobradar`. Interrogés depuis la page de l'appli ou du groupe de ressources, ils n'apparaissent pas :
  il faut interroger l'espace lui-même (`az monitor log-analytics query -w <customerId>`).
- Sous Windows, `az` est un fichier .cmd qui coupe un argument au premier retour à la ligne :
  la requête KQL doit tenir sur une seule ligne.

La requête utilisée par le script, à coller aussi dans l'espace Log Analytics > **Journaux** (mode KQL) :

```kusto
ContainerAppConsoleLogs_CL
| where ContainerAppName_s == 'ca-ragbe' and Log_s has 'event'
| extend e = parse_json(substring(Log_s, indexof(Log_s, '{')))
| where tostring(e.event) in ('ask', 'feedback')
| extend heure = datetime_utc_to_local(TimeGenerated, 'Europe/Brussels')
| project heure, id = tostring(e.id), event = tostring(e.event), vote = tostring(e.vote),
          refus = tostring(e.refused), question = tostring(e.question)
| order by heure desc
```

Les votes 👍 / 👎 avec la question et la réponse correspondantes (jointure sur `id`) :

```kusto
let logs = ContainerAppConsoleLogs_CL
| where ContainerAppName_s == 'ca-ragbe' and Log_s has 'event'
| extend e = parse_json(substring(Log_s, indexof(Log_s, '{')));
logs | where e.event == 'feedback' | project TimeGenerated, id = tostring(e.id), vote = tostring(e.vote)
| join kind=leftouter (logs | where e.event == 'ask'
    | project id = tostring(e.id), question = tostring(e.question), reponse = tostring(e.answer)) on id
| project TimeGenerated, vote, question, reponse
| order by TimeGenerated desc
```

Les questions refusées à tort, et les réponses notées 👎, sont les plus utiles : elles montrent un sujet manquant
dans les documents ou une recherche à améliorer. Ajoute-les à `eval/questions.yaml`.

Vérifier la durée de conservation (30 jours annoncés sur la page) :

```powershell
az monitor log-analytics workspace list -g $JR_RG --query "[].{nom:name, jours:retentionInDays}" -o table
```
