# Anki EDN Installer & Assistant

Extension tout-en-un pour installer, configurer, personnaliser et utiliser le paquet **Anki EDN** au quotidien sans réglage complexe.

> **Sauvegarde recommandée** : avant toute configuration initiale ou manipulation massive, réalisez une sauvegarde de votre collection (`Fichier > Créer une sauvegarde` ou `Fichier > Exporter > Collection Anki (.colpkg)`).

---

## Démarrage rapide en 30 secondes

1. Installez l'extension via AnkiWeb (code `1167004460`) et redémarrez Anki : l'assistant vous guide étape par étape.
2. Appuyez sur `Ctrl + Alt + U` depuis le menu principal (ou cliquez sur **Débloquer un item étudié** sur l'écran d'accueil) pour libérer votre premier item selon votre palier, ou cliquez sur **Générateur de paquets filtrés** (`Ctrl + Alt + F`) à côté pour organiser vos révisions par matière.
3. Ouvrez `Anki EDN > Paramètres EDN...` pour personnaliser l'affichage des cartes, les drapeaux virtuels et la protection automatique.

---

## Toutes les fonctionnalités

### 1. Assistant d'installation guidé & suivi post-mise à jour
- **Synchronisation AnkiWeb préalable** pour sécuriser votre collection avant les réglages.
- **Installation automatique en 1 clic** des 5 greffons essentiels : *AnkiCollab* (`1957538407`), *Lier les Cartes* (`445658251`), *EDN Stat* (`1674438508`), *BetterSearch* (`1052724801`), *Symbols As You Type* (`2040501954`).
- **Abonnement AnkiCollab automatique** dès la connexion au compte (`mango-may-georgia-eleven-moon-orange`).
- **Préréglage « Anki EDN »** : 50 nouvelles cartes/jour, révisions illimitées (`9999`), FSRS activé (rétention 88 %), enfouissement des cartes sœurs et seuil Leech à 12 échecs avec suspension automatique. Les préréglages FSRS existants sont automatiquement détectés et préservés par défaut (et les anciens préréglages ne sont jamais supprimés).
- **Réparation et alignement NID intégrés** : rétablit automatiquement les identifiants des cartes liées dès la fin du téléchargement sans altérer vos intervalles FSRS.
- **Suivi post-mise à jour** : détecte après synchronisation les nouvelles cartes suspendues dans les items déjà travaillés (`EDN::item-*`) et les cartes apprises modifiées (`tag:MAJ::*`).

### 2. Déblocage progressif d'un item étudié (`Ctrl + Alt + U`)
Accessible depuis l'écran d'accueil, le menu **Anki EDN**, le générateur de paquets filtrés ou via `Ctrl + Alt + U` (sur le menu principal) :
- **Recherche rapide** par numéro ou intitulé d'item (ex. `145` ou `Endocardite`).
- **3 paliers** : *Essentiel (Cartes Sommaires + Rang A)*, *Rang A complet*, *Item complet (Rang A + Rang B)*.
- **Tri intelligent & Learn Now** : ordonne les nouvelles cartes (*Sommaire -> Définitions & Sémiologie -> Examens complémentaires -> Thérapeutique & Scores*) avec option de mise en file d'apprentissage immédiate.
- **Mode « Trier sans débloquer » / « Learn Now sans débloquer »** : réordonne (et lance si souhaité) les nouvelles cartes déjà désuspendues d'un item sans débloquer de nouvelles cartes.

### 3. Générateur hiérarchique de paquets filtrés & ECOS (`Ctrl + Alt + F`)
- Accessible depuis le bouton **Générateur de paquets filtrés** sur l'écran d'accueil (à côté de **Débloquer un item étudié**), le menu **Anki EDN** ou `Ctrl + Alt + F`.
- Navigation dans les **367 items EDN** par spécialité et par item, plus une section dédiée aux **ECOS (`EDN::SDD`)** épinglée en tête d'arborescence.
- **Portée configurable** : *Volet matière de l'item seul (Recommandé)* vs *Item complet*, avec réglage du **seuil minimal de rattachement matière (%)**.
- **Contrôles complets** : filtre *Sélection uniquement* avec ordonnancement prioritaire des matières de haut en bas (glisser-déposer ou boutons *Monter* / *Descendre*) pour maîtriser l'attribution des cartes multi-taggées, mode d'ordre **Tri intelligent** (*Sommaire -> Définitions & Sémiologie -> Examens complémentaires -> Thérapeutique & Scores*, préservé lors des régénérations et de la révision ordonnée sans altérer les échéances FSRS), case *Rééchelonner selon les réponses (FSRS actif)* et bouton **Supprimer l'arborescence**.
- **Boutons rapides sur l'écran d'aperçu** : *Voir dans l'explorateur*, *Dé-suspendre rangs A*, *Dé-suspendre tout*, *Tri intelligent* (réordonne sur place les cartes du paquet sans forcer Learn Now) et *Tri intelligent + Learn Now* (chaque sous-élément de l'encadré « Actions rapides EDN » est désactivable individuellement dans `Paramètres EDN > Outils & Maintenance`).
- **Accès direct depuis la roue de réglage (`Roue de réglage > Anki EDN`)** : ouvre le générateur, régénère ou vide tous les paquets (ou une matière ciblée), lance la révision ordonnée, supprime l'arborescence ou accède aux actions rapides d'un item (dont *Tri intelligent*) directement depuis l'écran d'accueil.
- **Révision ordonnée (item par item, facilité décroissante ou tri intelligent)** : choix du critère de tri des items dans l'écran principal et en révision ordonnée (**Numéro**, **Cartes dues ↓**, **Part due / désuspendues ↓** pour cibler le retard réel indépendamment de la taille de l'item, ou **Part due / total ↓**), bascule rapide *Tri intelligent des cartes* sur l'aperçu matière/racine, quantifie chaque item sur l'ensemble de ses sous-parties tout en triant au sein de l'item (*Généralités* puis sous-items), préserve `Ctrl+Z` (annulation native sans saut d'item), se lance ou se reprend via `Ctrl + Alt + G`, et propose les actions *Passer l'item* (`Alt + Droite`) et *Passer la matière* (`Alt + Maj + Droite`) dans le menu contextuel du Reviewer (avec affichage du raccourci actif) et au clavier en révision comme sur l'aperçu.

### 4. Protection des champs & menus contextuels
- **Protection automatique des champs modifiés** : appose `AnkiCollab_Protect::<Champ>` dès que vous modifiez un champ localement (bouton **Protéger maintenant les champs modifiés** pour un scan immédiat).
- **Menus contextuels (Explorateur & Révision)** :
  - *Anki EDN : Protéger les champs de ces cartes* (Explorateur) ;
  - *Anki EDN : Accepter les mises à jour du paquet pour ces cartes* (Explorateur et Révision) pour lever la protection et ré-accepter les mises à jour officielles.

### 5. Paramètres EDN (4 sections en barre latérale) & Stabilité
- **Add-ons** : gestionnaire des greffons essentiels et recommandés (avec descriptions détaillées et liens AnkiWeb) et activation/désactivation directe.
- **Outils & Maintenance** : gestion multi-fenêtres indépendante (*Browser*, *Ajouter*, *Édition en cours*), affichage de l'outil *Débloquer un item étudié*, protection automatique des champs modifiés (AnkiCollab), rappel FSRS adaptatif, outils de rédaction (puce automatique et bouton **Symboles**) et réparation manuelle des NID.
- **Réglages Cartes** : barre de rang personnalisable en RGB (A/B/C), pictogrammes de spécialité (PC/mobile), étoiles « tombé » (max 3 étoiles avec infobulle des annales, PC/mobile), infobulles natives au survol des symboles (`☐`, `◊`, `PDCB`...), encadrement par drapeau, drapeaux virtuels personnalisables (nouvelles cartes, suspendues, Leech après N échecs — défaut 7), double drapeau (50 % virtuel / 50 % réel en révision et dans les aperçus), formatage visuel automatique (sauts de ligne, majuscules, nettoyage copier-coller).
- **Lier les cartes** : lien miroir au collage de NID, description contextuelle intelligente, suggestions automatiques et masquage des sections secondaires en miniature.
- **Barre latérale (accès permanent)** : configuration des **Raccourcis clavier** (avec détection de conflits) et liens directs **Discord**, **Tutoriel / Site** et **GitHub**.
- **Garde-fous de stabilité** : protection anti-freeze, récupération des fenêtres *Ajouter* bloquées et gestion propre de `Échap`.

---

## Raccourcis clavier

| Raccourci | Action |
| :--- | :--- |
| `Ctrl + Alt + U` | Débloquer un item étudié (Menu principal uniquement — Tri intelligent & Learn Now) |
| `Ctrl + Alt + F` | Ouvrir le générateur hiérarchique de paquets filtrés EDN |
| `Ctrl + Alt + R` | Régénérer tous les paquets filtrés EDN |
| `Ctrl + Shift + E` | Vider tous les paquets filtrés EDN |
| `Ctrl + Alt + G` | Commencer, mettre en pause vers l'aperçu (comme `S`) ou reprendre la révision guidée |
| `Alt + Droite` | Passer l'item courant en révision ordonnée (Révision & Aperçu) |
| `Alt + Maj + Droite` | Passer la matière courante en révision ordonnée (Révision & Aperçu) |

---

## Dépannage express

- **Avant toute synchronisation majeure ou désinstallation** : videz vos paquets filtrés avec `Ctrl + Shift + E`.
- **Réappliquer les réglages du tutoriel** : `Anki EDN > Assistant d'installation & réglages du tuto...` (ne resuspend jamais vos cartes).

---

## Compatibilité & Liens

- **Anki** : 23.10+, 24.x et 25.x+ (Qt6, Windows / macOS / Linux).
- **Documentation web** : [c2su.github.io/Anki_EDN](https://c2su.github.io/Anki_EDN/)
- **Code source** : [github.com/Ficello/Anki_EDN_Installer](https://github.com/Ficello/Anki_EDN_Installer)
