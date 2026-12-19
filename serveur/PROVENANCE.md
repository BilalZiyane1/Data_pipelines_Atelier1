# Provenance des données d'exemple

Le serveur local (`mock_server/server.py`) rejoue les quatre sources sans réseau. Ce fichier dit, source par source, ce qui est réel et ce qui est reconstitué. Données récupérées le 14 décembre 2026.

## Banque mondiale : réel

- `worldbank/*.json` : réponses réelles de l'API `https://api.worldbank.org/v2/country/MAR;TUN;EGY;JOR;TUR;ZAF/indicator/<indicateur>?format=json&date=2010:2025&per_page=1000`, pour cinq indicateurs : `NY.GDP.MKTP.KD.ZG` (croissance du PIB), `FP.CPI.TOTL.ZG` (inflation), `SL.UEM.TOTL.ZS` (chômage), `BN.CAB.XOKA.GD.ZS` (compte courant, % du PIB), `NE.EXP.GNFS.ZS` (exportations, % du PIB). Champ `lastupdated` : 2026-11-11.
- Le serveur découpe ces réponses en pages (`page`, `per_page`, `pages`, `total`) exactement comme l'API réelle.
- Licence : CC BY 4.0, Banque mondiale.

## HCP, note mensuelle sur les prix (PDF) : réel

- `hcp/notes/files/IPC_2026-09_Fr.pdf`, `IPC_2026-09_Ar.pdf`, `IPC_2026-10_Fr.pdf`, `IPC_2026-10_Ar.pdf` : les notes d'information du HCP sur l'IPC de septembre 2026 (publiée le 22/10/2026) et d'octobre 2026 (publiée le 20/11/2026), téléchargées sur hcp.ma, non modifiées. Seuls les noms de fichiers ont été simplifiés (le HCP les nomme « IPC_Octobre 2026_Fr.pdf »).
- Le HCP publie une version française et une version arabe séparées, et non un PDF bilingue unique : l'atelier sert les deux, le pipeline dépose les deux et lit la française.
- `hcp/notes/index.json` : reconstitué. Sur hcp.ma, la liste des publications est une page HTML ; l'index JSON la remplace pour garder l'atelier centré sur l'ingestion. Titres et dates de publication sont les vrais.

## HCP, indice des prix à la consommation (Excel) : valeurs réelles, fichiers reconstitués

- Le HCP diffuse l'IPC détaillé (148 divisions, groupes et classes) dans un document Word bilingue par mois (« L'Indice des prix à la consommation (IPC). (Base 100 _ 2017 _ 100 أساس). Année 2026 - Mois MM »), et non en Excel.
- `hcp/ipc/files/IPC_2026-01.xlsx`, `IPC_2026-02.xlsx`, `IPC_2026-03.xlsx` : tableurs reconstitués au format du tableau HCP (titres bilingues, en-tête « DIVISIONS, GROUPES ET CLASSES », deux mois, variation, libellé arabe) à partir des tableaux de ces documents Word réels :
  - janvier 2026 (publié le 20/04/2026) et mars 2026 (publié le 07/07/2026) : 148 lignes, valeurs réelles ;
  - février 2026 (publié le 22/06/2026) : 92 lignes lues dans le document réel ; les 56 lignes que la conversion du fichier .doc a perdues ont été complétées avec les mêmes chiffres réels, pris dans les publications de janvier (colonne janvier) et de mars (colonne février).
- **Révision introduite pour l'atelier** : dans `IPC_2026-03.xlsx`, l'indice de février 2026 de la classe `0112. Viande` vaut 138,1 au lieu de 137,4 (valeur réellement publiée). Les publications réelles de janvier à avril 2026 ne contiennent aucune révision ; celle-ci sert aux étapes 3, 10 et 11.
- Dates de publication de `hcp/ipc/index.json` : les vraies.

## Bank Al-Maghrib : format réel, valeurs reconstituées

- Sans clé d'abonnement, l'API ne renvoie que l'erreur 401 ; les réponses de données sont donc reconstituées.
- Repris de la documentation publique (portail `apihelpdesk.centralbankofmorocco.ma`, définitions OpenAPI) : les chemins `/cours/Version1/api/CoursVirement` (paramètres `libDevise`, `date`) et `/mo/Version1/api/CourbeBDT` (paramètre `dateCourbe`), la clé dans l'en-tête `Ocp-Apim-Subscription-Key` ou le paramètre `subscription-key`, la réponse 204 les jours sans cotation, le texte exact de l'erreur 401 et la forme de l'erreur 429 d'Azure API Management.
- Inférés (la documentation ne publie pas le schéma des réponses) : les noms de champs `libDevise`, `uniteDevise`, `moyen`, `date` pour les cours, et `dateCourbe`, `dateEcheance`, `dateValeur`, `tauxMoyenPondere`, `transaction` pour la courbe (colonnes de la page « courbe des taux » du site de BAM).
- `bam/cours_virement.json` et `bam/courbe_bdt.json` : valeurs générées (marche aléatoire à graine fixe) autour de niveaux plausibles fin 2026 : EUR environ 10,6 MAD, USD environ 9,2 MAD, courbe de 2,2 % (13 semaines) à 4,1 % (30 ans), cohérente avec un taux directeur de 2,25 %. Ces chiffres ne sont pas les cours réels.
- Jours sans cotation : week-ends et jours fériés 2026 ; les fêtes religieuses sont placées à des dates approximatives.
- Quota simulé : 4 appels par seconde et par clé. Clé valable : celle de `.env.example`.
