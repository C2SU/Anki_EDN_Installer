# Configuration — Anki EDN Installer & Assistant

Cet add-on installe, configure et maintient l'environnement complet du paquet collaboratif Anki EDN (5 greffons requis, abonnement AnkiCollab automatique dès la connexion, préréglage FSRS, réparation des NID, paquets filtrés, infobulles symboles et protection des champs).

## Paramètres d'installation et du paquet (`config.json`)

- `deck_name` (`chaîne`, par défaut `"Anki EDN"`) : nom du paquet principal AnkiCollab dans votre collection Anki.
- `share_code` (`chaîne`, par défaut `"mango-may-georgia-eleven-moon-orange"`) : code de partage officiel AnkiCollab utilisé pour abonner automatiquement le profil après connexion (et copié dans le presse-papiers en secours).
- `addons` (`liste d'entiers`, par défaut `[1957538407, 1052724801, 2040501954, 1674438508, 445658251]`) : identifiants AnkiWeb des 5 greffons requis à vérifier et installer automatiquement (AnkiCollab, BetterSearch, Symbols As You Type, EDN Stat, Lier les cartes).
- `preset_name` (`chaîne`, par défaut `"Anki EDN"`) : nom du préréglage d'options de révision créé et assigné aux paquets EDN. Si un préréglage FSRS personnalisé ou un paquet déjà étudié est détecté, l'assistant laisse cette option décochée par défaut pour préserver vos paramètres et ne supprime jamais les anciens préréglages.

## Options du préréglage de révision (`options`)

- `options.new_per_day` (`entier`, par défaut `50`) : plafond quotidien de nouvelles cartes par jour appliqué au préréglage `Anki EDN`.
- `options.reviews_per_day` (`entier`, par défaut `9999`) : plafond quotidien de révisions pour ne masquer aucune carte due.
- `options.desired_retention` (`nombre décimal`, par défaut `0.88`) : taux de rétention cible FSRS (valeurs admissibles : `0.70` à `0.97`, recommandé : `0.88`).
- `options.leech_threshold` (`entier`, par défaut `12`) : seuil d'échecs avant qu'une carte soit classée comme sangsue (*leech*), avec action par défaut réglée sur **Suspendre** (`leechAction = 0`).

## Modules fonctionnels (`modules`)

- `modules.fsrs_checker` (`booléen`, par défaut `true`) : active la surveillance périodique de l'optimisation des paramètres FSRS au démarrage d'Anki (rappel standard toutes les 3 semaines, ou 1 semaine si les paramètres étaient déjà optimaux lors du dernier calcul).
- `modules.history` (`booléen`, par défaut `true`) : active la journalisation locale des opérations de l'assistant EDN.

## Préférences visuelles et outils (`edn_card_prefs.json`, modifiables dans `Anki EDN > Paramètres EDN...`)

- `showRankBadge` (`booléen`, défaut `true`) et `rank_color_a`, `rank_color_b`, `rank_color_c` (`chaînes hex`) : barre latérale colorée selon le rang (`Rang A`, `Rang B`, `Rang C`).
- `showSpecialtyIcon` / `showSpecialtyIconMobile` (`booléens`) : affiche les pictogrammes de spécialité sur ordinateur / mobile.
- `showTombeStars` (`booléen`, défaut `true`) / `showTombeStarsMobile` (`booléen`, défaut `false`) / `maxTombeStars` (`entier`, défaut `3`, plage `1` à `20`) : affiche en haut à gauche des cartes (recto et verso) jusqu'à `maxTombeStars` étoiles selon le tag `tombé::X-fois` (sources détaillées dans `Références`).
- `showSymbolTooltips` (`booléen`, défaut `true`) : affiche une infobulle native au survol des symboles et abréviations médicales (`☐`, `◊`, `PDCB`...).
- `auto_bullet_in_editor` (`booléen`, défaut `true`, dans `edn_shared_config.json`) : insère automatiquement une première puce (`<ul><li>...</li></ul>`) dès la première frappe dans les champs de réponse vides en mode Ajout (`Verso` dans Basique, `Description` dans Syndrome et Sémiologie), sans altérer les collages ni les cartes existantes, et nettoie les puces fantômes à l'enregistrement.
- `show_editor_symbols_button` (`booléen`, défaut `true`, dans `edn_shared_config.json`) : affiche le bouton **Symboles** dans la barre d'outils de l'éditeur pour insérer les symboles EDN en 1 clic et découvrir leur raccourci clavier.
- `editor_recent_symbols` (`liste de chaînes`, défaut `[]`, dans `edn_shared_config.json`) : mémorise jusqu'à 6 symboles récemment insérés depuis la palette de l'éditeur.
- `showFlagBorders` (`booléen`), `virtualBlueFlagForNewCards` / `virtualBlueFlagForNewCardsMobile` (`booléens`), `virtual_flag_color_new`, `virtual_flag_color_suspended`, `virtual_flag_color_leech`, `reviewDualFlags`, `previewDualFlags`, `flagAgainEnabled` (`booléen`, défaut `true`), `flagAgainCount` (`entier`, défaut `7`) : encadrement par drapeau, drapeaux virtuels et double drapeau.
- `cleanDuplicateLineBreaks`, `autoLineBreakLinkedCards`, `autoCapitalizeFields`, `autoCapitalizeLinkedCards`, `cleanClipboardFormatting` (`booléens`) : formatage visuel automatique et nettoyage du presse-papiers.
- `enableUnlockItemTool` (`booléen`, défaut `true`) : affiche le bouton **Débloquer un item étudié** sur l'écran d'accueil.
- `filtered_decks_settings.order` (`chaîne ou entier`, défaut `"inherit"`) : ordre des cartes dans les paquets filtrés générés (`"inherit"`, `"smart_sort"` pour le tri intelligent Scaffolding *Sommaire → Définitions & Sémiologie → Examens complémentaires → Thérapeutique & Scores*, `"ease_desc"`, ou entier d'ordre natif Anki).
- `filtered_decks_settings.item_sort_mode` (`chaîne`, défaut `"number"`) : critère de tri des items dans l'écran principal d'Anki et en révision ordonnée (`"number"` : par numéro/ordre alphabétique, `"cards_desc"` : par nombre décroissant de cartes dues, `"ratio_unsuspended"` : par part due / cartes désuspendues décroissante pour cibler le retard réel, `"ratio_total"` : par part due / total de cartes de l'item décroissante).
- `filtered_decks_settings.sort_items_by_cards` (`booléen`, défaut `false`) : indicateur de rétrocompatibilité synchronisé automatiquement avec `item_sort_mode` (`false` pour `"number"`, `true` pour les autres modes).
- `filtered_decks_settings.quick_actions_show_browse` (`booléen`, défaut `true`) : affiche le bouton *Voir dans l'explorateur* dans l'encadré **Actions rapides EDN**.
- `filtered_decks_settings.quick_actions_show_unsuspend_a` (`booléen`, défaut `true`) : affiche le bouton *Dé-suspendre rangs A* dans l'encadré **Actions rapides EDN**.
- `filtered_decks_settings.quick_actions_show_unsuspend_all` (`booléen`, défaut `true`) : affiche le bouton *Dé-suspendre tout* dans l'encadré **Actions rapides EDN**.
- `filtered_decks_settings.quick_actions_show_smart_sort` (`booléen`, défaut `true`) : affiche le bouton *Tri intelligent* (réordonnancement sur place des cartes du paquet filtré sans Learn Now) dans l'encadré **Actions rapides EDN**.
- `filtered_decks_settings.quick_actions_show_scaffold_learn_now` (`booléen`, défaut `true`) : affiche le bouton *Tri intelligent + Learn Now* dans l'encadré **Actions rapides EDN**.
- `filtered_decks_settings.quick_actions_show_ordered_start` (`booléen`, défaut `true`) : affiche le bouton *Révision ordonnée* / *Reprendre l'enchaînement* dans l'encadré **Actions rapides EDN**.
- `filtered_decks_settings.quick_actions_show_sort_toggle` (`booléen`, défaut `true`) : affiche le sélecteur de tri des items (*Numéro / Cartes dues ↓ / Part due ÷ désuspendues ↓ / Part due ÷ total ↓*) dans l'encadré **Actions rapides EDN**.
- `filtered_decks_settings.quick_actions_show_ordered_options` (`booléen`, défaut `true`) : affiche les options de révision ordonnée (bandeau intégré, toutes matières confondues) dans l'encadré **Actions rapides EDN**.
- `shortcuts.unlock_studied_item` (`chaîne`, défaut `"Ctrl+Alt+U"`) : raccourci clavier de l'outil « Débloquer un item étudié » (actif uniquement depuis le menu principal).
- `shortcuts.filtered_decks_empty` (`chaîne`, défaut `"Ctrl+Shift+E"`) : raccourci de la fenêtre principale pour vider tous les paquets filtrés EDN (compatible clavier AZERTY Windows).
- `shortcuts.ordered_session_start_or_resume` (`chaîne`, défaut `"Ctrl+Alt+G"`) : raccourci de la fenêtre principale pour commencer la révision guidée, revenir en pause à la page pré-révisions (`overview`, comme `S` en révision), ou reprendre la session en pause.
- `shortcuts.ordered_skip_item_reviewer` (`chaîne`, défaut `"Alt+Right"`) : raccourci en révision et en aperçu pour passer tout l'item courant lors d'une session de révision ordonnée.
- `shortcuts.ordered_skip_subject_reviewer` (`chaîne`, défaut `"Alt+Shift+Right"`) : raccourci en révision et en aperçu pour passer toute la matière courante lors d'une session de révision ordonnée.
