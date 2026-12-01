# Étape 4 : ressources Azure pour la recherche

Commandes à lancer dans PowerShell, après `az login`. Elles créent :

- un groupe de ressources `rg-docassist` (France Central) ;
- un service Azure AI Search au niveau gratuit ;
- un déploiement `text-embedding-3-small` sur le compte Foundry existant ;
- les rôles qui te permettent, depuis ton PC, d'utiliser ces services sans clé.

## 1. Variables

Adapte `$FOUNDRY` et `$FOUNDRY_RG` si ton compte Foundry a un autre nom ou un autre groupe.
Le nom du service Search doit être unique dans tout Azure (minuscules, chiffres, tirets).

```powershell
$RG = "rg-docassist"
$LOC = "francecentral"
$SEARCH = "srch-ragbe-may"
$FOUNDRY = "fdy-jobradar"
$FOUNDRY_RG = "rg-jobradar"
```

## 2. Groupe de ressources et service Search gratuit

```powershell
az group create -n $RG -l $LOC
az search service create -n $SEARCH -g $RG -l $LOC --sku free `
  --auth-options aadOrApiKey --aad-auth-failure-mode http401WithBearerChallenge
```

`--auth-options aadOrApiKey` active l'accès par rôles Azure (Entra ID) en plus des clés.
On n'utilisera jamais les clés. Un seul service gratuit est permis par abonnement.

## 3. Modèle d'embeddings sur Foundry

```powershell
az cognitiveservices account deployment create -g $FOUNDRY_RG -n $FOUNDRY `
  --deployment-name text-embedding-3-small --model-name text-embedding-3-small `
  --model-version 1 --model-format OpenAI --sku-name Standard --sku-capacity 50
```

Si Azure répond que `Standard` n'est pas disponible dans la région, relance avec
`--sku-name GlobalStandard` (c'est le cas en France Central). La capacité 50 correspond à 50 000 jetons par minute, largement assez.

## 4. Rôles pour ton compte

```powershell
$ME = az ad signed-in-user show --query id -o tsv
$SEARCH_ID = az search service show -n $SEARCH -g $RG --query id -o tsv
$FOUNDRY_ID = az cognitiveservices account show -n $FOUNDRY -g $FOUNDRY_RG --query id -o tsv

az role assignment create --assignee $ME --role "Search Service Contributor" --scope $SEARCH_ID
az role assignment create --assignee $ME --role "Search Index Data Contributor" --scope $SEARCH_ID
az role assignment create --assignee $ME --role "Cognitive Services OpenAI User" --scope $FOUNDRY_ID
az role assignment create --assignee $ME --role "Cognitive Services User" --scope $FOUNDRY_ID
```

- Search Service Contributor : créer et modifier la structure de l'index ;
- Search Index Data Contributor : envoyer des documents et chercher dedans ;
- Cognitive Services OpenAI User et Cognitive Services User : appeler les modèles de Foundry.
  Les deux sont nécessaires sur le compte Foundry, sinon on obtient une erreur 401.

Les rôles peuvent mettre quelques minutes à s'appliquer. Une erreur 403 juste après est normale.

## 5. Fichier .env

```powershell
az cognitiveservices account show -n $FOUNDRY -g $FOUNDRY_RG --query properties.endpoint -o tsv
```

Copie `.env.example` en `.env`, puis mets cette adresse dans `AZURE_OPENAI_ENDPOINT`
et `https://<nom-du-service>.search.windows.net` dans `SEARCH_ENDPOINT`.

## 6. Indexer et tester

```powershell
python scripts/build_index.py
python scripts/search.py "Combien de cotisations sociales dois-je payer ?"
```
