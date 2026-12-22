# Quality Dashboard V3 – refonte visuelle

Même rapport que la V2 : même table Databricks, mêmes mesures, mêmes filtres et signets. Seul le design change.

## Ce qui change

| Zone | V3 |
|---|---|
| **Fond de page** | Une image dessinée pour chaque page : bandeau d'en-tête en dégradé marine, barre de navigation fine à icônes, trame de points discrète, cartes blanches aux ombres douces. |
| **Motif** | Une bande de tolérance (USL / LSL) traversée par un signal de mesure, avec un point hors limite en orange, dans l'en-tête. |
| **En-tête** | Titre de page, question à laquelle la page répond, libellés des filtres en petites capitales. Les filtres sont des menus déroulants blancs arrondis posés sur le bandeau. |
| **Cartes** | Un titre et un sous-titre explicatif sur chaque visuel, sans bordure. |
| **Overview** | Grand chiffre « Pass rate » (12 mois) avec l'objectif et la jauge en dessous. Courbe lissée avec aire, objectif 95 % en ligne de référence pointillée et zone ombrée. Pass % au centre du donut. Arbre de décomposition en orange. Bouton Part \| Test en pilules. |
| **Characteristics** | Cartes KPI avec une mini-courbe de tendance par jour. Courbe Pass / Fail avec un 2ᵉ axe pour les Fail, enfin lisibles. Barres affinées. |
| **More filters** | Voile plus sombre, panneau avec ombre, boutons en pilules. |

## Page 3 « Reaction limits »

`add_reaction_limits.py` ajoute la page 3 au `.pbix` V3 enregistré par Power BI Desktop. Comme le modèle change, il
produit un modèle de rapport (`out/Quality_Dashboard_V3_RL.pbit`) : à l'ouverture, Power BI recharge les données.
Si le `.pbix` fourni contient déjà la page 3, le modèle a déjà les colonnes et mesures nécessaires. Le script
reconstruit alors la page 3 et sa page de détail en gardant le modèle et ses données, et produit directement
`out/Quality_Dashboard_V3_RL.pbix`, sans rechargement.

Une violation est une valeur mesurée conforme (Pass), mais en dehors des limites de réaction
(`characteristic_result` = « control limit violated »). La page suit la maquette de la spécification :

| Élément | Contenu |
|---|---|
| Filtres visibles | Plant, Part, Test, Characteristic et Date, synchronisés avec les pages 1 et 2 |
| More filters | Inspection reason, KPC |
| Violations per day | Courbe bleu foncé (couleur des limites de réaction). Le sous-titre donne le total et le taux sur les valeurs évaluées. |
| Top 15 characteristics | Barres, avec un filtre Top 15 |
| Violations by part | Treemap : sélectionner une pièce, puis cliquer sur **Details ›** |
| Violations by test | Nombre de violations et part dans le total |
| Page de détail (masquée) | Ouverte par **Details ›** : date et heure, pièce, test, caractéristique, valeur, limites de réaction, LSL / USL |

Le modèle gagne 6 colonnes « RL … » dans le dossier *Reaction limit details*. Elles ne sont remplies que pour les
violations (environ 1 % des lignes), donc elles pèsent très peu. Il gagne aussi 5 mesures dans le dossier
*Reaction limits* : `RL Violations`, `RL Share`, `RL Violation %`, `RL Summary` et `RL Details Title`.

Avant d'écrire le fichier, le script vérifie :
- les propriétés de mise en forme, avec le catalogue des visuels ;
- les champs utilisés, par rapport au modèle ;
- les signets ;
- la liaison de la page de détail ;
- les règles de filtres du validateur PBIR de Microsoft.

## Page d'accueil et page 4 « Cpk »

`add_home_and_cpk.py` ajoute deux pages au `.pbix` qui contient les pages 1 à 3, et produit
`out/Quality_Dashboard_V9.pbit`. Le modèle change, donc les données se rechargent à l'ouverture. Si le modèle du
`.pbix` contient déjà tous les champs utilisés, le script reconstruit seulement les deux pages et écrit un `.pbix`.

- **Accueil** (concept B des propositions) : à gauche, le logo, la mission du rapport et les chiffres clés (le nombre
  d'usines et de valeurs mesurées viennent des données) ; à droite, une ligne par page qui l'ouvre, et un guide de
  lecture. La pastille du logo devient le bouton **Home** de toutes les pages.
- **Cpk**, marquée « To be validated », d'après la maquette de la spécification : Cpk pass %, donut Pass & Fail,
  Pass & Fail % par pièce et par test (avec le nombre de caractéristiques), Cpk de chaque caractéristique.
  More filters : Inspection reason, seuil Cpk (1,33 si aucun n'est choisi), Cpk pass / fail.

Le Cpk suit la méthode de la requête QDA de la spécification :
- il est calculé pour chaque usine, pièce, test et caractéristique, sur les caractéristiques variables dont le résultat
  est Pass ou Fail ;
- X̄ est la moyenne des valeurs ; R̄ est la moyenne des étendues mobiles, les valeurs étant prises dans l'ordre du temps ;
- σ = R̄ / 1,128 ;
- Cpk = min(USL − X̄, X̄ − LSL) / 3σ, ou le seul côté qui a une limite.

### Une seule table de données

Les sommes du Cpk sont calculées par Databricks, dans la requête de `Quality Tracker` (7 colonnes masquées du dossier
*Cpk sums*). Pour chaque caractéristique, motif d'inspection et jour, la dernière valeur mesurée du jour porte les
sommes de ce jour :
- le nombre de valeurs et leur somme ;
- le nombre d'étendues mobiles et leur somme ;
- l'USL et la LSL de la dernière mesure.

Les autres lignes restent vides. Power BI additionne ces sommes sur les jours filtrés, puis recalcule le Cpk. Sur des
données de test, le résultat est identique à la formule appliquée directement aux valeurs, à 10⁻¹³ près.

Le modèle n'a donc qu'une table de données, `Quality Tracker` (actualisation incrémentielle : 12 mois conservés,
7 jours actualisés). S'y ajoutent deux petites listes pour les filtres de la page Cpk :
- `Cpk Threshold` : 1, 1,33, 1,67 et 2 ;
- `Cpk Status` : Pass et Fail.

L'heure de la dernière actualisation est la colonne `Refreshed At`, ajoutée par Power Query sur chaque ligne. La
mesure `Last Refresh` en prend le maximum, sans tenir compte des filtres.

Les filtres de la page Cpk sont ceux de la page 2, avec les mêmes champs et les mêmes groupes de synchronisation.
Une sélection suit donc d'une page à l'autre, date comprise.

Écarts avec la requête QDA, faibles dès qu'une caractéristique a quelques dizaines de valeurs :
- Les étendues mobiles sont calculées à l'actualisation, sur la période que charge chaque requête : un mois pour
  l'historique du service, un jour pour les 7 derniers jours, `RangeStart`–`RangeEnd` dans Desktop.
- Quand la période filtrée commence dans une période chargée, la première étendue mobile de chaque caractéristique
  part de la dernière valeur d'avant le filtre. QDA, lui, repart de la première valeur de la période.
- Avec un filtre *Inspection reason*, les étendues mobiles restent celles calculées sur toutes les valeurs, quel que
  soit le motif.
- L'USL et la LSL sont celles de la dernière mesure de chaque période chargée. Sur plusieurs périodes, le calcul garde
  la plus haute.

## V10 : retours client sur Overview, filtre de période

`add_period_filter.py` applique les retours client à la V9 et produit `out/Quality_Dashboard_V10.pbit`. Le modèle
change, donc les données se rechargent à l'ouverture.

- **Overview** : le donut *Pass & Fail %* est supprimé, et la courbe mensuelle prend sa place. Le chiffre *Pass rate*
  et sa jauge suivent désormais tous les filtres : avant, ils montraient les 12 derniers mois avec le seul filtre
  Plant. Leur sous-titre indique la période choisie.
- **Filtre de période**, sous l'heure d'actualisation, sur Overview, Characteristics, Reaction limits et Cpk :
  - *Day* : les 24 dernières heures ;
  - *WTD* : depuis lundi ;
  - *MTD* : depuis le 1er du mois ;
  - *YTD* : depuis le 1er janvier ;
  - *Year* : les 12 derniers mois, choisi par défaut.

  Le filtre est synchronisé : la même période s'applique à toutes les pages. Il s'ajoute aux autres filtres, date
  comprise. *Clear filters* le vide aussi : toutes les données chargées sont alors prises (environ 12 mois dans le
  service).

Comment c'est construit (`period_model.py`) :
- Les heures de mesure sont l'heure locale de chaque usine. Les 24 heures de *Day* sont donc comptées depuis la
  dernière mesure de chaque usine (sur les 2 derniers jours). Une heure à plus de 14 h dans le futur est ignorée.
- La requête ajoute à `Quality Tracker` la colonne masquée `Period Key` : la date au format aaaammjj × 10, + 1 si la
  valeur est dans les 24 dernières heures de son usine.
- La table `Period`, recalculée à chaque actualisation à partir du jour de l'actualisation (UTC), donne pour chaque
  période les `Period Key` qu'elle garde.
- Une relation plusieurs-à-plusieurs, dans un seul sens, de `Period` vers `Quality Tracker` : chaque visuel suit le
  filtre sans changer ses mesures.
- Les 7 derniers jours sont actualisés à chaque fois (actualisation incrémentielle). Le repère des 24 heures est donc
  toujours à jour.

## V11 : page 5 « Trend chart », page Cpk sans donut

`add_trend_page.py` part de la V10 et produit `out/Quality_Dashboard_V11.pbit`. Le modèle change, donc les données
se rechargent à l'ouverture.

**Trend chart**, d'après la page 5 de la spécification :
- **Une caractéristique à la fois.** Part, Test et Characteristic sont marqués * dans le bandeau. Tant que les filtres
  laissent plusieurs couples usine + pièce + test + caractéristique, la courbe reste vide et son sous-titre dit quoi
  choisir.
- **Reaction limit violations** : les valeurs hors limites de réaction pour les filtres en cours.
- **Cpk** comparé à l'objectif, c'est-à-dire le seuil choisi dans More filters (1,33 par défaut). Le sous-titre
  indique *Goal 1.33 · ✔ Pass* ou *✖ Fail*.
- **La courbe** : chaque valeur mesurée, dans l'ordre du temps (heure locale de l'usine), avec les lignes USL, UCL,
  X̄, LCL et LSL. Leur nom et leur valeur sont affichés à droite. L'axe vertical couvre toujours les valeurs et
  toutes les limites.
- **Filtres** : les mêmes que sur les autres pages (mêmes groupes de synchronisation, filtre de période compris).
  More filters : Inspection reason et Cpk threshold.

Pour cette page, `Quality Tracker` gagne 4 colonnes :
- `Measured Value` et `Measured At`, la valeur et son heure, sur les lignes qui entrent dans le Cpk ;
- `Cpk UCL` et `Cpk LCL`, les limites de réaction de la dernière mesure, sur les lignes qui portent les sommes du
  Cpk.

L'USL, la LSL et X̄ viennent des colonnes déjà utilisées pour le Cpk.

**Autres changements :**
- Une 5e tuile *Trend chart* apparaît sur toutes les pages, et une 5e ligne sur la page d'accueil.
- Page Cpk : le donut Pass & Fail est supprimé et *Cpk pass %* occupe sa carte. La mention *To be validated*
  disparaît. La ligne *n of N characteristics* sous le chiffre a été retirée ensuite, dans le rapport V12.
- Le filtre de période revient sur *Year* sur toutes les pages.

## V12 : page d'accueil sans bandeau de navigation

Sur la page d'accueil, les lignes ouvrent les pages : le bandeau de gauche des pages d'analyse (tuiles des pages,
*Clear filters*) n'y est plus. Le panneau bleu du logo va jusqu'au bord gauche.

Le rapport s'appelle désormais **Plant visual management dashboard** (`design.REPORT_TITLE`). Ce titre apparaît
dans la ligne du haut de chaque page et, sur trois lignes, sur la page d'accueil, sous « Quality ».

`update_home_page.py` reconstruit les visuels de la page d'accueil et remplace les fonds de page dans un `.pbix`. Le
modèle, les données et les autres pages sont gardés : la sortie est un `.pbix`, `out/Quality_Dashboard_V12.pbix`.

## Design A « Rail marine » (modèles OPmobility)

Le design choisi parmi les trois propositions tirées des modèles de l'entreprise (bleu marine #0E3472, gris clair
#F4F6F8, arcs concentriques, titres en Outfit) :
- **Rail marine** de 150 px à gauche : logo blanc et « ‹ Home », les cinq pages (la page active dans une pastille
  blanche), *Clear filters* et la dernière actualisation en bas.
- **En-tête blanc** : titre et question de la page, arcs des modèles en haut à droite, filtre de période à côté du
  titre (style clair : la période choisie en bleu clair, contour marine).
- **Filtres** : chaque segment dans une boîte grise, sous son nom ; *More filters* (ou *Back*) avec un contour marine.
- **Contenu** : les visuels gardent leur ordre et leurs proportions dans la nouvelle zone de contenu. Les cartes
  blanches (bord gris clair, coins arrondis) sont dessinées dans le fond de page : les visuels perdent leur propre
  fond blanc. Le panneau *More filters* ne bouge pas.
- **Accueil** : à gauche, le logo marine, le titre et une ligne par page ; à droite, le panneau marine des modèles
  avec le logo blanc, les chiffres clés (en direct pour les sites et les valeurs mesurées) et la dernière
  actualisation.

`design_a.py` contient la géométrie et les fonds de page du design A ; `apply_design_a.py` l'applique à un `.pbix`
enregistré par Power BI Desktop. Le modèle, les données, les mesures, les filtres, les signets et les autres réglages
des visuels sont gardés : la sortie est un `.pbix`, `out/Plant visual management dashboard A.pbix`.

## V13 : chiffres clés sur Overview, page « Failure breakdown »

Retours client sur Overview (design A) :
- **Trois chiffres clés**, comme la maquette du client : *Failed inspections* (période choisie), *Fail rate* (part des
  inspections) et *Gap to target* (taux de réussite moins la cible de 95 %, en points : orange sous la cible, bleu à
  partir de la cible). L'icône et le nom sont dessinés dans le fond de page ; le chiffre et la ligne en dessous sont
  des cartes (nouveau visuel carte), dont la ligne est le nom du champ dans le visuel.
- **« Where do inspections fail? »** (arbre de décomposition) n'est plus affiché sur Overview : une tuile l'ouvre sur
  sa propre page, **Failure breakdown**, masquée dans les onglets. Cette page a les filtres d'Overview (copies des
  segments, mêmes groupes de synchronisation, panneau *More filters* et ses signets) et « ‹ Overview » pour revenir.

Le modèle reçoit deux mesures (`overview_model.py`) : `Pass % Gap` (format `+0.0 pp`) et `Pass % Gap Color`. La
sortie est donc un modèle `.pbit` : `out/Plant visual management dashboard V13.pbit` (données rechargées à l'ouverture).
`add_overview_figures.py` part du `.pbix` du design A.

## Design Relief (concept premium 2)

Choisi parmi trois propositions « premium » (Verre, Relief, Nuit). C'est l'évolution du design A, avec de la
profondeur et les coins continus des interfaces Apple (`corner-shape: squircle`), dessinés dans les fonds de page :
- **Rail marine flottant** (détaché des bords, reflets et ombre) : la page active est un bouton blanc en relief ;
  la dernière actualisation est dans un encart en creux.
- **Cartes blanches en relief** : ombres en plusieurs couches, lumière venant du haut.
- **Filtres et période dans des champs en creux** : la période choisie est une tuile blanche ; *More filters* et
  *Back* sont des boutons en relief dessinés (leurs zones de texte sont masquées).
- **Overview** : icônes 3D (dégradé, reflet, ombre colorée) sur les trois chiffres clés, tuile « Where do inspections
  fail? » en carte marine en relief, sélecteur Part / Test en contrôle segmenté.
- **Accueil** : tuiles des pages en relief, panneau marine avec des colonnes 3D isométriques, chiffres clés en
  pastilles, dernière actualisation.
Les visuels gardent leur rendu Power BI (Segoe UI, graphiques à plat) par-dessus.

`design_r.py` contient la géométrie et les fonds ; `apply_design_r.py` déplace les visuels d'un `.pbix` en design A
(V14) vers la géométrie Relief et ajuste leur style. Le modèle et les données sont gardés : la sortie est un `.pbix`,
`out/Plant visual management dashboard Relief.pbix`.

## V15 : le cumul partout, tous les filtres sur toutes les pages

Demande client : chaque visuel montre le cumul de la sélection, aucun visuel ne se limite à une période, chaque filtre
s'applique partout.
- Aucun visuel n'avait de filtre de période propre (vérifié : filtres de visuel, de page et de rapport, interactions,
  mesures à fenêtre fixe). Les chiffres clés, jauges, tableaux, barres et le Cpk étaient déjà des totaux de la
  sélection.
- **Graphiques dans le temps en cumul** (`cumul_model.py`) : à chaque point, le total depuis le début de la période
  choisie (et des dates, et des autres filtres) jusqu'à ce point. Overview : *Cumulative pass %* par mois ;
  Characteristics : *Pass & Fail · cumulative* par jour, et les deux cartes à courbe (le chiffre reste le total de la
  période, la courbe devient cumulée) ; Reaction limits : violations cumulées par jour. Le Trend chart reste la suite
  des valeurs mesurées de la période (un cumul de valeurs mesurées n'aurait pas de sens) ; son Cpk est celui de toute
  la période.
- **Tous les filtres sur toutes les pages d'analyse**, pages de détail comprises (Plant, Part, Test, Characteristic,
  Inspection reason, Date, Period, KPC, Press, Cpk threshold, Cpk status) : là où une page ne montre pas un filtre,
  une copie masquée du segment (même groupe de synchronisation) applique la sélection faite ailleurs. Cpk threshold et
  Cpk status reçoivent un groupe de synchronisation. La page d'accueil n'est pas filtrée.

`add_cumulative.py` part du `.pbix` Relief ; le modèle reçoit six mesures cumulées, la sortie est donc un modèle
`.pbit` : `out/Plant visual management dashboard V15.pbit`.

## V16 : page d'accueil, tuiles avec aperçu et pièce contrôlée

- **Tuiles de navigation** dans le style demandé : aperçu miniature de la page, numéro, nom, question, contenu de la
  page en une ligne, bouton rond marine en relief.
- **Panneau marine** : un véhicule et ses points de mesure (jeu et affleurement, ajustement du bouclier et du hayon,
  épaisseur de peinture, un point hors tolérance), choisi parmi quatre images (carte de contrôle, capabilité, usine
  connectée, pièce contrôlée : `design_r.ARTS`, choix dans `design_r.HOME_ART`).

`update_home_r.py` replace les boutons des tuiles et remplace le fond de la page d'accueil d'un rapport Relief
(`.pbix` ou `.pbit`) ; le reste est gardé. Sortie : `out/Plant visual management dashboard V16.pbit` depuis la V15.

## V17 / V18 : Overview avec les chiffres clés en haut, filtres centrés

- **Overview** : *Pass rate*, *Failed inspections*, *Fail rate* et *Gap to target* forment la première rangée (même
  style : icône 3D, nom, chiffre, ligne sous le chiffre). En dessous : *Cumulative pass %* et la tuile « Where do
  inspections fail? » à gauche ; la jauge (titrée *Pass rate vs 95 % target*, avec la période choisie) et le tableau
  des résultats avec son sélecteur Part / Test à droite.
- **Rangée des filtres** (toutes les pages) : V17 avait des champs plus hauts (54 px) ; à la demande du client, V18
  revient aux champs de 44 px. Les segments y font 30 px (au lieu de 25) sous leur nom, avec l'option *responsive*
  désactivée : Power BI ne les replie plus en icône d'entonnoir quand ils sont bas. La valeur des listes est centrée,
  le filtre de dates montre ses deux dates (texte en 9 pt).

`update_layout_r.py` applique ces changements à un rapport Relief (`.pbix` ou `.pbit`, modèle et données gardés)
après le rendu des fonds Relief (étape 11) : `out/Plant visual management dashboard V18.pbix` depuis la V17.

## V19 / V20 : retours client du 26-27/11 (filtres, limites du Trend chart)

1. **More filters montre sa sélection** : le bouton *More filters* garde son design (icône, texte, pastille du nombre
   de filtres du panneau) et prend un liseré orange quand un de ses filtres a une sélection (mesures
   `filters_model.py`, une paire par panneau). La V19 ajoutait un badge, retiré en V20 à la demande du client.
2. **Clear filters vide aussi More filters** : le bouton « Clear all slicers » de Power BI ignore les segments masqués,
   et ceux du panneau le sont tant qu'il est fermé. Chaque filtre qu'une page n'affiche pas y a une copie visible de
   4 px, dans le coin en haut à gauche, à la couleur de la page (même groupe de synchronisation) : Clear filters la
   vide et la synchronisation vide les segments masqués. Clear filters passe aussi au-dessus du panneau et de son voile,
   qui prenait le clic quand le panneau était ouvert. Les copies masquées de la V15 sont remplacées par ces copies.
3. **Noms des process** : *Process name* (colonne `procedure_reference`, `Quality Tracker[Process Name]`) est le
   deuxième niveau du filtre *Test*, sous chaque numéro, sur toutes les pages (V19 en faisait un filtre de More
   filters).
4. **Limites UCL / LCL** : la table stocke les limites d'alerte (`limit_min_alert`, `limit_max_alert`) en millièmes de
   l'unité des valeurs, avec 3 décimales (rapport médian UCL / USL de 0,001 sur les données de novembre). La requête
   les multiplie par 1 000 : Trend chart et *Reaction limit details* sont à la bonne échelle. Précision : l'unité près,
   à corriger dans la source (et retirer alors ce facteur).

`update_filters.py` part du `.pbix` Relief du client ; le modèle reçoit la colonne et les mesures, la sortie est un
modèle `.pbit` : `out/Plant visual management dashboard V20.pbit`.

## V21 : rappel de la sélection dans More filters

Sous chaque segment du panneau *More filters*, une ligne orange rappelle la sélection de ce filtre :
« Selected: A, B, C +2 ». Elle donne les trois premières valeurs choisies (par ordre alphabétique, coupées à
20 caractères), puis le nombre des autres. Elle reste vide quand le filtre n'a pas de sélection. Les valeurs sont celles
choisies dans le segment (`FILTERS`), pas celles que laissent les autres filtres. Si aucune ne reste avec les autres
filtres, la ligne l'indique. Les lignes s'ouvrent et se ferment avec le panneau (signets *More filters open / closed*).
Les segments sont espacés pour leur faire de la place, et *Reset* / *Close* descendent sous la dernière ligne. Mesures
`Selection Press`, `Selection KPC`, `Selection Inspection Reason`, `Selection Cpk Threshold`, `Selection Cpk Status`
(`filters_model.py`, dossier *More filters*).

`add_selection_reminders.py` part du `.pbix` V20 du client. Le modèle reçoit les mesures, donc la sortie est un modèle
`.pbit` : `out/Plant visual management dashboard V21.pbit`.

## V22 : récapitulatif des autres filtres dans More filters

En bas du panneau *More filters*, un tableau « Other filters | Selection » liste les filtres qui ont une sélection et
qui ne sont pas dans le panneau. Ce sont ceux de la barre de la page (Plant, Part, Test, Process, Characteristic,
Inspection reason, Date) et ceux choisis sur une autre page (synchronisés). Pour chacun, il donne ses trois premières
valeurs (coupées à 24 caractères) puis le nombre des autres, ou les dates choisies. La période y est toujours, car elle
s'applique toujours (*Year* par défaut). Les filtres du panneau gardent leur rappel sous leur segment (V21). Le tableau
s'ouvre et se ferme avec le panneau. *Reset* et *Close* passent en bas du panneau.

Le modèle reçoit la table `Filter List` : la liste des filtres, sans relation. La mesure `Filter Selection` donne la
sélection du filtre de chaque ligne et reste vide sans sélection, donc la ligne disparaît. `Other Filters 1` à `4`
retirent les filtres du panneau de chaque page (`filters_model.py`).

`add_filter_recap.py` part du `.pbix` V21 (ou du `.pbit` V21). La sortie est un modèle `.pbit` :
`out/Plant visual management dashboard V22.pbit`.

## V23 : pages « Trial synthesis » (spec TS P1 Home et TS P2 Summary)

Deux pages ajoutées au même rapport, au design Relief : « Trial synthesis – Home » et « Trial synthesis – Summary ».
La page d'accueil et les autres pages ne changent pas. Les deux pages ont leur propre section dans le rail (Home,
Summary) et « ‹ Home » ramène à l'accueil. Elles ne sont pas encore sur l'accueil.

- **Lignes d'essai** : un filtre de page garde les lignes dont le motif d'inspection est un essai (Trial, TRIAL
  PRODUCTION, 1st Trial, Ensayo, Essai…) ou un développement (Development, Desarrollo…), sauf les contrôles
  périodiques (Ensayo Periódico). Le filtre « Trial type » choisit l'un ou l'autre.
- **Filtres de la spec**, synchronisés entre les deux pages seulement : Inspection plan, Test name
  (`procedure_reference`), Characteristic, Run # (`run_number`, les valeurs vides ou fictives regroupées sous
  « (none) »), KPC label, Trial type. Key field attend la donnée (DOKUPFLICHT).
- **Cartes d'en-tête** : Run (le run choisi) ; Project et Version attendent la donnée.
- **Home** : H01 taux de conformité général (donut OK / NOK des valeurs mesurées), H02 conformité par coquille,
  H04 tests et H05 caractéristiques (OK % / NOK %, les pires en premier), H03 population par coquille (moyenne et
  StDev pour une caractéristique à la fois, nombre de mesures ; les pièces distinctes attendent part_traceability).
- **Summary** : la matrice de capabilité, Inspection plan > Test name > Characteristic, enregistrée dépliée, avec les
  colonnes du texte de la spec (KPC, IT min / max, MinDist / MaxDist, Mean, StDev, X ± 3σ, Cp, Cpk, OK count, M,
  Selected KPC, Target value, Distinct parts, Key field, Method). Les statistiques ne portent que sur les lignes
  caractéristiques. Cpk est en bleu à 1,67 et plus, en orange de 1,33 à 1,66 et en rouge sous 1,33. MinDist et MaxDist
  passent en rouge hors tolérance. « – » signale ce que la data product n'a pas encore. La matrice s'exporte depuis
  l'en-tête du visuel.
- **Calculs** (texte de la spec, `ts_model.py`) : σ = R̄ / 1,128, avec les étendues mobiles des valeurs d'essai de
  chaque caractéristique dans l'ordre du temps (requête). Cp et Cpk sont calculés avec les formules de la spec ;
  Cpk est unilatéral s'il n'y a qu'une limite.
- **Couleurs** du rapport : OK en bleu, NOK en orange. La spec demande vert et rouge.

Le modèle reçoit 7 colonnes, remplies sur les lignes d'essai seulement : Trial Type, Run Number, Coquille, TS Value,
TS Range, TS USL, TS LSL (`v2/build_template.py`). Il reçoit aussi 36 mesures (dossier *Trial synthesis*).
`add_trial_pages.py` part du `.pbix` V22. La sortie est un modèle `.pbit` :
`out/Plant visual management dashboard V23.pbit`.

## V24 : nominal, Key Field et Method depuis la data product

- **Hors périmètre** : Project Code et Version Number. Les cartes Project et Version sont retirées des deux pages,
  il ne reste que la carte Run.
- **Nouveaux champs de la data product** :
  - `nominal_value` donne la colonne Target value de la matrice. C'est le nominal de la dernière valeur d'essai de
    la caractéristique (colonne TS Nominal).
  - `kpc_code_raw` (DOKUPFLICHT dans QDA) donne le filtre Key field des deux pages et la colonne Key field.
  - `statistical_method` (METHODE dans QDA) donne la colonne Method.
- **Encore en attente** : part_traceability, pour les pièces distinctes de H03 et la colonne Distinct parts.

`add_trial_pages.py` produit maintenant `out/Plant visual management dashboard V24.pbit`, toujours à partir du `.pbix`
V22.

## V25 : le rapport s'actualise sans les champs absents

La V24 lisait `nominal_value`, `kpc_code_raw` et `statistical_method`. Le 02/12/2026, aucune de ces colonnes
n'existe dans `dp_cpower_qda_quality_tracker` (vérifié dans `information_schema.columns`), donc l'actualisation
échouait.

Les trois champs sont maintenant un réglage, `TS_FIELDS` dans `v2/build_template.py`, à `None` tant que la data
product ne les a pas :
- la requête lit alors une valeur vide (NULL), et le modèle garde ses colonnes (TS Nominal, Key Field, Method) ;
- les pages affichent « awaiting data » (filtre Key field) ou « – » (colonnes Target value, Key field, Method).

Le jour où un champ arrive, il suffit de mettre le nom de sa colonne dans `TS_FIELDS`, puis de relancer
`add_trial_pages.py`. La sortie est `out/Plant visual management dashboard V25.pbit`.

## V26 : paramètre Environment (QUAL / PRD)

Un paramètre **Environment** (liste QUAL / PRD, QUAL par défaut) choisit le catalogue de la data product :
- `domain_qual_qua` (qualification) a les champs des pages Trial synthesis : `nominal_value`, `kpc_code_raw` et
  `statistical_method` ;
- `domain_qual_prd` (production) ne les a pas encore. La requête les y lit vides (NULL), donc le rapport s'actualise
  dans les deux environnements.

Le paramètre ne change que le texte SQL (catalogue et champs). La source de données reste DatabricksHost /
DatabricksHttpPath, ce qui ne gêne pas l'actualisation planifiée dans le service.

L'espace Databricks qua voit les deux catalogues (vérifié le 02/12/2026 dans `system.information_schema.columns`).
Avec l'hôte et le chemin HTTP de son entrepôt SQL, le paramètre Environment suffit pour passer d'un catalogue à
l'autre. Le réglage se trouve dans `ENVIRONMENTS` de `v2/build_template.py` (catalogue et champs de chaque
environnement). Pour changer d'environnement :
- dans Desktop : Transformer les données → Modifier les paramètres ;
- dans le service : paramètres du modèle sémantique.

`add_trial_pages.py` produit `out/Plant visual management dashboard V26.pbit`.

## V27 : Trial synthesis – Home, un seul graphique Pass & Fail avec paramètre de champ

Retour client du 02/12/2026 : « Part tests – Pass & Fail » et « Characteristics – Pass & Fail » deviennent un seul
graphique.
- **Le paramètre de champ** : un interrupteur Test name / Characteristic, en haut à droite de la carte, choisit l'axe.
  C'est un paramètre de champ Power BI, la table calculée `Trial Breakdown` (`NAMEOF`).
- **Les mesures suivent le choix** (`TS OK %`, `TS NOK %`, `TS Assessed`) : le statut des tests (process_status) par
  test, les résultats des valeurs mesurées par caractéristique, comme le demande le texte de la spec.
- **La place libérée** :
  - le graphique Pass & Fail occupe la colonne de gauche ;
  - en haut à droite, le donut et la conformité par coquille sont plus larges ;
  - en dessous, la population par coquille a des cases 60 % plus grandes.
- **Les corrections vues sur la capture de Desktop** :
  - plus de titre d'axe « NOK % et OK % » sous les barres ;
  - la conformité par coquille est en colonnes empilées à 100 %, avec les pourcentages à l'intérieur, et non plus des
    colonnes côte à côte dont les étiquettes se chevauchaient ;
  - les nombres de mesures s'affichent en entier, et non plus « 0K ».

Le modèle reçoit la table `Trial Breakdown` (`field_parameter_tmdl` dans `v2/build_template.py`). L'outil
`tools/tmdl2json` relit maintenant le modèle en mode Power BI, à cause des propriétés propres aux paramètres de champ.
La sortie est `out/Plant visual management dashboard V27.pbit`.

## V28 : Trial synthesis, More filters comme les autres pages, sans « All runs », aperçu des parts distinctes

Retour client du 03/12/2026, sur le `.pbix` V27.
- **More filters** sur les deux pages Trial synthesis, comme sur les autres pages :
  - la barre garde Inspection plan, Test name, Characteristic et Run # ; KPC label, Key field et Trial type passent
    dans le panneau ;
  - le panneau a le même fonctionnement que les autres : le rappel « Selected: … » sous chaque filtre, le récapitulatif
    des autres filtres (nommés comme dans la barre des pages Trial synthesis : Inspection plan, Test name,
    Characteristic, Run #, Period), Reset, Close et deux signets par page ;
  - le bouton prend le contour orange quand un filtre du panneau a une sélection ;
  - Clear filters vide aussi les filtres du panneau (copies visibles de 4 px, comme en V20).
  - Trial type : le filtre de page (Trial et Development) rend `ISFILTERED` toujours vrai, donc une sélection est un
    type laissé de côté (`filters_model.chosen`).
- **Visuel « All runs » retiré** : la carte du run en haut à droite des deux pages, et sa pastille dans le fond.
- **Part traceability per coquille** :
  - Distinct parts est une image statique d'aperçu, dessinée dans le fond de page : colonnes d'exemple pâles,
    sans chiffres, marquées « Preview », en attendant `part_traceability` dans la data product ;
  - Mean et StDev gardent leurs graphiques, qui ont des données dès qu'une seule caractéristique est choisie ; tant
    qu'ils sont vides, une ligne de texte demande de choisir un inspection plan, un test name et une
    caractéristique (mesure `TS Coquille Hint`).

`add_trial_pages.py` prend maintenant un `.pbix` V22 ou plus récent. Si le rapport a déjà les pages Trial synthesis,
elles sont reconstruites avec les mêmes identifiants. Le modèle reçoit les mesures du panneau (jeu 5 de
`filters_model.PANELS`) et la table `Filter List` reçoit les lignes Inspection plan, Test name et Run #. La sortie est
`out/Plant visual management dashboard V28.pbit`.

## V29 : Trial synthesis – Home, Mean et StDev par coquille toujours remplis

Retour client du 03/12/2026, sur le `.pbix` V28 : les graphiques Mean et StDev de « Part traceability per coquille »
étaient vides.
- **Cause** : ils ne calculaient qu'avec une seule caractéristique dans la sélection (inspection plan, test et
  caractéristique uniques), pour ne pas faire la moyenne de valeurs d'unités différentes. Sans sélection, ou avec un
  nom de caractéristique partagé par plusieurs inspection plans ou tests, ils restaient vides. Même les trois filtres
  choisis ne suffisaient pas toujours : Test name est le nom du test, et un même nom peut couvrir deux codes de test.
- **Correction** : Mean, StDev et Measurements montrent toujours une caractéristique : celle de la sélection si elle est
  seule, sinon celle qui a le plus de valeurs dans la sélection (à égalité : inspection plan, test puis
  caractéristique, dans l'ordre alphabétique). Elle est choisie sur toutes les coquilles, donc chaque colonne parle de
  la même caractéristique.
- **Ligne sous le titre** (mesure `TS Coquille Subject`, nouveau visuel carte) : caractéristique · test name ·
  inspection plan, précédée de « Most measured of N: » quand la sélection en contient plusieurs. Une carte, et pas un
  bouton, parce qu'une carte suit les clics dans les autres graphiques.
- **Clic dans Pass & Fail** : il filtre les trois graphiques (au lieu de les surligner, ce qui aurait superposé la
  moyenne d'une autre caractéristique). Cliquer une caractéristique dans Pass & Fail l'affiche donc dans H03.
- **StDev de H03** : écart type des valeurs mesurées (`STDEV.S`, texte de la feuille TS P1), vide avec moins de deux
  valeurs. Le sigma R̄/1,128 reste celui de la matrice Summary (feuille TS P2) : par coquille, ses étendues mobiles
  passaient d'une coquille à l'autre.
- **Measurements** : le nombre de valeurs de la même caractéristique, pour lire Mean et StDev avec leur effectif.
- Retirés : la ligne « Choose one inspection plan… » (mesure `TS Coquille Hint`), le sous-titre fixe du fond et la
  mesure `TS One Characteristic`. `TS Coquille Sigma` devient `TS Coquille StDev` ; nouvelle mesure
  `TS Coquille Values`.
- **Matrice de Summary** : sa mise en page enregistrée dans le `.pbix` (niveaux dépliés, largeurs de colonnes, largeur
  automatique) est gardée quand la page est reconstruite (`add_trial_pages.keep_layout`) ; le V28 du client les avait
  modifiées.

La sortie est `out/Plant visual management dashboard V29.pbit`.

## V52 : objectif de Cpk de chaque caractéristique, depuis sa méthode dans QDA

Retour client (recette) : le seuil du Cpk venait du filtre « Cpk Threshold », alors qu'il doit venir de la méthode de
la caractéristique dans QDA, qui en donne toujours un. Objectif par défaut convenu : 1,33.

Les scripts des V30 à V51 n'ont jamais été commités et ont été perdus. La V52 part donc du `.pbix` V51 :
`pbix_model.py` relit son modèle (base `metadata.sqlitedb` de l'entrée `DataModel`, avec pbixray) et le réécrit en
TMSL, puis `v2/tools/tmdl2json` le vérifie avec le Tabular Object Model et écrit le `DataModelSchema` du `.pbit`. Le
rapport (PBIR) est repris tel quel, avec seulement les changements ci-dessous (`cpk_goal_from_method.py`).
- **Requête** : colonne `Cpk Goal` sur les lignes des sommes Cpk. C'est le nombre qui suit « Cpk » dans
  `statistical_method` (1,5 pour une méthode telle que « Cpk=1.5 min. »), ou 1,33 quand la méthode n'en donne pas
  (« Standard », méthode vide, et PRD, où le champ n'existe pas encore). Même ajout dans la requête de la stratégie
  d'actualisation incrémentielle.
- **Mesures** : `[Cpk Threshold]` est l'objectif de la caractéristique (le plus élevé s'il y en a plusieurs dans le
  contexte). `Cpk Pass`, `Cpk Fail` et `Cpk Pass %` comparent chaque Cpk à son propre objectif. `Trend Cpk Goal`
  affiche l'objectif et le statut de la caractéristique choisie. Les compteurs de More filters n'ont plus le filtre.
- **Retirés** : la table `Cpk Threshold`, ses segments (panneau More filters de Capability, Trend Chart et Measurement
  details, avec leur bouton de rappel, et copies synchronisées de 4 × 4 px sur les autres pages), la mesure
  `Selection Cpk Threshold` et leurs entités Q&A. La mesure est aussi retirée des éléments de calcul Day, WTD, MTD et
  YTD de `Period`, qui listent les mesures que la période ne filtre pas. Le panneau se resserre, et les signets et le
  diagramme du modèle les oublient.
- **Textes** : la colonne « Threshold » du tableau de Capability devient « Goal », et les sous-titres des cartes
  parlent de l'objectif.
- **Fonds de page** : le badge de « More filters » (nombre de filtres du panneau) fait partie de l'image de fond. Sur
  les pages qui perdent le filtre, son chiffre est redessiné (Chromium, CSS et polices de `design_r.py`). Le script
  vérifie d'abord que l'image montre l'ancien nombre et que le dessin lui est identique hors du chiffre.

Le script s'arrête au lieu de deviner : objet du modèle qu'il ne sait pas relire, visuel autre qu'un segment ou un
bouton qui utilise le seuil, texte introuvable, champ du rapport absent du modèle, ou formule DAX (mesure, élément de
calcul, table calculée, chaîne de format) qui cite une colonne ou une mesure disparue.

Pour publier, remplacer le modèle sémantique, puis actualiser : `Cpk Goal` est une nouvelle colonne, donc la première
actualisation recharge les 12 mois.

La sortie est `out/Plant visual management dashboard V52.pbit`.

## V53 : courbes à l'heure de QDA, Cpk sans l'étendue d'avant la période

Contrôles sur le fichier de l'utilisateur et l'export QDA du client :
- sur les données récentes, `posting_date` et `posting_time` de Databricks sont la date et l'heure que montre QDA.
  `date_time` lu à l'heure de Paris (colonnes `Measured At QDA` et `TS Measured At QDA` des V50 et V51) a une heure
  de plus. Sur une partie des données anciennes, Databricks a en revanche une heure de retard sur QDA : la requête de
  contrôle mois par mois est à lancer dans Databricks avant toute correction de ces mois ;
- QDA calcule sigma avec les étendues mobiles entre valeurs consécutives de la sélection : la première valeur n'en a
  pas. Le rapport en comptait une de plus par caractéristique, entre la première valeur des dates filtrées et la
  valeur d'avant.

Changements (`qda_time_and_cpk.py`, sur le `.pbix` V52 enregistré par l'utilisateur) :
- **Requête** : la valeur d'avant chaque période chargée donne aussi sa date (`cpk_prev_date`), chaque valeur reçoit
  la date de sa valeur précédente (`prev_date`), et les lignes des sommes Cpk reçoivent `Cpk Start Range` (étendue
  de la valeur du jour dont la précédente est un jour antérieur) et `Cpk Start Prev Date` (date de cette valeur
  précédente). `Measured At QDA` et `TS Measured At QDA` sont retirées de la requête et du modèle. Même changement
  dans la requête de la stratégie d'actualisation incrémentielle.
- **Mesures** : `[Cpk Value]` et `[Cpk Sigma]` retirent `Cpk Start Range` quand `Cpk Start Prev Date` est avant la
  première date des données dans les filtres Date et Month (quels que soient les autres filtres). La première valeur
  de chaque caractéristique n'a alors plus d'étendue, les jours suivants gardent la leur. Le résultat ne dépend plus
  du découpage des chargements (Desktop ou service). Avec une seule valeur dans la période, il n'y a plus de Cpk,
  comme dans QDA. Les mesures des courbes oublient les deux colonnes retirées, et `TS Sigma` ordonne les valeurs
  d'essai par `TS Measured At`.
- **Rapport** : l'axe (et son tri) de la courbe de Trend Chart revient à `Measured At`, celui de Trend Analyses à
  `TS Measured At`.
- **Q&A** : les entités des deux colonnes retirées sont oubliées.

Limites connues : avec un filtre sur une donnée propre à chaque valeur (raison d'inspection, presse), les étendues
restent celles entre valeurs consécutives de toutes les raisons ; une étendue vers une valeur de plus de 31 jours
avant le début d'une période chargée reste perdue (V51).

Le script s'arrête au lieu de deviner : ligne de la requête introuvable ou présente plusieurs fois, colonne
absente, formule DAX qui cite une colonne disparue, ou visuel autre que les deux courbes qui utilise ces colonnes.

Pour publier, remplacer le modèle sémantique, puis actualiser : les colonnes changent, donc la première actualisation
recharge les 12 mois.

La sortie est `out/Plant visual management dashboard V53.pbit`.

## V54 : tableau des Cpk du meilleur au pire quand Pass est sélectionné

Retour client : le tableau « Characteristics – Cpk detail » de Capability va du pire au meilleur Cpk. Avec Pass
sélectionné dans le filtre Status, il doit aller du meilleur au pire.

Un tableau Power BI garde le tri avec lequel il est enregistré : un segment ne peut pas changer son sens. Le tableau
est donc trié sur une mesure dont l'ordre suit le filtre Status, affichée dans une colonne de rang « # ».

Changements (`cpk_detail_sort.py`, sur le `.pbix` V53 enregistré par l'utilisateur) :
- **Mesures** :
  - `[Cpk Detail Best First]` vaut VRAI quand Pass est le seul statut choisi ;
  - `[Cpk Detail Rank]`, la clé du filtre Top 100 du tableau, vaut moins le Cpk (les plus bas d'abord), ou le Cpk
    quand Pass est seul (les plus hauts d'abord) ;
  - `[Cpk Detail Order]` est le rang de la ligne parmi les lignes du tableau (usine, caractéristique, pièce, test) :
    1 pour le Cpk le plus bas, ou pour le plus haut quand Pass est seul ;
  - `[Cpk Detail Subtitle]` donne le sous-titre : « The 100 lowest Cpk…, worst first » ou « The 100 highest Cpk…,
    best first ».
- **Rapport** : la colonne « # » (`[Cpk Detail Order]`) est ajoutée en premier, et le tableau est trié dessus, du plus
  petit au plus grand. Sa largeur est prise sur Plant et Goal : le tableau garde sa largeur totale. Le sous-titre
  vient de `[Cpk Detail Subtitle]`.

Sans statut choisi, avec Fail seul ou avec les deux, le tableau montre les mêmes lignes qu'en V53 : les 100 Cpk les
plus bas, du pire au meilleur.

Le script s'arrête au lieu de deviner : `[Cpk Detail Rank]` différent de celui de la V53, tableau absent ou qui n'est
pas trié sur le Cpk, largeurs ou sous-titre inattendus, ou autre visuel qui utilise `[Cpk Detail Rank]`.

Pour publier, remplacer le modèle sémantique, puis actualiser. Ni la requête ni les colonnes ne changent.

La sortie est `out/Plant visual management dashboard V54.pbit`.

## V55 : filtres Plant et Date sur les pages Trial synthesis

Retour client (UAT du lot 2, demandes 2 et 3 : « Add Plant Filter » et « Add date Filter », sur tous les onglets) :
les pages Trial Overview, Summary Statistics, Trend Analyses et Histogram / Sigma Diagram n'avaient ni filtre
d'usine ni filtre de dates. La ligne « Selected dates · … » du panneau More filters donnait seulement les dates des
valeurs trouvées, et elle était lue comme un filtre de dates qu'on ne pouvait pas changer (demande 1).

Changements (`trial_plant_date.py`, sur le `.pbix` V54 enregistré par l'utilisateur) :
- **Rapport** : la rangée de filtres des quatre pages a six cases, dans l'ordre des pages Series production : Plant,
  Inspection plan, Test name, Characteristic, Run #, Date, puis More filters. La case Plant commence et la case Date
  finit aux mêmes endroits que sur les pages Series production.
  - Les quatre segments existants sont déplacés et rétrécis dans leurs nouvelles cases.
  - Les segments Plant (liste déroulante) et Date (entre deux dates) reprennent la mise en forme de ceux des pages
    Series production, sans le filtre de visuel `[In Period]` de Plant.
  - Ils sont synchronisés entre les quatre pages Trial seulement (groupes « Trial Plant » et « Trial Date »), comme
    les autres filtres Trial.
- **Mesure** : `[Other Filters 5]`, le récapitulatif du panneau More filters des pages Trial, liste Plant et Date avec
  les autres filtres de la rangée, à la place de Period.
- **Fonds** : la rangée de filtres est redessinée avec le CSS de `design_r.py`, dans la bande des cases seulement.
  Le script dessine d'abord l'ancienne rangée de la même façon et vérifie qu'elle correspond à l'image (écart de 2
  au plus sur 255). Il vérifie ensuite que rien n'a changé hors de la bande.

Le panneau More filters, ses signets (ils ne ciblent que le panneau) et le bouton Reset (Clear all slicers) ne
changent pas. Toutes les mesures des pages Trial suivent les deux nouveaux filtres. Seules les classes de
l'histogramme (table calculée `TS Gauss Bins`) restent calculées sur toutes les valeurs d'essai de la
caractéristique, comme avec le filtre Run #.

Le script s'arrête au lieu de deviner dans ces cas :
- `[Other Filters 5]` différent de celui de la V54 ;
- pages Trial ou segments absents, ou segments qui ne sont pas à leur place de la V54 ;
- segments Plant et Date déjà présents ;
- signet qui touche la rangée de filtres, ou panneau qui ne passe plus au-dessus de la rangée ;
- fond qui ne correspond pas au dessin de l'ancienne rangée.

Pour publier, remplacer le modèle sémantique, puis actualiser. Ni la requête ni les colonnes ne changent.

La sortie est `out/Plant visual management dashboard V55.pbit`.

## V56 : nouvelle mise en page de Trial Overview

Retour client (UAT du lot 2, ligne 4 : « Change Visual, see Req 2 », avec une maquette) : sur Trial Overview, le
tableau Pass & Fail ne montrait que 5 lignes. Dans Part traceability per coquille, le client ne garde que le nombre
de valeurs par coquille.

Changements (`trial_overview_layout.py`, sur le `.pbix` V55 enregistré par l'utilisateur ou sur le `.pbit` V55) :
- **Pass & Fail** occupe toute la colonne de gauche sous les chiffres clés, de 278 à 706 px au lieu de 484 à 706 px.
  Son titre et son interrupteur Test name / Characteristic montent en haut de la carte. Le tableau passe de 164 à
  370 px de haut : environ 13 lignes visibles au lieu de 5.
- **Conformity rate per coquille** passe dans la colonne de droite, au-dessus de Part traceability per coquille. Il
  garde sa hauteur (190 px) et passe de 1 078 à 642 px de large.
- **Part traceability per coquille** ne garde que le graphique Measurements (nombre de valeurs par coquille), sur
  toute la largeur de la carte, avec l'espacement des colonnes du graphique Conformity.
  - Les graphiques Mean et StDev par coquille sont retirés de la page, avec leurs interactions avec le tableau.
  - Leurs mesures restent dans le modèle.
- **Fond** : la partie sous les chiffres clés est redessinée avec le CSS de `design_r.py`. Le script dessine d'abord
  la mise en page de la V55 de la même façon et vérifie qu'elle correspond à l'image (écart de 3 au plus sur 255). Il
  vérifie ensuite que rien n'a changé au-dessus.

Le modèle ne change pas. Avec un `.pbix`, `pbix_model.py` le reconstruit et TOM le vérifie ; avec le `.pbit` V55, il
est repris tel quel.

Le script s'arrête au lieu de deviner dans ces cas :
- page Trial Overview absente, ou visuel attendu absent ou en double (par exemple, V56 déjà appliquée) ;
- visuel qui n'est pas à sa place de la V55 ;
- graphique retiré encore cité ailleurs dans le rapport ;
- fond qui ne correspond pas au dessin de la V55, ou changement hors de la partie redessinée.

Pour publier, remplacer le modèle sémantique, puis actualiser. La requête, les colonnes et les mesures ne changent
pas.

La sortie est `out/Plant visual management dashboard V56.pbit`.

## V57 : ordre et noms des colonnes des tableaux Trial

Retour client (UAT du lot 2, demande 3 : « Change Column Heading Names » et « Change order of columns to that shown
below », avec une maquette) : les tableaux de statistiques de Summary Statistics, Trend Analyses et Histogram / Sigma
Diagram reprennent l'ordre et les noms de colonnes de QDA.

Changements (`trial_table_columns.py`, sur le `.pbix` V56 enregistré par l'utilisateur ou sur le `.pbit` V56) :
- **Colonnes des trois tableaux**, dans l'ordre de la maquette : KPC, M, Nominal, LSL, USL, MIN, MAX, Mean, StDev,
  X-3σ, X+3σ, Cp, Cpk, OK count, Key field, Method.
  - Target value devient Nominal, IT min LSL, IT max USL, MinDist MIN et MaxDist MAX.
  - Selected KPC et Distinct parts, absents de la maquette, sont retirés des tableaux avec leurs largeurs et leurs
    formats. Leurs mesures restent dans le modèle.
  - Les largeurs et les couleurs des autres colonnes ne changent pas.
- **Sous-titre du tableau de Summary Statistics** : « MIN / MAX in red outside the tolerance ». La note sur « – »
  disparaît avec Distinct parts, la seule colonne qui l'affichait.
- **Graphiques au-dessus des tableaux** : les lignes de limites de la courbe de Trend Analyses (légende) et de
  l'histogramme (étiquettes des lignes) s'appellent LSL et USL, comme les colonnes.

Le modèle et les fonds ne changent pas.

Le script s'arrête au lieu de deviner dans ces cas :
- page ou visuel absent, ou en double ;
- colonnes qui ne sont pas celles de la V56 (par exemple, V57 déjà appliquée) ;
- sous-titre différent de celui de la V56 ;
- graphique sans ses deux lignes IT min et IT max ;
- colonne retirée encore citée dans un tableau, ou signet qui contient un des visuels modifiés.

Pour publier, remplacer le modèle sémantique, puis actualiser. La requête, les colonnes et les mesures ne changent
pas.

La sortie est `out/Plant visual management dashboard V57.pbit`.

## V58 : écart-type des pages Trial sur toute la caractéristique, pas de courbe de Gauss sans limite

Vérification de la courbe de Gauss contre la spécification (page Capability Gaussian, visuel CA01). Deux écarts
sont corrigés (`trial_sigma_gauss.py`, sur le `.pbix` V57 enregistré par l'utilisateur ou sur le `.pbit` V57) :
- **Écart-type** (`[TS Sigma]`) : les étendues mobiles suivent les valeurs de la caractéristique choisie (`TS Key` :
  usine, plan d'inspection, test name, caractéristique), dans l'ordre de l'heure de mesure. Jusqu'en V57, la série
  repartait de zéro à chaque numéro de test (`'Quality Tracker'[Test]`). La spécification prend la valeur précédente
  par date, puis par numéro d'inspection, sans coupure.
  - Changent sur les trois pages Trial d'analyse : StDev, X-3σ, X+3σ, Cp et Cpk des tableaux, les lignes X-3σ et
    X+3σ de la courbe de Trend Analyses, la courbe de Gauss et le graphique des plages de sigma.
  - Rien ne change pour une caractéristique mesurée sous un seul numéro de test.
- **Courbe de Gauss sans limite** : elle n'est tracée que si la caractéristique a au moins une limite (LSL ou USL).
  Sans limite, la capabilité ne peut pas être calculée, et la spécification demande un avertissement à la place du
  graphique (« Chart displayed only when selection is valid for capability calculation »).
  - Nouvelle mesure `[TS Gauss Shown]`, que les mesures du graphique utilisent à la place de `[TS Gauss Valid]`.
  - Le message au centre du graphique vide et le sous-titre en donnent la raison.
  - Avec une seule limite, la courbe reste : la spécification prévoit un Cpk unilatéral.

Le rapport et les fonds ne changent pas.

Le script s'arrête au lieu de deviner dans ces cas :
- mesure absente, ou formule différente de celle de la V57 (chaque modification doit s'appliquer une seule fois) ;
- `[TS Gauss Shown]` déjà présente (V58 déjà appliquée) ;
- formule qui cite une colonne ou une mesure qui n'existe pas.

Pour publier, remplacer le modèle sémantique, puis actualiser. La requête et les colonnes ne changent pas.

La sortie est `out/Plant visual management dashboard V58.pbit`.

## V59 : deux décimales partout, libellés du graphique Measurements, nom « QDA Visual Management »

Retour du client (`two_decimals_labels_name.py`, sur le `.pbix` V58 enregistré par l'utilisateur ou sur le `.pbit`
V58) :
- **Deux décimales** pour toutes les valeurs qui en ont :
  - les mesures et les colonnes dont le format montre des décimales passent à `0.00` (`0.00%` pour les
    pourcentages, `+0.00 pp` pour l'écart à l'objectif, `σ 0.00`). Les comptages, les codes et les dates gardent
    leur format ;
  - changent aussi : le format dynamique des quatre barres Pass / Fail (leur étiquette en %), les deux textes DAX qui
    écrivent des décimales (`[TS Gauss Class]`, `[Home Measured Values]`) et la colonne `Value1` de la requête SQL
    (la valeur écrite comme dans QDA, avec une virgule), formatée avec deux décimales au lieu de deux à six ;
  - seul l'affichage change : Cp, Cpk, Pass / Fail et les couleurs utilisent les valeurs exactes. Les étiquettes,
    les axes et les info-bulles suivent les formats. Une valeur inférieure à 0,005 (un petit écart-type, par
    exemple) s'affiche donc 0.00, et une limite à trois décimales est arrondie à l'affichage.
- **Graphique Measurements** (Trial Overview, valeurs par coquille) : titre d'axe X « Coquille number ». La série
  s'appelle « Count », et sa légende s'affiche en haut à droite, comme celle du graphique Conformity au-dessus. Les
  propriétés écrites sont vérifiées contre le catalogue des visuels de Microsoft.
- **Nom du rapport** : le titre de la page Welcome, dessiné dans son fond, devient « QDA Visual Management » (style
  `.h` de `design_r.py`). Le script dessine d'abord l'ancien titre de la même façon et vérifie qu'il correspond à
  l'image. Le nom du fichier est celui de la sortie.

Le script s'arrête au lieu de deviner dans ces cas :
- format que le script ne connaît pas (ni changé, ni gardé) ;
- requête, mesure ou graphique différents de ceux de la V58 (chaque modification doit s'appliquer une seule fois),
  ou V59 déjà appliquée ;
- titre de Welcome différent du dessin de l'ancien titre ;
- propriété du graphique inconnue du catalogue de Microsoft, ou graphique repris dans un signet.

La requête change (colonne `Value1`) : il faut actualiser après la publication. Publier sous le nouveau nom crée un
nouveau rapport et un nouveau modèle sémantique dans l'espace de travail.

La sortie est `out/QDA Visual Management V59.pbit`.

## V60 : Cpk avec les valeurs sans statut, date des dernières données, « trial values »

Retours du client (`cpk_not_evaluated.py`, sur le `.pbix` V59 enregistré par l'utilisateur ou sur le `.pbit` V59) :
- **Cpk comme dans QDA** : la condition du Cpk (`in_cpk`) et la recherche de la valeur précédente pour la première
  étendue mobile (`prev`) ne demandent plus un statut OK ou KO. Une valeur numérique d'une caractéristique variable
  avec au moins une limite entre dans le Cpk quel que soit son résultat : Pass, Fail ou Not evaluated, comme dans
  QDA. `Measured Value` et `Measured At` (Trend Chart) suivent. Les pourcentages Pass / Fail, qui comptent des
  résultats, ne changent pas, et les pages Trial gardaient déjà ces valeurs.
- **Date des dernières données** : les cartes d'actualisation affichent la date des dernières données chargées (la
  dernière `posting_date`, toutes usines), puis l'heure de la dernière actualisation (UTC). Quand le data product
  s'arrête, cette date s'arrête aussi, alors que l'heure d'actualisation continue d'avancer.
  - `[Last Refresh]`, sur une ligne (Welcome, et les pages d'accueil Series production et Trial synthesis) :
    « Data to 14/03/2026, refresh 15/03 06:05 UTC » ;
  - `[Last Refresh Rail]`, nouvelle mesure, pour la carte des 12 pages avec le menu (102 px de large, deux
    lignes) : « Data to 14/03/2026, » puis « refresh 15/03 06:05 ». Le fuseau horaire n'y tient pas : il était déjà
    coupé ;
  - les cartes du menu passent de 8,5 à 8 pt, et la carte de Welcome passe à 8 pt et 220 px de large (toujours dans
    sa pastille). Largeurs mesurées avec Selawik, la police libre de Microsoft qui a les mêmes largeurs que Segoe UI
    (tous les chiffres y ont la même largeur, quelle que soit la date) : 94 et 91 px dans la carte de 102 px du
    menu, 210 px dans celle de 220 px de Welcome, 224 px (8,5 pt) dans celles de 420 px des pages d'accueil.
- **« trial values »** dans les sous-titres de Trend Analyses et Histogram / Sigma Diagram, comme sur Summary
  Statistics : ces pages n'utilisent que les inspections d'essai et de développement.

Le script s'arrête au lieu de deviner dans ces cas :
- requête, mesure, description ou carte différentes de celles de la V59, ou V60 déjà appliquée ;
- carte d'actualisation reprise dans un signet, ou propriété inconnue du catalogue de Microsoft.

Test sur un Spark local (ANSI activé, en UTC et à l'heure de Paris), avec des lignes fictives : la requête V60
donne exactement la requête V59 appliquée aux mêmes lignes dont les statuts autres que OK / KO sont remplacés par
OK (toutes les colonnes sauf `Characteristic Result`). Le Cpk calculé comme `[Cpk Value]` est celui de QDA sur
toutes les valeurs, en un ou en deux chargements (actualisation incrémentielle).

La requête change : il faut actualiser après l'ouverture du `.pbit`, puis publier et actualiser dans le service. La
première actualisation après la publication recharge les 12 mois.

La sortie est `out/QDA Visual Management V60.pbit`.

## V61 : « Cpk pass % » à 0 % et numéro de ligne du tableau des Cpk

Deux corrections d'affichage de Capability, dans le modèle seulement : les pages ne changent pas
(`cpk_pass_rank_fix.py`, sur le `.pbix` V60 enregistré par l'utilisateur ou sur le `.pbit` V60).
- **`[Cpk Pass %]`** (carte « Cpk pass % ») : 0 % quand aucune caractéristique n'atteint son objectif. Le nombre de
  caractéristiques « Pass » était vide au lieu de 0, et la carte affichait « -- ». La part reste vide quand aucune
  caractéristique n'a de Cpk, comme `[Cpk Pass]` et `[Cpk Fail]`. `[Cpk Fail %]` donne alors 100 % au lieu de vide.
- **`[Cpk Detail Order]`** (colonne # du tableau des Cpk, qui est trié sur elle) : le Cpk est arrondi à 6 décimales
  avant la comparaison des lignes. Chaque ligne est classée en comptant les lignes du tableau dont le Cpk est moins
  bon. Le Cpk de la ligne et celui de la même ligne dans ce comptage sont calculés deux fois, avec des sommes de
  nombres décimaux que le moteur peut additionner dans un ordre différent (plusieurs partitions dans le service), et
  peuvent différer au dernier chiffre. La ligne se comptait alors elle-même, et la seule ligne d'un tableau portait
  le numéro 2.

Le script s'arrête au lieu de deviner si une des deux mesures n'est pas celle de la V60, ou si la V61 est déjà
appliquée.

La requête ne change pas. La sortie est `out/QDA Visual Management V61.pbit`.

## Logo

La pastille en haut du rail contient le symbole OP en blanc, entre deux pointillés de limites (USL / LSL). Le logo
complet, en blanc, ouvre la ligne au-dessus du titre. Le logo n'est pas stocké dans ce dépôt public :
`make_logo_assets.py <logo.png>` en crée les versions blanches et marine (`logo_navy.png`, accueil du design A) dans
`out/brand/` (ignoré par git), en recolorant seulement les formes du logo d'origine. Sans ces fichiers, les fonds reprennent l'icône et le texte d'origine.

## Régénérer

0. Versions blanches et marine du logo (une fois) :
   ```bash
   python make_logo_assets.py <logo.png>
   ```
1. Rendre les fonds de page (Chromium via Playwright) :
   ```bash
   python -c "import design; [open(f'out/bg_{p}.html','w').write(design.page_html(p)) for p in design.PAGES]"
   ```
   ```bash
   node tools/render_backgrounds.js out/bg_home.html out/bg_home.png out/bg_overview.html out/bg_overview.png out/bg_chars.html out/bg_chars.png out/bg_rl.html out/bg_rl.png out/bg_cpk.html out/bg_cpk.png out/bg_rl_details.html out/bg_rl_details.png out/bg_trend.html out/bg_trend.png
   ```
2. Appliquer le design au `.pbix` V2 enregistré par Power BI Desktop (format PBIR) :
   ```bash
   PBI_VISUAL_SCHEMA_DIR=<node_modules>/@microsoft/powerbi-core-visual-schema/data python restyle.py <V2.pbix>
   ```
3. Ajouter la page 3 au `.pbix` V3 enregistré par Power BI Desktop :
   ```bash
   PBI_VISUAL_SCHEMA_DIR=<node_modules>/@microsoft/powerbi-core-visual-schema/data python add_reaction_limits.py <V3.pbix> --range 2025-01-01 2030-01-01
   ```
4. Ajouter la page d'accueil et la page Cpk au `.pbix` qui contient les pages 1 à 3 :
   ```bash
   PBI_VISUAL_SCHEMA_DIR=<node_modules>/@microsoft/powerbi-core-visual-schema/data python add_home_and_cpk.py <V8.pbix> --range 2026-01-01 2026-02-01
   ```
5. Appliquer les retours client (V10 : Overview, filtre de période) au `.pbix` V9, après l'étape 1 :
   ```bash
   PBI_VISUAL_SCHEMA_DIR=<node_modules>/@microsoft/powerbi-core-visual-schema/data python add_period_filter.py <V9.pbix> --range 2026-01-01 2026-02-01
   ```
6. Ajouter la page 5 « Trend chart » au `.pbix` V10, après l'étape 1 :
   ```bash
   PBI_VISUAL_SCHEMA_DIR=<node_modules>/@microsoft/powerbi-core-visual-schema/data python add_trend_page.py <V10.pbix> --range 2026-01-01 2026-02-01
   ```
7. Page d'accueil sans bandeau de navigation, dans le `.pbix` V11, après l'étape 1 (modèle et données gardés) :
   ```bash
   PBI_VISUAL_SCHEMA_DIR=<node_modules>/@microsoft/powerbi-core-visual-schema/data python update_home_page.py <V11.pbix>
   ```
8. Remplacer seulement les fonds de page d'un `.pbix`, sans toucher au modèle, aux données ni aux visuels :
   ```bash
   PBI_VISUAL_SCHEMA_DIR=<node_modules>/@microsoft/powerbi-core-visual-schema/data python update_backgrounds.py <V4.pbix>
   ```

9. Design A (modèles OPmobility), après l'étape 0 : rendre ses fonds de page, puis l'appliquer au `.pbix` du
   rapport (modèle et données gardés). Le fond d'Overview a déjà la mise en page V13 : enchaîner avec l'étape 10.
   ```bash
   python -c "import design_a as A; [open(f'out/bg_a_{p}.html','w').write(A.render_html(p)) for p in A.D.PAGES]"
   ```
   ```bash
   node tools/render_backgrounds.js out/bg_a_home.html out/bg_a_home.png out/bg_a_overview.html out/bg_a_overview.png out/bg_a_chars.html out/bg_a_chars.png out/bg_a_rl.html out/bg_a_rl.png out/bg_a_cpk.html out/bg_a_cpk.png out/bg_a_rl_details.html out/bg_a_rl_details.png out/bg_a_trend.html out/bg_a_trend.png out/bg_a_fails.html out/bg_a_fails.png
   ```
   ```bash
   PBI_VISUAL_SCHEMA_DIR=<node_modules>/@microsoft/powerbi-core-visual-schema/data python apply_design_a.py "<Plant visual management dashboard.pbix>"
   ```

10. Chiffres clés d'Overview et page « Failure breakdown » (V13), après l'étape 9 (fonds `bg_a_*` rendus, dont
    `bg_a_fails`) :
    ```bash
    PBI_VISUAL_SCHEMA_DIR=<node_modules>/@microsoft/powerbi-core-visual-schema/data python add_overview_figures.py "<Plant visual management dashboard A.pbix>" --range 2026-11-01 2026-12-01
    ```

11. Design Relief, sur le `.pbix` V14 (design A, après l'étape 10) : rendre ses fonds de page, puis l'appliquer :
    ```bash
    python -c "import design_r as R; [open(f'out/bg_r_{p}.html','w').write(R.render_html(p)) for p in R.D.PAGES]"
    ```
    ```bash
    node tools/render_backgrounds.js out/bg_r_home.html out/bg_r_home.png out/bg_r_overview.html out/bg_r_overview.png out/bg_r_chars.html out/bg_r_chars.png out/bg_r_rl.html out/bg_r_rl.png out/bg_r_rl_details.html out/bg_r_rl_details.png out/bg_r_cpk.html out/bg_r_cpk.png out/bg_r_trend.html out/bg_r_trend.png out/bg_r_fails.html out/bg_r_fails.png
    ```
    ```bash
    PBI_VISUAL_SCHEMA_DIR=<node_modules>/@microsoft/powerbi-core-visual-schema/data python apply_design_r.py "<V14.pbix>"
    ```

12. Le cumul partout et tous les filtres sur toutes les pages (V15), sur le `.pbix` Relief :
    ```bash
    PBI_VISUAL_SCHEMA_DIR=<node_modules>/@microsoft/powerbi-core-visual-schema/data python add_cumulative.py "<Relief.pbix>" --range 2026-11-01 2026-12-01
    ```

13. Page d'accueil Relief (V16), sur un rapport Relief (`.pbix` ou `.pbit`) :
    ```bash
    python -c "import design_r as R; open('out/bg_r_home.html','w').write(R.render_html('home'))"
    ```
    ```bash
    node tools/render_backgrounds.js out/bg_r_home.html out/bg_r_home.png
    ```
    ```bash
    PBI_VISUAL_SCHEMA_DIR=<node_modules>/@microsoft/powerbi-core-visual-schema/data python update_home_r.py "<Plant visual management dashboard V15.pbit>"
    ```

14. Overview avec les chiffres clés en haut et filtres centrés (V17), sur un rapport Relief, après le rendu des fonds
    Relief (étape 11) :
    ```bash
    PBI_VISUAL_SCHEMA_DIR=<node_modules>/@microsoft/powerbi-core-visual-schema/data python update_layout_r.py "<V16.pbix>"
    ```

15. Retours du 26-27/11 (V20), sur le `.pbix` Relief, après le rendu des fonds Relief (étape 11) :
    ```bash
    PBI_VISUAL_SCHEMA_DIR=<node_modules>/@microsoft/powerbi-core-visual-schema/data python update_filters.py "<Relief.pbix>" --range 2026-11-01 2026-12-01
    ```

16. Rappel de la sélection dans More filters (V21), sur le `.pbix` V20 :
    ```bash
    PBI_VISUAL_SCHEMA_DIR=<node_modules>/@microsoft/powerbi-core-visual-schema/data python add_selection_reminders.py "<V20.pbix>" --range 2026-11-01 2026-12-01
    ```

17. Récapitulatif des autres filtres dans More filters (V22), sur le `.pbix` ou le `.pbit` V21 :
    ```bash
    PBI_VISUAL_SCHEMA_DIR=<node_modules>/@microsoft/powerbi-core-visual-schema/data python add_filter_recap.py "<V21.pbix>" --range 2026-11-01 2026-12-01
    ```

18. Pages Trial synthesis (V23 à V29 ; environnements et champs de la data product : `ENVIRONMENTS` dans
    `v2/build_template.py`), sur le `.pbix` V22 ou plus récent (V29 : sur le `.pbix` V28), après le rendu de leurs
    fonds :
    ```bash
    python -c "import design_r as R; [open(f'out/bg_r_{p}.html','w').write(R.render_html(p)) for p in R.TS_PAGES]"
    ```
    ```bash
    node tools/render_backgrounds.js out/bg_r_ts_home.html out/bg_r_ts_home.png out/bg_r_ts_summary.html out/bg_r_ts_summary.png
    ```
    ```bash
    PBI_VISUAL_SCHEMA_DIR=<node_modules>/@microsoft/powerbi-core-visual-schema/data python add_trial_pages.py "<V28.pbix>" --range 2026-11-01 2026-12-01
    ```

19. Objectif de Cpk depuis la méthode (V52), sur le `.pbix` V51 (Python avec pbixray et Pillow, SDK .NET 8, Chromium
    via Playwright, accès à Google Fonts) :
    ```bash
    python -I cpk_goal_from_method.py "<V51.pbix>" "out/Plant visual management dashboard V52.pbit"
    ```

20. Heures des courbes et Cpk comme QDA (V53), sur le `.pbix` V52 enregistré (Python avec pbixray, SDK .NET 8) :
    ```bash
    python -I qda_time_and_cpk.py "<V52.pbix>" "out/Plant visual management dashboard V53.pbit"
    ```

21. Tableau des Cpk trié selon le filtre Status (V54), sur le `.pbix` V53 enregistré (Python avec pbixray, SDK
    .NET 8) :
    ```bash
    python -I cpk_detail_sort.py "<V53.pbix>" "out/Plant visual management dashboard V54.pbit"
    ```

22. Filtres Plant et Date des pages Trial (V55), sur le `.pbix` V54 enregistré (Python avec pbixray et Pillow, SDK
    .NET 8, Chromium via Playwright, accès à Google Fonts) :
    ```bash
    python -I trial_plant_date.py "<V54.pbix>" "out/Plant visual management dashboard V55.pbit"
    ```

23. Mise en page de Trial Overview (V56), sur le `.pbix` V55 enregistré ou sur le `.pbit` V55 (Python avec pbixray et
    Pillow, SDK .NET 8 avec un `.pbix`, Chromium via Playwright, accès à Google Fonts) :
    ```bash
    python -I trial_overview_layout.py "<V55.pbix>" "out/Plant visual management dashboard V56.pbit"
    ```

24. Colonnes des tableaux Trial (V57), sur le `.pbix` V56 enregistré ou sur le `.pbit` V56 (Python avec pbixray et
    Pillow, SDK .NET 8 avec un `.pbix`) :
    ```bash
    python -I trial_table_columns.py "<V56.pbix>" "out/Plant visual management dashboard V57.pbit"
    ```

25. Écart-type et courbe de Gauss des pages Trial (V58), sur le `.pbix` V57 enregistré ou sur le `.pbit` V57 (Python
    avec pbixray et Pillow, SDK .NET 8) :
    ```bash
    python -I trial_sigma_gauss.py "<V57.pbix>" "out/Plant visual management dashboard V58.pbit"
    ```
26. Deux décimales, graphique Measurements et nom du rapport (V59), sur le `.pbix` V58 enregistré ou sur le `.pbit`
    V58 (Python avec pbixray et Pillow, SDK .NET 8, Chromium, catalogue des visuels Power BI) :
    ```bash
    PBI_VISUAL_SCHEMA_DIR=<node_modules>/@microsoft/powerbi-core-visual-schema/data python -I two_decimals_labels_name.py "<V58.pbix>" "out/QDA Visual Management V59.pbit"
    ```
27. Cpk avec les valeurs sans statut, date des dernières données et « trial values » (V60), sur le `.pbix` V59
    enregistré ou sur le `.pbit` V59 (Python avec pbixray, SDK .NET 8, catalogue des visuels Power BI) :
    ```bash
    PBI_VISUAL_SCHEMA_DIR=<node_modules>/@microsoft/powerbi-core-visual-schema/data python -I cpk_not_evaluated.py "<V59.pbix>" "out/QDA Visual Management V60.pbit"
    ```
28. « Cpk pass % » à 0 % et numéro de ligne du tableau des Cpk (V61), sur le `.pbix` V60 enregistré ou sur le
    `.pbit` V60 (Python avec pbixray, SDK .NET 8, catalogue des visuels Power BI) :
    ```bash
    PBI_VISUAL_SCHEMA_DIR=<node_modules>/@microsoft/powerbi-core-visual-schema/data python -I cpk_pass_rank_fix.py "<V60.pbix>" "out/QDA Visual Management V61.pbit"
    ```

`restyle.py` vérifie chaque propriété de mise en forme écrite contre le catalogue officiel des visuels Power BI
(`@microsoft/powerbi-core-visual-schema`). Il vérifie aussi que chaque visuel ciblé par un signet existe toujours.
La géométrie est définie une seule fois, dans `design.py`, et partagée par le fond de page et les visuels.

## Variante Power Query (pour comparer)

`build_pq_template.py` produit `out/Quality_Dashboard_V3_PQ.pbit`, avec le même rapport et les mêmes mesures.
La requête Quality Tracker ne contient plus de SQL écrit à la main : elle lit la table avec le navigateur
Databricks, et chaque règle de la version SQL devient une étape Power Query.

| Étapes | Rôle |
|---|---|
| `Keep 20 columns`, `Filter period`, `Sort rows` | Power Query les traduit lui-même en requête Databricks (*query folding*). Sans cela, chaque actualisation téléchargerait toute la table. |
| `Stop folding` | Tout ce qui suit est calculé par Power BI, et non par Databricks. |
| `Add Month` … `Add RL USL` | Les mêmes règles que la requête SQL, une étape par règle. |

Différences de modèle :
- `Inspection ID` est un texte (*clé ordre-plan-indice | test | date-heure*), alors que la version SQL le réduit à un
  entier avec `xxhash64` ;
- le rapport V3 n'a ni pages Cpk et Trend chart ni filtre de période, donc les colonnes faites pour elles
  (*Cpk sums*, `Measured Value`, `Measured At`, `Period Key`) ne sont pas calculées.

Les noms des autres colonnes ne changent pas : le rapport n'est pas modifié.

```bash
python build_pq_template.py <V3.pbix> --range 2025-01-01 2030-01-01
```

Le script reconstruit le modèle et le valide avec la bibliothèque Microsoft Tabular Object Model. Il vérifie aussi
que chaque champ utilisé par le rapport existe dans le modèle. `--range` préremplit `RangeStart` et `RangeEnd`.
