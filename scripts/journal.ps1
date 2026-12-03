# Affiche les questions posées sur la démo et les votes 👍/👎 (journaux Log Analytics).
# Usage :  .\scripts\journal.ps1            (7 derniers jours)
#          .\scripts\journal.ps1 -Jours 30
param([int]$Jours = 7)

# Dans un pipe, az (Python) écrit avec l'encodage Windows : on lui impose l'UTF-8 et on lit en UTF-8,
# sinon les accents des questions s'affichent en « � ».
$env:PYTHONIOENCODING = "utf-8"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

# Espace Log Analytics de l'environnement cae-jobradar (customerId, pas un secret).
$WS = az containerapp env list -g rg-jobradar --query "[0].properties.appLogsConfiguration.logAnalyticsConfiguration.customerId" -o tsv

# Les lignes écrites par l'appli commencent par "F " puis le JSON : on coupe avant la première accolade.
# Requête sur une seule ligne : az est un fichier .cmd, qui coupe un argument au premier retour à la ligne.
$Q = "ContainerAppConsoleLogs_CL " +
     "| where ContainerAppName_s == 'ca-ragbe' and Log_s has 'event' " +
     "| extend e = parse_json(substring(Log_s, indexof(Log_s, '{'))) " +
     "| where tostring(e.event) in ('ask', 'feedback') " +
     "| extend heure = format_datetime(datetime_utc_to_local(TimeGenerated, 'Europe/Brussels'), 'yyyy-MM-dd HH:mm') " +
     "| project heure, id = tostring(e.id), event = tostring(e.event), vote = tostring(e.vote), refus = tostring(e.refused), question = tostring(e.question) " +
     "| order by heure desc"

# Out-String puis parenthèses : Windows PowerShell 5 rend sinon le tableau JSON comme un seul objet (lignes vides).
$json = az monitor log-analytics query -w $WS --analytics-query $Q -t "P$($Jours)D" -o json | Out-String
$lignes = @($json | ConvertFrom-Json) | ForEach-Object { $_ }
$lignes | Select-Object heure, event, vote, refus, question | Format-Table -Wrap -AutoSize
"$(@($lignes).Count) ligne(s) sur $Jours jour(s)."
