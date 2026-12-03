# Configuration — Anki EDN Installer & Assistant

Cet add-on installe, configure et maintient l'environnement complet du paquet collaboratif Anki EDN (5 greffons requis, abonnement AnkiCollab automatique dès la connexion, préréglage FSRS, réparation des NID, paquets filtrés, infobulles symboles et protection des champs).

## Paramètres d'installation et du paquet (`config.json`)

- `deck_name` (`chaîne`, par défaut `"Anki EDN"`) : nom du paquet principal AnkiCollab dans votre collection Anki.
- `share_code` (`chaîne`, par défaut `"mango-may-georgia-eleven-moon-orange"`) : code de partage officiel AnkiCollab utilisé pour abonner automatiquement le profil après connexion (et copié dans le presse-papiers en secours).
- `addons` (`liste d'entiers`, par défaut `[1957538407, 1052724801, 2040501954, 1674438508, 445658251]`) : identifiants AnkiWeb des 5 greffons requis à vérifier et installer automatiquement (AnkiCollab, BetterSearch, Symbols As You Type, EDN Stat, Lier les cartes).
- `preset_name` (`chaîne`, par défaut `"Anki EDN"`) : nom du préréglage d'options de révision créé et assigné aux paquets EDN.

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
- `showFlagBorders` (`booléen`), `virtualBlueFlagForNewCards` / `virtualBlueFlagForNewCardsMobile` (`booléens`), `virtual_flag_color_new`, `virtual_flag_color_suspended`, `virtual_flag_color_leech`, `reviewDualFlags`, `previewDualFlags`, `flagAgainEnabled` (`booléen`, défaut `true`), `flagAgainCount` (`entier`, défaut `7`) : encadrement par drapeau, drapeaux virtuels et double drapeau.
- `cleanDuplicateLineBreaks`, `autoLineBreakLinkedCards`, `autoCapitalizeFields`, `autoCapitalizeLinkedCards`, `cleanClipboardFormatting` (`booléens`) : formatage visuel automatique et nettoyage du presse-papiers.
- `enableUnlockItemTool` (`booléen`, défaut `true`) : affiche le bouton **Débloquer un item étudié** sur l'écran d'accueil.
- `shortcuts.unlock_studied_item` (`chaîne`, défaut `"Ctrl+Alt+U"`) : raccourci clavier global de l'outil « Débloquer un item étudié ».
- `shortcuts.ordered_skip_item_reviewer` (`chaîne`, défaut `"Alt+Right"`) : raccourci en révision pour passer tout l'item courant lors d'une session de révision ordonnée.
- `shortcuts.ordered_skip_subject_reviewer` (`chaîne`, défaut `"Alt+Shift+Right"`) : raccourci en révision pour passer toute la matière courante lors d'une session de révision ordonnée.
