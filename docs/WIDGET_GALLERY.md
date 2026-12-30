# Galerie de widgets · plan

Référence principale : [goo-shell](https://github.com/exoxeph/goo-shell), extension
`deskwidgets@local` (galerie, catalogue, widgets intégrés) et `goocat@local` (le chat).
AsciiWm garde sa pile GTK4/Cairo et ses cartes `Card` ; rien n'est copié depuis GNOME Shell.

## 1. Ce que fait goo-shell

- Galerie en surimpression modale, centrée (largeur max 960 px, hauteur max 652 px), fond
  assombri, ouverte depuis une carte ou le bouton du tableau de bord ; fermeture par Échap
  ou clic à l'extérieur.
- Colonne gauche : catalogue des widgets installés avec une icône, un compteur de copies
  et le widget sélectionné. Colonne droite : aperçu réel, tailles, réglages, actions.
- Catalogue intégré + dossier utilisateur `~/.local/share/goo-shell/widgets` ; chaque
  widget est un dossier avec `widget.json` (API 1) et `widget.js` (module) ou `run` (texte).
- Manifeste : `id`, `name`, `icon`, `kind`, `sizes` (`small` 208 px, `medium`/`large` 432 px),
  jusqu'à 6 réglages booléens ou textuels ; limite 16 Kio pour le manifeste, 256 Kio pour
  l'entrée.
- Même widget ajouté plusieurs fois (chacun sa position et ses réglages), choix de la
  copie, taille et réglages puis **Apply** ou **Remove** ; **Move widgets** pour déplacer,
  **Done** pour verrouiller.
- Confiance : le manifeste et l'entrée sont hachés (SHA-256) ; toute modification redemande
  une approbation (**Review / Allow and preview / Retry / Remove**). Les aperçus ne doivent
  avoir aucun effet de bord.
- Widgets intégrés : horloge, calendrier, météo, musique, notes, GitHub, système, Wi-Fi,
  mises à jour, pelote de laine, lit, boîte, fenêtre, griffoir, gamelle.

## 2. Galerie AsciiWm proposée

### Interface

- Nouvelle couche `awm-gallery` (`widgets/gallery.py`), ouverte par `awmw gallery` et par
  une entrée du sélecteur `awmw pick` / du menu de la barre. Elle s'affiche au centre de
  la vue, fond assombri, et ne bloque pas la session : Échap, clic extérieur ou `[x]`
  ferment la galerie.
- Disposition en deux colonnes : liste à gauche (icône dot-matrix, nom, badge « intégré »
  ou « utilisateur », nombre de copies) ; à droite l'aperçu de la carte à sa taille réelle
  réduite pour tenir dans le cadre, le sélecteur de taille (Small / Medium / Large), le
  nombre de copies, les réglages repliables et les actions.
- Actions : **+ Ajouter** / **+ Ajouter une copie**, **Appliquer** sur une copie
  existante, **Retirer**, **Déplacer les widgets** (glisser la carte, aimantage 16 px,
  **Terminé** pour verrouiller), **Réglages**.
- Accessibilité clavier : flèches gauche/droite pour le catalogue, Entrée pour ajouter,
  Tab entre taille, réglages et actions, Échap pour fermer.

### Catalogue et manifeste

- Fichier `lib/widget_catalog.py` : scanne les widgets intégrés (registre `WIDGET_NAMES`,
  `WIDGET_TITLES`, `WIDGET_SIZES`) et le dossier utilisateur
  `~/.local/share/asciiwm/widgets/<id>/widget.json`.
- Manifeste API 1 adapté à AsciiWm :
  `api`, `id` (minuscules, chiffres, tirets), `name`, `icon` (symbole `dotmatrix`),
  `kind` (`card` en Python ou `text` avec script `run`), `sizes` (`small`, `medium`,
  `large` — largeurs 208 / 432 / 432 comme goo-shell, hauteur mesurée ou déclarée),
  `entry` (`widget.py` ou `run`), `settings` (6 max, booléen ou texte).
- `sizes` accepte une liste (`["small", "medium"]`) ou un objet avec hauteur déclarée
  (`{"small": {"height": 140}}`) ; la largeur est fixée à 208 / 432 / 432 px et une
  hauteur absente (`null`) est mesurée par la galerie.
- Les widgets intégrés gardent leurs scripts actuels ; le manifeste est généré depuis le
  registre pour éviter deux sources de vérité. Les widgets utilisateur sont lancés comme
  processus séparés avec `WIDGET_SIZE` et `WIDGET_SETTINGS` (JSON) dans l'environnement,
  comme le `run` texte de goo-shell.
- Empreinte SHA-256 de `widget.json` + entrée stockée dans l'état ; toute modification
  redemande l'approbation dans une étape **Confiance** (avertissement : le code lit les
  fichiers et lance des commandes avec vos droits). Un widget refusé reste listé avec
  **Examiner / Réessayer / Retirer**.

### État et intégration

- `widgets.json` dans `~/.local/state/awm/` : `version` (1), `order` (identifiants des
  copies), `moving` (booléen) et `copies` (`id`, `type`, `size`, `position`, `settings`).
  Les identifiants sont stables (`awm-<type>-<n>`) et ne sont jamais réutilisés ; un
  fichier corrompu est mis de côté (`widgets.json.broken-*`). Les copies ouvertes par
  `awmw open` sont adoptées au premier scan de la galerie. Le placement passe par les
  messages IPC existants (`move`, `resize`, `focus`) ; à l'ouverture de la galerie et à
  la fermeture d'un widget, les positions réelles sont reportées dans `widgets.json`.
- Ajout, copie, Apply/Remove : **+ Add** crée la première copie ou **+ Add copy** une
  nouvelle copie avec la taille et les réglages du formulaire ; **Apply** enregistre
  taille et réglages de la copie choisie puis relance uniquement son processus (fermeture
  de la seule fenêtre concernée, `WIDGET_SIZE`, `WIDGET_SETTINGS` et `WIDGET_APP_ID`
  passés par l'environnement) ; **Remove** ferme cette copie et la retire du fichier.
  Les petits widgets (`map`, `jump`, `mission`, `settings`) sont des couches uniques et
  ne peuvent pas être copiés. Les widgets utilisateur enregistrent leur copie et leurs
  réglages, mais ne sont pas lancés avant l'étape 5 (approbation par empreinte).
- L'aperçu instancie la carte dans un cadre borné avec un état « preview » (pas de
  réseau, pas d'écriture, pas d'IPC) ; un échec affiche l'erreur sans fermer la galerie.
- Un widget déjà ouvert peut recevoir une nouvelle taille ou des réglages par
  `awmw restart` ou message IPC ; les copies multiples ont des identifiants stables
  (`awm-<type>-<n>`) pour que le compositeur les distingue.
- Fichiers : `lib/widget_catalog.py` (catalogue et manifestes), `lib/widget_gallery.py`
  (modèle testable sans GTK : lignes, copies, sélection, tailles, cadrage de l'aperçu),
  `widgets/gallery.py` (couche `awm-gallery`), `lib/widget_tools.py` (`LAYERS`,
  `awmw gallery`, `awmw pick`, aide), `widgets/bar.py` (bouton `GAL`), tests
  `tests/test_widget_catalog.py` et `tests/test_widget_gallery.py`.

### Phases

1. **Socle (fait)** : `lib/widget_catalog.py` — manifeste API 1 généré depuis le registre
   pour les 36 widgets actuels, scan des intégrés + dossiers utilisateur
   `widgets/<id>/widget.json`, validation (16 Kio / 256 Kio, 6 réglages max), empreinte
   SHA-256 de `widget.json` + entrée ; `tests/test_widget_catalog.py` sans GTK.
2. **Galerie lisible (fait)** : couche `awm-gallery` (`widgets/gallery.py`) centrée sur fond
   assombri, ouverte par `awmw gallery`, une entrée d'`awmw pick` et le bouton `GAL` de la
   barre, et intégrée dans Réglages > Widgets (le panneau `GalleryPanel` remplace la liste
   de widgets ; la page s'élargit pour l'afficher) ; liste des widgets intégrés et
   utilisateur (icône, nom, badge, copies), aperçu réel en lecture seule dans un cadre
   borné (jamais agrandi) : les données du widget via `lib/widget_preview.py` (heure,
   météo, notes, batterie, fenêtres…), lues hors du fil GTK et rafraîchies par timer ;
   tests `tests/test_widget_preview.py` ; les widgets utilisateur ne sont jamais lancés.
   Tailles Small / Medium / Large, fermeture
   par Échap, clic extérieur ou `[x]`, navigation aux flèches ; `tests/test_widget_gallery.py`.
3. **Ajout et copies (fait)** : ajout, ajout d'une copie, Apply/Remove, persistance des
   réglages et positions dans `widgets.json`, relance de la seule copie concernée ;
   `WIDGET_SIZE`, `WIDGET_SETTINGS` et `WIDGET_APP_ID` dans l'environnement, `Card` lit
   la taille et l'identifiant ; sélecteur de copies et panneau Réglages repliable.
4. **Déplacement (fait)** : bouton **Move widgets** dans la galerie (surimpression et
   Réglages > Widgets) ; le panneau devient un plateau de déplacement : rectangles des
   copies à l'échelle de la vue (positions réelles si le widget est ouvert, sinon
   position enregistrée ou repli au centre), cadre pointillé de la vue, glisser-déposer
   à la souris, aimantage sur grille de 16 px et sur les bords/centres des autres cartes
   et de la vue (seuil 16 px, lignes guides), positions affichées pendant le glisser.
   Chaque fin de glisser enregistre la position dans `widgets.json`
   (`moving: true`) ; **Done** (ou Échap / clic extérieur / fermeture de Réglages)
   verrouille (`moving: false`), sauvegarde et envoie `move` par IPC à chaque copie
   ouverte ; un drapeau `moving` resté vrai après un plantage est remis à faux à
   l'ouverture. Modèle et géométrie dans `lib/widget_gallery.py` (`canvas_rect`,
   `move_scene`, `board_transform`, `snap_position`, méthodes `start_move`/`move_to`/
   `finish_move`), IPC dans `lib/widget_tools.py` (`gallery_move_apply`), tests dans
   `tests/test_widget_gallery.py`.
5. **Confiance et widgets utilisateur** : approbation par empreinte, exécution `run`,
   erreurs et réessai, aperçu sans effet de bord.
6. **Finition** : tri, recherche, thème/palette, accessibilité, documentation.

## 3. Amélioration et ajout de widgets (inspiration goo-shell)

| Widget | État AsciiWm | Ce que goo-shell apporte | Proposition |
| --- | --- | --- | --- |
| Horloge | `clock` | tailles, fuseau, date, rendu dot-matrix | tailles Small/Medium/Large, secondes optionnelles, format 12/24 h |
| Calendrier | `calendar` (J-avant date) | mois complet, aujourd'hui, agenda | vue mois + aujourd'hui + événements locaux simples |
| Météo | `weather` | lieu, conditions, prévisions horaires, taille | icône géante fait (voir §5) ; heures 4 suivantes et « ressenti » déjà là, ajouter thème jour/nuit |
| Musique | `media` | pochettes, contrôles, réactions | contrôles lecture + titre/artiste plus lisibles, mode compact |
| Système | `sysmon`, `thermal` | anneaux et sparklines LED | jauges dot-matrix CPU/RAM/GPU/batterie, seuils colorés |
| Wi-Fi | `wifi` | état, réseau actif, signal | anneau de signal et réseau actif dans la barre |
| Mises à jour | `updates` | nombre, liste, actualisation | badge nombre + prochaine vérification |
| Notes / tableau | `notes`, `todo` | tableau de notes et d'agents | notes collantes (« sticky ») indépendantes, épinglables |
| GitHub | absent | activité, branches, PR | widget **Code** : derniers commits/PR via `gh` ou API, cache local |
| Pelote | absent | jouet interactif pour le chat | widget **Yarn** : balle que le chat pousse et poursuit |
| Meubles | absents | lit, boîte, fenêtre, griffoir, gamelle | lieux du chat (voir §4) : le chat y dort, mange, grimpe |
| Focus / minuteur | `focus`, `stopwatch` | sablier dot-matrix | sablier LED dans `focus`, anneau de progression |
| Presse-papiers / OCR | `clipboard`, `ocr` | historique, favoris | déjà couvert ; ajouter taille et réglages dans la galerie |

Priorités :

- **P0** (avec la galerie) : tailles et réglages pour tous les widgets existants ;
  météo agrandie ; chat Ink ; polissage horloge/calendrier/météo.
- **P1** : `code` (GitHub), `sticky`, `yarn`, heure par heure météo, sablier `focus`.
- **P2** : interactions avec les widgets (météo = il regarde par la fenêtre, musique = il
  se balance, Wi-Fi/mises à jour = il renifle, GitHub = il s'assoit sur la carte) ; les
  meubles et la pelote du chat sont faits (§4).

Chaque ajout suit le même contrat : `widget.json`, carte `Card`, test sans GTK quand le
modèle est séparé, taille dans `WIDGET_SIZES`, titre dans `WIDGET_TITLES`.

## 4. Chat Ink importé

- `lib/widgets/goocat.py` : portage Python du modèle de goo-shell (`draw.js`, `moves.js`,
  `house.js`, `size.js`, `perch.js`, `day.js`) — géométrie « goo » par champ de distance,
  contours marching squares, contours vectoriels, yeux et effets, déplacements (stretch,
  dash, roulade, toilettage, pétrissage, sieste…), journée déterministe
  (dormir, manger, explorer, se reposer, jouer), humeurs et rythme des petites actions.
- `lib/widgets/cat.py` : carte AsciiWm `Cat` (`awmw open cat`), dimensions 500×416. Dessin
  Cairo dans la carte, animation 30 i/s seulement pendant un mouvement. Clic sur Ink =
  caresse (ou réveil), appui long = bond, molette = roulade, le pointer guide le regard.
  Clic sur un meuble = Ink s'y rend et agit (lit : dodo/pétrissage, boîte : dodo ou
  guet, fenêtre : il s'allonge sur le rebord et regarde dehors, griffoir : il griffe,
  gamelle : il mange) ; cliquer le meuble où il est déjà rejoue l'action. Clic sur la
  pelote = il la pousse, la poursuit et bondit dessus. La journée choisit le lieu
  (dormir au lit, manger à la gamelle, sinon un lieu aimé par la phase).
- Importé : Ink (pelage sombre, contour clair), la journée, les mouvements, les cinq
  meubles (lit, boîte, fenêtre, griffoir, gamelle) et la pelote avec leurs interactions.
  Non importé : les déplacements entre widgets GNOME, les réactions à la
  météo/musique/GitHub et le menu contextuel.
- Licence : goo-shell est GPL-3.0-or-later comme AsciiWm ; attribution dans `NOTICE` et
  en-tête SPDX dans `goocat.py`.

## 5. Icône météo dot-matrix agrandie

matrix-desktop n'a pas de widget météo : son inspiration utile est son horloge/glyphe
LED en gros points ronds (grille d'environ 25×25, 489 LED, glyphes plein cadre). La météo
AsciiWm passe donc :

- de 34 px à **112 px** pour l'icône du temps actuel, avec une grille dédiée **19×19**
  (points plus fins que la grille UI 13×13, rendu LED dense) ;
- prévisions de 18 px à **24 px** ;
- carte de `352×356` à **408×432**, température et textes empilés à droite de la grande
  icône pour garder une lecture claire ;
- `LedIcon` et `draw_icon` acceptent maintenant une grille optionnelle (`grid=`), sans
  changer les icônes existantes.

Vérifier dans le compositeur imbriqué : `awmw open weather` (ou depuis la barre), taper
une ville, contrôler que la carte ne déborde pas et que les 5 jours restent lisibles.
