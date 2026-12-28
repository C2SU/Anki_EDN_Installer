"""
Anki EDN Card Styles — Module
Gère les préférences visuelles des cartes : rang badge, pictos de matières.
Intégré en tant que module dans Anki_EDN_Installer.
Persiste les préférences via localStorage injecté dans le reviewer et via une note sentinelle.
"""
from __future__ import annotations
import os
import json
import re

from aqt import mw, gui_hooks
from aqt.qt import *
from aqt.utils import tooltip

# Import shared menu from the local package context
try:
    from .shared_menu import register_module, register_action
except ImportError:
    from shared_menu import register_module, register_action

ADDON_PATH = os.path.dirname(os.path.abspath(__file__))
PREFS_KEY = "edn_card_prefs"

DEFAULT_PREFS = {
    "showRankBadge": True,
    "rank_color_a": "#aa0000",
    "rank_color_b": "#3182CE",
    "rank_color_c": "#38A169",
    "showSpecialtyIcon": True,
    "showSpecialtyIconMobile": False,
    "showTombeStars": True,
    "showTombeStarsMobile": False,
    "maxTombeStars": 3,
    "showFlagBorders": True,
    "virtualBlueFlagForNewCards": False,
    "virtualBlueFlagForNewCardsMobile": False,
    "virtual_flag_color_new": "flag4",
    "virtual_flag_color_suspended": "flag1",
    "reviewDualFlags": False,
    "previewDualFlags": False,
    "flagAgainEnabled": True,
    "flagAgainCount": 7,
    "virtual_flag_color_leech": "flag2",
    "cleanDuplicateLineBreaks": True,
    "autoLineBreakLinkedCards": True,
    "autoCapitalizeFields": True,
    "autoCapitalizeLinkedCards": True,
    "cleanClipboardFormatting": True,
    "showSymbolTooltips": True,
    "enableUnlockItemTool": True,
}

SYMBOL_TOOLTIPS_MAP = {
    "››": "Début",
    "≫": "Début",
    "/|": "Ou",
    "☐": "Il faut / toujours",
    "◊": "Parfois / il est possible",
    "∀": "Pour tout / tous les",
    "∃": "Il existe / il est possible",
    "¬": "Pas / non / dans le cas contraire",
    "Ø": "Non / aucun / absence de",
    "∅": "Non / aucun / absence de",
    "‡": "Arrêt",
    "↕": "Arrêt",
    "›": "Puis / ensuite / en énième intention",
    "∨": "Et/ou",
    "α": "Est proportionnel à / en fonction de / dépend de",
    "♆": "Psychiatrique",
    "ψ": "Psychiatrique",
    "χ": "Chirurgie / chirurgical",
    "±": "Plus ou moins",
    "≈": "Environ / analogue à",
    "≠": "Différent de",
    "≡": "Équivalent à / synonyme",
    "→": "Entraîne / donne / vers",
    "↗": "Augmentation / hausse",
    "↘": "Diminution / baisse",
    "←": "Causé par / secondaire à",
    "↑": "Augmentation / élevé",
    "↓": "Diminution / bas",
    "↔": "Pendant / durant",
    "⇒": "Implique / entraîne",
}

ABBR_TOOLTIPS_MAP = {
    "PDCB": "Perte de conscience brève",
    "TMO": "Traitement médicamenteux optimal",
    "aTDM": "Scanner injecté (angio-TDM)",
    "ECR": "Essai contrôlé randomisé",
    "ITT": "Intention de traiter",
    "ATCD": "Antécédent",
    "FdR": "Facteur de risque",
    "FDR": "Facteur de risque",
    "svr": "Sévère",
    "ctrl": "Contrôle",
    "panpan": "Relation sexuelle",
    "vx": "Vaisseaux",
    "Ag": "Antigène",
    "Ac": "Anticorps",
    "sup.": "Superficiel ou supérieur",
    "inf.": "Inférieur",
    "lat.": "Latéral",
    "méd.": "Médian ou médial",
    "sem.": "Semaine",
    "spp.": "Espèces (species)",
    "vx.": "Vaisseaux",
    "v.": "Veine(s)",
    "fam.": "Familial(e)",
    "int.": "Interne / intérieur",
    "ext.": "Externe / extérieur",
    "d.": "Droit(e)",
    "ed.": "Édition",
    "NFS": "Numération formule sanguine",
    "AINS": "Anti-inflammatoire non stéroïdien",
    "SA": "Semaines d'aménorrhée",
    "CRP": "Protéine C-réactive",
    "VHB": "Virus de l'hépatite B",
    "PeC": "Prise en charge",
    "PA": "Pression artérielle",
    "IM": "Intramusculaire",
    "CI": "Contre-indication / contre-indiqué",
    "VHC": "Virus de l'hépatite C",
    "HTIC": "Hypertension intracrânienne",
    "PAS": "Pression artérielle systolique",
    "ECBU": "Examen cytobactériologique des urines",
    "CV": "Cardiovasculaire",
    "CMV": "Cytomégalovirus",
    "PNN": "Polynucléaires neutrophiles",
    "AMM": "Autorisation de mise sur le marché",
    "BU": "Bandelette urinaire",
    "MICI": "Maladie inflammatoire chronique de l'intestin",
    "IRC": "Insuffisance rénale chronique",
    "RR": "Risque relatif",
    "IC": "Insuffisance cardiaque / Intervalle de confiance",
    "CPAM": "Caisse primaire d'assurance maladie",
    "SST": "Service de Santé au Travail",
    "APA": "Allocation personnalisée d'autonomie",
    "PBR": "Ponction biopsie rénale",
    "SHU": "Syndrome hémolytique et urémique",
    "AT/MP": "Accident du travail / Maladie professionnelle",
    "SBAU": "Symptômes du bas appareil urinaire",
    "HIC": "Hyperhydratation intracellulaire",
    "DEC": "Déshydratation extracellulaire",
    "VEC": "Volume extracellulaire",
    "ISRS": "Inhibiteur sélectif de la recapture de la sérotonine",
    "IRSNA": "Inhibiteur de la recapture de la sérotonine et de la noradrénaline",
    # Ajouts demandés
    "CTAP": "Cervico-thoraco-abdomino-pelvien",
    "PNA": "Pyélonéphrite aiguë",
    "MdV": "Mode de vie",
    "MDV": "Mode de vie",
    # Imagerie & Examens complémentaires
    "IRM": "Imagerie par résonance magnétique",
    "aIRM": "Angio-IRM",
    "TDM": "Tomodensitométrie (scanner)",
    "TAP": "Thoraco-abdomino-pelvien",
    "ECG": "Électrocardiogramme",
    "ENMG": "Électroneuromyogramme",
    "ETT": "Échographie transthoracique",
    "ETO": "Échographie transœsophagienne",
    "EEG": "Électroencéphalogramme",
    "TEP": "Tomographie par émission de positons",
    "EFR": "Épreuves fonctionnelles respiratoires",
    "OCT": "Tomographie par cohérence optique",
    "PL": "Ponction lombaire",
    "LBA": "Lavage broncho-alvéolaire",
    "MAPA": "Mesure ambulatoire de la pression artérielle",
    "FO": "Fond d'œil",
    "TR": "Toucher rectal",
    "IDR": "Intradermoréaction (à la tuberculine)",
    "EPP": "Électrophorèse des protéines plasmatiques",
    # Cardiologie & Vasculaire
    "HTA": "Hypertension artérielle",
    "FdRCV": "Facteur(s) de risque cardiovasculaire",
    "FDRCV": "Facteur(s) de risque cardiovasculaire",
    "AVK": "Antivitamine K",
    "AOD": "Anticoagulant oral direct",
    "HBPM": "Héparine de bas poids moléculaire",
    "HNF": "Héparine non fractionnée",
    "IEC": "Inhibiteur de l'enzyme de conversion",
    "ARA2": "Antagoniste des récepteurs de l'angiotensine 2",
    "FA": "Fibrillation atriale",
    "BAV": "Bloc atrio-ventriculaire / Baisse d'acuité visuelle",
    "AOMI": "Artériopathie oblitérante des membres inférieurs",
    "MTEV": "Maladie thromboembolique veineuse",
    "TVP": "Thrombose veineuse profonde",
    "EP": "Embolie pulmonaire",
    "SCA": "Syndrome coronarien aigu",
    "STEMI": "Syndrome coronarien aigu avec sus-décalage du ST",
    "NSTEMI": "Syndrome coronarien aigu sans sus-décalage du ST",
    "IDM": "Infarctus du myocarde",
    "OAP": "Œdème aigu du poumon",
    "FEVG": "Fraction d'éjection du ventricule gauche",
    "VG": "Ventricule gauche",
    "FC": "Fréquence cardiaque",
    "PAM": "Pression artérielle moyenne / Polyangéite microscopique",
    "PAD": "Pression artérielle diastolique",
    "PAs": "Pression artérielle systolique",
    "ACR": "Arrêt cardiorespiratoire",
    "IPS": "Index de pression systolique",
    "SRAA": "Système rénine-angiotensine-aldostérone",
    "EI": "Endocardite infectieuse / Effet indésirable",
    "HTAP": "Hypertension artérielle pulmonaire",
    "HTP": "Hypertension pulmonaire / Hypertension portale",
    # Neurologie & Psychiatrie
    "AVC": "Accident vasculaire cérébral",
    "AIT": "Accident ischémique transitoire",
    "LCS": "Liquide cérébrospinal",
    "ROT": "Réflexes ostéotendineux",
    "SEP": "Sclérose en plaques",
    "SNC": "Système nerveux central",
    "ACSOS": "Agressions cérébrales secondaires d'origine systémique",
    "PTSD": "Trouble de stress post-traumatique",
    "TCA": "Trouble des conduites alimentaires / Temps de céphaline activée",
    "TCC": "Thérapie cognitivo-comportementale",
    "EDC": "Épisode dépressif caractérisé",
    "TDAH": "Trouble déficit de l'attention avec ou sans hyperactivité",
    # Pneumologie & Réanimation
    "BPCO": "Bronchopneumopathie chronique obstructive",
    "SAHOS": "Syndrome d'apnées-hypopnées obstructives du sommeil",
    "IAH": "Index d'apnées-hypopnées",
    "SDRA": "Syndrome de détresse respiratoire aiguë",
    "VNI": "Ventilation non invasive",
    "VEMS": "Volume expiratoire maximal par seconde",
    "TVO": "Trouble ventilatoire obstructif",
    "BDLA": "Bronchodilatateur de longue durée d'action",
    "SpO2": "Saturation pulsée en oxygène",
    "PaO2": "Pression artérielle en oxygène",
    "GdS": "Gaz du sang",
    "GDS": "Gaz du sang",
    "PAC": "Pneumopathie aiguë communautaire",
    # Infectiologie & Immunologie
    "ATB": "Antibiotique / Antibiothérapie",
    "VIH": "Virus de l'immunodéficience humaine",
    "SIDA": "Syndrome d'immunodéficience acquise",
    "PCR": "Réaction en chaîne par polymérase",
    "C3G": "Céphalosporine de 3e génération",
    "HPV": "Papillomavirus humain",
    "EBV": "Virus d'Epstein-Barr",
    "HSV": "Virus herpès simplex",
    "VZV": "Virus varicelle-zona",
    "VRS": "Virus respiratoire syncytial",
    "VHA": "Virus de l'hépatite A",
    "IST": "Infection sexuellement transmissible",
    "TIAC": "Toxi-infection alimentaire collective",
    "BGN": "Bacille à Gram négatif",
    "BCG": "Bacille de Calmette et Guérin",
    "ROR": "Rougeole - Oreillons - Rubéole",
    "ANCA": "Anticorps anticytoplasme des polynucléaires neutrophiles",
    "SAPL": "Syndrome des antiphospholipides",
    "FAN": "Facteurs antinucléaires",
    "AAN": "Anticorps antinucléaires",
    "DRESS": "Drug Reaction with Eosinophilia and Systemic Symptoms",
    # Néphrologie, Urologie & Gynéco-Obstétrique
    "DFG": "Débit de filtration glomérulaire",
    "MRC": "Maladie rénale chronique",
    "IRA": "Insuffisance rénale aiguë",
    "GNRP": "Glomérulonéphrite rapidement progressive",
    "Anti-MB": "Anticorps anti-membrane basale",
    "anti-MB": "Anticorps anti-membrane basale",
    "Anti-MBG": "Anticorps anti-membrane basale glomérulaire",
    "anti-MBG": "Anticorps anti-membrane basale glomérulaire",
    "Ac anti-MBG": "Anticorps anti-membrane basale glomérulaire (ex-maladie de Goodpasture)",
    "MBG": "Membrane basale glomérulaire",
    "ACG": "Artérite à cellules géantes (ex-maladie de Horton)",
    "PAN": "Périartérite noueuse",
    "GPA": "Granulomatose avec polyangéite (ex-maladie de Wegener)",
    "GEPA": "Granulomatose éosinophilique avec polyangéite (ex-Churg-Strauss)",
    "PR3": "Protéinase 3 (cible des c-ANCA)",
    "MPO": "Myéloperoxydase (cible des p-ANCA)",
    "HIA": "Hémorragie intra-alvéolaire",
    "FFS": "Five Factor Score (score pronostique des vascularites)",
    "RAU": "Rétention aiguë d'urine",
    "IU": "Infection urinaire",
    "TVNIM": "Tumeur de vessie n'infiltrant pas le muscle",
    "PKRAD": "Polykystose rénale autosomique dominante",
    "PSA": "Antigène spécifique de la prostate",
    "SIADH": "Syndrome de sécrétion inappropriée d'ADH",
    "IVG": "Interruption volontaire de grossesse",
    "DIU": "Dispositif intra-utérin",
    "GEU": "Grossesse extra-utérine",
    "RCIU": "Retard de croissance intra-utérin",
    "hCG": "Hormone chorionique gonadotrope",
    "OGE": "Organes génitaux externes",
    # Endocrinologie, Biologie & Hématologie
    "TSH": "Thyréostimuline (Thyroid Stimulating Hormone)",
    "FSH": "Hormone folliculo-stimulante",
    "LH": "Hormone lutéinisante",
    "ADH": "Hormone antidiurétique (vasopressine)",
    "PTH": "Parathormone",
    "HbA1c": "Hémoglobine glyquée",
    "LDL": "Low Density Lipoprotein (cholestérol LDL)",
    "LDL-C": "Cholestérol LDL",
    "IMC": "Indice de masse corporelle",
    "CIVD": "Coagulation intravasculaire disséminée",
    "MAT": "Microangiopathie thrombotique",
    "TP": "Taux de prothrombine",
    "INR": "International Normalized Ratio",
    "RAI": "Recherche d'agglutinines irrégulières",
    "CGR": "Culot globulaire rouge",
    "LDH": "Lactate déshydrogénase",
    "CPK": "Créatine phosphokinase",
    "ALAT": "Alanine aminotransférase",
    "BNP": "Peptide natriurétique de type B",
    "CST": "Coefficient de saturation de la transferrine",
    # Hépato-Gastro, Ophtalmologie, ORL & Santé Publique
    "RGO": "Reflux gastro-œsophagien",
    "IPP": "Inhibiteur de la pompe à protons",
    "ORL": "Oto-rhino-laryngologie",
    "DMLA": "Dégénérescence maculaire liée à l'âge",
    "OACR": "Occlusion de l'artère centrale de la rétine",
    "OVCR": "Occlusion de la veine centrale de la rétine",
    "AEG": "Altération de l'état général",
    "TTT": "Traitement",
    "CAT": "Conduite à tenir",
    "IVSE": "Intraveineux à la seringue électrique",
    "RHD": "Règles hygiéno-diététiques",
    "RCP": "Réunion de concertation pluridisciplinaire / Réanimation cardiopulmonaire",
    "MTX": "Méthotrexate",
    "MPR": "Médecine physique et de réadaptation",
    "MDPH": "Maison départementale des personnes handicapées",
    "OMS": "Organisation mondiale de la santé",
    "ANSM": "Agence nationale de sécurité du médicament et des produits de santé",
    "HAS": "Haute Autorité de santé",
    "ARS": "Agence régionale de santé",
    "ALD": "Affection de longue durée",
    "SMR": "Service médical rendu",
    "VPP": "Valeur prédictive positive",
    "VPN": "Valeur prédictive négative",
    # Ajouts demandés : bilan lipidique, hémato, fertilité, remboursement
    "TG": "Triglycérides",
    "EPO": "Érythropoïétine",
    "AMH": "Hormone anti-müllérienne",
    "CFA": "Compte des follicules antraux",
    "LPPR": "Liste des produits et prestations remboursables",
    # Ions, électrolytes & molécules (Unicode et ASCII)
    "Ca²⁺": "Calcium ionisé (ion calcium)",
    "Ca2+": "Calcium ionisé (ion calcium)",
    "K⁺": "Potassium (ion potassium)",
    "K+": "Potassium (ion potassium)",
    "Na⁺": "Sodium (ion sodium)",
    "Na+": "Sodium (ion sodium)",
    "Cl⁻": "Chlore (ion chlorure)",
    "Cl-": "Chlore (ion chlorure)",
    "Mg²⁺": "Magnésium (ion magnésium)",
    "Mg2+": "Magnésium (ion magnésium)",
    "Fe²⁺": "Fer ferreux (ion fer II)",
    "Fe2+": "Fer ferreux (ion fer II)",
    "Fe³⁺": "Fer ferrique (ion fer III)",
    "Fe3+": "Fer ferrique (ion fer III)",
    "H⁺": "Proton (ion hydrogène)",
    "H+": "Proton (ion hydrogène)",
    "OH⁻": "Ion hydroxyde",
    "OH-": "Ion hydroxyde",
    "HCO₃⁻": "Bicarbonate (ion hydrogénocarbonate)",
    "HCO3-": "Bicarbonate (ion hydrogénocarbonate)",
    "HCO₃": "Bicarbonate",
    "HCO3": "Bicarbonate",
    "NH₃": "Ammoniac",
    "NH3": "Ammoniac",
    "NH₄⁺": "Ion ammonium",
    "NH4+": "Ion ammonium",
    "PO₄³⁻": "Ion phosphate",
    "PO4": "Phosphate",
    "NaCl": "Chlorure de sodium (sérum physiologique)",
    "KCl": "Chlorure de potassium",
    "NaHCO₃": "Bicarbonate de sodium",
    "NaHCO3": "Bicarbonate de sodium",
    "MgSO₄": "Sulfate de magnésium",
    "MgSO4": "Sulfate de magnésium",
    "O₂": "Dioxygène",
    "O2": "Dioxygène",
    "CO₂": "Dioxyde de carbone",
    "CO2": "Dioxyde de carbone",
    "H₂O": "Eau",
    "H2O": "Eau",
    "NO₂": "Dioxyde d'azote",
    "NO2": "Dioxyde d'azote",
    "N₂O": "Protoxyde d'azote",
    "N2O": "Protoxyde d'azote",
    "SpO₂": "Saturation pulsée en oxygène",
    "PaO₂": "Pression artérielle en oxygène",
    "PaCO₂": "Pression artérielle en dioxyde de carbone",
    "PaCO2": "Pression artérielle en dioxyde de carbone",
    "PvCO₂": "Pression veineuse en dioxyde de carbone",
    "PvCO2": "Pression veineuse en dioxyde de carbone",
    "SaO₂": "Saturation artérielle en oxygène",
    "SaO2": "Saturation artérielle en oxygène",
    "FiO₂": "Fraction inspirée en oxygène",
    "FiO2": "Fraction inspirée en oxygène",
    "EtCO₂": "CO₂ de fin d'expiration (capnographie)",
    "EtCO2": "CO₂ de fin d'expiration (capnographie)",
    "ADN": "Acide désoxyribonucléique",
    "ARN": "Acide ribonucléique",
    "ATP": "Adénosine triphosphate",
    "ADP": "Adénosine diphosphate",
    "AMPc": "Adénosine monophosphate cyclique",
    # Biologie, Endocrinologie & Métabolisme
    "ASAT": "Aspartate aminotransférase",
    "GGT": "Gamma-glutamyl transférase",
    "PAL": "Phosphatases alcalines",
    "VGM": "Volume globulaire moyen",
    "TCMH": "Teneur corpusculaire moyenne en hémoglobine",
    "CCMH": "Concentration corpusculaire moyenne en hémoglobine",
    "HDL": "High Density Lipoprotein (cholestérol HDL)",
    "VLDL": "Very Low Density Lipoprotein",
    "ACTH": "Hormone corticotrope (adrénocorticotrophine)",
    "GnRH": "Gonadolibérine (Gonadotropin-Releasing Hormone)",
    "GH": "Hormone de croissance (Growth Hormone)",
    "IGF-1": "Insulin-like Growth Factor 1 (somatomédine C)",
    "PCT": "Procalcitonine",
    "TRAK": "Anticorps anti-récepteur de la TSH",
    "HGPO": "Hyperglycémie provoquée par voie orale",
    "DT1": "Diabète de type 1",
    "DT2": "Diabète de type 2",
    "PCSK9": "Proprotéine convertase subtilisine/kexine de type 9",
    "HFE": "Gène de l'hémochromatose héréditaire",
    "GR": "Globules rouges (hématies)",
    "GB": "Globules blancs (leucocytes)",
    # Cardiologie, Pneumologie & Réanimation
    "QRS": "Complexe QRS (dépolarisation ventriculaire sur l'ECG)",
    "ESV": "Extrasystole ventriculaire",
    "ESA": "Extrasystole atriale",
    "BBG": "Bloc de branche gauche",
    "BBD": "Bloc de branche droit",
    "SOFA": "Sequential Organ Failure Assessment (score de défaillance d'organes)",
    "GCS": "Glasgow Coma Scale (score de Glasgow)",
    "NIHSS": "National Institutes of Health Stroke Scale",
    "SAOS": "Syndrome d'apnées obstructives du sommeil",
    "PPC": "Pression positive continue",
    "IOT": "Intubation orotrachéale",
    "VVP": "Voie veineuse périphérique",
    "VVC": "Voie veineuse centrale",
    "BDCA": "Bronchodilatateur de courte durée d'action",
    "GOLD": "Global Initiative for Chronic Obstructive Lung Disease",
    "FPI": "Fibrose pulmonaire idiopathique",
    "ECBC": "Examen cytobactériologique des crachats",
    "AAA": "Anévrisme de l'aorte abdominale",
    "TIPS": "Shunt porto-systémique intrahépatique par voie transjugulaire",
    # Neurologie, Ophtalmologie, Psychiatrie & Douleur
    "FLAIR": "Fluid-Attenuated Inversion Recovery (séquence IRM)",
    "EMG": "Électromyogramme",
    "HSA": "Hémorragie sous-arachnoïdienne",
    "SLA": "Sclérose latérale amyotrophique",
    "NOIA": "Neuropathie optique ischémique antérieure",
    "NORB": "Névrite optique rétrobulbaire",
    "PIO": "Pression intraoculaire",
    "LCR": "Liquide céphalorachidien",
    "IMAO": "Inhibiteur de la monoamine oxydase",
    "BZD": "Benzodiazépine",
    "TOC": "Trouble obsessionnel compulsif",
    "TSA": "Trouble du spectre de l'autisme",
    "DSM": "Diagnostic and Statistical Manual of Mental Disorders",
    "EVA": "Échelle visuelle analogique",
    "SDRC": "Syndrome douloureux régional complexe",
    "TENS": "Neurostimulation électrique transcutanée",
    # Hématologie, Oncologie & Immunologie
    "HLA": "Human Leukocyte Antigen (système majeur d'histocompatibilité)",
    "TNF": "Tumor Necrosis Factor (facteur de nécrose tumorale)",
    "VEGF": "Vascular Endothelial Growth Factor",
    "HER2": "Human Epidermal Growth Factor Receptor 2",
    "EGFR": "Epidermal Growth Factor Receptor",
    "BRAF": "Proto-oncogène B-Raf",
    "BRCA1": "Breast Cancer 1 (gène de prédisposition)",
    "BRCA2": "Breast Cancer 2 (gène de prédisposition)",
    "TNM": "Classification Tumor, Node, Metastasis",
    "TIRADS": "Thyroid Imaging Reporting and Data System",
    "CRAB": "Critères du myélome (Hypercalcémie, Insuffisance rénale, Anémie, Lésions osseuses)",
    "MGUS": "Gammapathie monoclonale de signification indéterminée",
    "BOM": "Biopsie ostéomédullaire",
    "LAM": "Leucémie aiguë myéloïde",
    "LAL": "Leucémie aiguë lymphoblastique",
    "LLC": "Leucémie lymphoïde chronique",
    "LMC": "Leucémie myéloïde chronique",
    "TIH": "Thrombopénie induite par l'héparine",
    "PPSB": "Concentré de complexe prothrombinique",
    "PFC": "Plasma frais congelé",
    "IgIV": "Immunoglobulines intraveineuses",
    "DICV": "Déficit immunitaire commun variable",
    "ACPA": "Anticorps anti-peptides cycliques citrullinés",
    "PPR": "Pseudopolyarthrite rhizomélique",
    "MALT": "Mucosa-Associated Lymphoid Tissue",
    "MMR": "Système de réparation des mésappariements de l'ADN (Mismatch Repair)",
    "ELISA": "Enzyme-Linked Immunosorbent Assay",
    # Infectiologie & Microbiologie
    "VHD": "Virus de l'hépatite D",
    "VHE": "Virus de l'hépatite E",
    "HTLV": "Human T-Lymphotropic Virus",
    "HHV6": "Herpèsvirus humain de type 6",
    "ITL": "Infection tuberculeuse latente",
    "BK": "Bacille de Koch (Mycobacterium tuberculosis)",
    "IGRA": "Test de libération d'interféron gamma (Quantiféron)",
    "EBLSE": "Entérobactérie productrice de bêta-lactamase à spectre étendu",
    "BMR": "Bactérie multirésistante",
    "BHRe": "Bactérie hautement résistante émergente",
    "BGP": "Bacille à Gram positif",
    "HACEK": "Groupe bactérien (Haemophilus, Aggregatibacter, Cardiobacterium, Eikenella, Kingella)",
    "VDRL": "Venereal Disease Research Laboratory (sérologie syphilis)",
    "CMI": "Concentration minimale inhibitrice",
    "UFC": "Unité formant colonie",
    "AES": "Accident d'exposition au sang",
    "MDO": "Maladie à déclaration obligatoire",
    "SHA": "Solution hydro-alcoolique",
    "CSI": "Contamination des surfaces internes / Cathéter sans infection",
    # Hépato-Gastro, Néphrologie, Urologie & Gynéco-Obstétrique
    "HGE": "Hépato-gastro-entérologie",
    "RCH": "Rectocolite hémorragique",
    "SII": "Syndrome de l'intestin irritable",
    "CPRE": "Cholangio-pancréatographie rétrograde endoscopique",
    "CHC": "Carcinome hépatocellulaire",
    "ASP": "Abdomen sans préparation",
    "SNG": "Sonde nasogastrique",
    "NTA": "Nécrose tubulaire aiguë",
    "CKD": "Chronic Kidney Disease (maladie rénale chronique)",
    "MDRD": "Modification of Diet in Renal Disease (formule d'estimation du DFG)",
    "HEC": "Hyperhydratation extracellulaire",
    "HBP": "Hypertrophie bénigne de la prostate",
    "IPSS": "International Prostate Symptom Score",
    "RTUP": "Résection transurétrale de prostate",
    "TVIM": "Tumeur de vessie infiltrant le muscle",
    "ISUP": "Grade histologique de l'International Society of Urological Pathology",
    "HELLP": "Syndrome Hemolysis, Elevated Liver enzymes, Low Platelets",
    "FIV": "Fécondation in vitro",
    "IMG": "Interruption médicale de grossesse",
    "CPDPN": "Centre pluridisciplinaire de diagnostic prénatal",
    # Santé Publique, Social & Urgences
    "EHPAD": "Établissement d'hébergement pour personnes âgées dépendantes",
    "CDAPH": "Commission des droits et de l'autonomie des personnes handicapées",
    "RQTH": "Reconnaissance de la qualité de travailleur handicapé",
    "AAH": "Allocation aux adultes handicapés",
    "AME": "Aide médicale de l'État",
    "RSA": "Revenu de solidarité active",
    "GIR": "Groupe iso-ressources",
    "CIF": "Classification internationale du fonctionnement",
    "ETP": "Éducation thérapeutique du patient",
    "CACI": "Certificat d'absence de contre-indication",
    "ORSAN": "Organisation de la réponse du système de santé en situations sanitaires exceptionnelles",
    "ABM": "Agence de la biomédecine",
    "SAMU": "Service d'aide médicale urgente",
    "SMUR": "Structure mobile d'urgence et de réanimation",
    "HAD": "Hospitalisation à domicile",
    "SSR": "Soins de suite et de réadaptation",
    "PMI": "Protection maternelle et infantile",
    "COX": "Cyclo-oxygénase",
}


def _build_symbol_tooltips_js() -> str:
    """Construit le script JS d'infobulles natives pour les symboles et abréviations EDN."""
    sym_keys = sorted(SYMBOL_TOOLTIPS_MAP.keys(), key=len, reverse=True)
    abbr_keys = sorted(ABBR_TOOLTIPS_MAP.keys(), key=len, reverse=True)
    all_keys = sym_keys + abbr_keys
    pattern_src = "|".join(re.escape(k) for k in all_keys)
    sym_json = json.dumps(SYMBOL_TOOLTIPS_MAP, ensure_ascii=False)
    abbr_json = json.dumps(ABBR_TOOLTIPS_MAP, ensure_ascii=False)
    pattern_json = json.dumps(pattern_src, ensure_ascii=False)

    return (
        "(function() {\n"
        f"    var SYM_MAP = {sym_json};\n"
        f"    var ABBR_MAP = {abbr_json};\n"
        f"    var TOKEN_RE = new RegExp({pattern_json}, 'g');\n"
        "    var WORD_CH = /[A-Za-zÀ-ÖØ-öø-ÿ0-9_]/;\n"
        "    var SYM_JOIN_CH = /[A-Za-zÀ-ÖØ-öø-ÿ0-9_-]/;\n"
        "    var SKIP_TAGS = {SCRIPT:1, STYLE:1, TEXTAREA:1, INPUT:1, CODE:1, PRE:1, A:1, BUTTON:1, SVG:1, KBD:1, MATH:1, 'ANKI-MATHJAX':1, 'MJX-CONTAINER':1};\n"
        "    var SKIP_SELECTOR = '.edn-sym-tip, .tags, .edn-tags, .edn-header, .bar, .barHider, .edn-specialty-icons, .edn-tombe-stars, .MathJax, .MathJax_Display, .MathJax_Preview, anki-mathjax, mjx-container, math, kbd, a, button, code, pre, script, style, svg';\n"
        "    var MATH_RE = /\\\\\\([\\s\\S]*?\\\\\\)|\\\\\\[[\\s\\S]*?\\\\\\]|\\[latex\\][\\s\\S]*?\\[\\/latex\\]|\\[\\$\\][\\s\\S]*?\\[\\/\\$\\]|\\[\\$\\$\\][\\s\\S]*?\\[\\/\\$\\$\\]/gi;\n"
        "    var UNMATCHED_MATH_RE = /\\\\\\(|\\\\\\)|\\\\\\[|\\\\\\]/;\n"
        "    function getMathRanges(txt) {\n"
        "        if (txt.indexOf('\\\\') === -1 && txt.indexOf('[') === -1) return [];\n"
        "        var ranges = [];\n"
        "        MATH_RE.lastIndex = 0;\n"
        "        var mm;\n"
        "        while ((mm = MATH_RE.exec(txt)) !== null) {\n"
        "            ranges.push([mm.index, mm.index + mm[0].length]);\n"
        "        }\n"
        "        var pos = 0;\n"
        "        for (var r = 0; r < ranges.length; r++) {\n"
        "            if (UNMATCHED_MATH_RE.test(txt.slice(pos, ranges[r][0]))) return [[0, txt.length]];\n"
        "            pos = ranges[r][1];\n"
        "        }\n"
        "        if (UNMATCHED_MATH_RE.test(txt.slice(pos))) return [[0, txt.length]];\n"
        "        return ranges;\n"
        "    }\n"
        "    function inRanges(start, end, ranges) {\n"
        "        for (var r = 0; r < ranges.length; r++) {\n"
        "            if (start < ranges[r][1] && end > ranges[r][0]) return true;\n"
        "        }\n"
        "        return false;\n"
        "    }\n"
        "    function shouldSkipEl(el) {\n"
        "        if (!el) return true;\n"
        "        if (el.closest && el.closest(SKIP_SELECTOR)) return true;\n"
        "        var cur = el;\n"
        "        while (cur) {\n"
        "            if (SKIP_TAGS[cur.tagName]) return true;\n"
        "            cur = cur.parentElement;\n"
        "        }\n"
        "        return false;\n"
        "    }\n"
        "    function shouldSkip(node) {\n"
        "        return shouldSkipEl(node.parentElement);\n"
        "    }\n"
        "    function isSimpleSubSup(node) {\n"
        "        if (!node || node.nodeType !== 1) return false;\n"
        "        if (node.tagName !== 'SUB' && node.tagName !== 'SUP') return false;\n"
        "        if (node.classList && node.classList.contains('edn-sym-tip')) return false;\n"
        "        if (node.children && node.children.length > 0) return false;\n"
        "        var t = node.textContent || '';\n"
        "        return t.length >= 1 && t.length <= 6;\n"
        "    }\n"
        "    function appendSlice(target, segments, fromPos, toPos) {\n"
        "        for (var sIdx = 0; sIdx < segments.length; sIdx++) {\n"
        "            var seg = segments[sIdx];\n"
        "            if (seg.end <= fromPos || seg.start >= toPos) continue;\n"
        "            if (seg.isSubSup) {\n"
        "                target.appendChild(seg.node);\n"
        "            } else {\n"
        "                var s = Math.max(0, fromPos - seg.start);\n"
        "                var e = Math.min(seg.text.length, toPos - seg.start);\n"
        "                if (e > s) target.appendChild(document.createTextNode(seg.text.slice(s, e)));\n"
        "            }\n"
        "        }\n"
        "    }\n"
        "    function processSubSupRun(parent, runNodes) {\n"
        "        var flat = '';\n"
        "        var segments = [];\n"
        "        for (var k = 0; k < runNodes.length; k++) {\n"
        "            var rn = runNodes[k];\n"
        "            var isSS = rn.nodeType === 1;\n"
        "            var rText = isSS ? (rn.textContent || '') : (rn.nodeValue || '');\n"
        "            segments.push({node: rn, start: flat.length, end: flat.length + rText.length, text: rText, isSubSup: isSS});\n"
        "            flat += rText;\n"
        "        }\n"
        "        var mathRanges = getMathRanges(flat);\n"
        "        if (mathRanges.length === 1 && mathRanges[0][0] === 0 && mathRanges[0][1] === flat.length) return;\n"
        "        var matchText = flat.replace(/\\u2212/g, '-');\n"
        "        TOKEN_RE.lastIndex = 0;\n"
        "        var matches = [];\n"
        "        var lastMatchEnd = 0;\n"
        "        var m;\n"
        "        while ((m = TOKEN_RE.exec(matchText)) !== null) {\n"
        "            var tok = m[0];\n"
        "            var idx = m.index;\n"
        "            var endIdx = idx + tok.length;\n"
        "            if (idx < lastMatchEnd) continue;\n"
        "            if (mathRanges.length && inRanges(idx, endIdx, mathRanges)) continue;\n"
        "            if (!ABBR_MAP[tok]) continue;\n"
        "            var prevOk = (idx === 0) || !WORD_CH.test(matchText.charAt(idx - 1));\n"
        "            var nextOk = (endIdx >= matchText.length) || !WORD_CH.test(matchText.charAt(endIdx));\n"
        "            if (!prevOk || !nextOk) continue;\n"
        "            var coversSubSup = false;\n"
        "            var partialSubSup = false;\n"
        "            for (var sIdx = 0; sIdx < segments.length; sIdx++) {\n"
        "                var seg = segments[sIdx];\n"
        "                if (seg.isSubSup && seg.start < endIdx && seg.end > idx) {\n"
        "                    if (seg.start >= idx && seg.end <= endIdx) {\n"
        "                        coversSubSup = true;\n"
        "                    } else {\n"
        "                        partialSubSup = true;\n"
        "                        break;\n"
        "                    }\n"
        "                }\n"
        "            }\n"
        "            if (!coversSubSup || partialSubSup) continue;\n"
        "            matches.push({start: idx, end: endIdx, tip: ABBR_MAP[tok]});\n"
        "            lastMatchEnd = endIdx;\n"
        "        }\n"
        "        if (!matches.length) return;\n"
        "        var afterRun = runNodes[runNodes.length - 1].nextSibling;\n"
        "        var frag = document.createDocumentFragment();\n"
        "        var pos = 0;\n"
        "        for (var j = 0; j < matches.length; j++) {\n"
        "            var mt = matches[j];\n"
        "            if (mt.start > pos) appendSlice(frag, segments, pos, mt.start);\n"
        "            var span = document.createElement('span');\n"
        "            span.className = 'edn-sym-tip';\n"
        "            span.setAttribute('title', mt.tip);\n"
        "            span.setAttribute('data-edn-tip', mt.tip);\n"
        "            appendSlice(span, segments, mt.start, mt.end);\n"
        "            frag.appendChild(span);\n"
        "            pos = mt.end;\n"
        "        }\n"
        "        if (pos < flat.length) appendSlice(frag, segments, pos, flat.length);\n"
        "        for (var k = 0; k < runNodes.length; k++) {\n"
        "            if (runNodes[k].parentNode === parent) parent.removeChild(runNodes[k]);\n"
        "        }\n"
        "        parent.insertBefore(frag, afterRun);\n"
        "    }\n"
        "    function applySubSupTooltips() {\n"
        "        var subSups = document.body.querySelectorAll('sub, sup');\n"
        "        if (!subSups || !subSups.length) return;\n"
        "        var parents = [];\n"
        "        for (var i = 0; i < subSups.length; i++) {\n"
        "            var p = subSups[i].parentElement;\n"
        "            if (!p || shouldSkipEl(p)) continue;\n"
        "            if (parents.indexOf(p) === -1) parents.push(p);\n"
        "        }\n"
        "        for (var i = 0; i < parents.length; i++) {\n"
        "            var parent = parents[i];\n"
        "            var children = [];\n"
        "            for (var c = parent.firstChild; c; c = c.nextSibling) children.push(c);\n"
        "            var run = [];\n"
        "            var hasSS = false;\n"
        "            for (var cIdx = 0; cIdx < children.length; cIdx++) {\n"
        "                var ch = children[cIdx];\n"
        "                if (ch.nodeType === 3 && ch.nodeValue) {\n"
        "                    run.push(ch);\n"
        "                } else if (isSimpleSubSup(ch)) {\n"
        "                    run.push(ch);\n"
        "                    hasSS = true;\n"
        "                } else {\n"
        "                    if (hasSS && run.length) processSubSupRun(parent, run);\n"
        "                    run = [];\n"
        "                    hasSS = false;\n"
        "                }\n"
        "            }\n"
        "            if (hasSS && run.length) processSubSupRun(parent, run);\n"
        "        }\n"
        "    }\n"
        "    window._ednApplySymbolTooltips = function() {\n"
        "        try {\n"
        "            if (window.edn_prefs && window.edn_prefs.showSymbolTooltips === false) return;\n"
        "            if (typeof document === 'undefined' || !document.body) return;\n"
        "            if (window._ednSymTipActiveTarget && !window._ednSymTipActiveTarget.isConnected && window._ednHideSymbolTooltip) {\n"
        "                window._ednHideSymbolTooltip();\n"
        "            }\n"
        "            applySubSupTooltips();\n"
        "            var walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT, null, false);\n"
        "            var nodes = [];\n"
        "            var cur;\n"
        "            while ((cur = walker.nextNode())) {\n"
        "                if (!cur.nodeValue || shouldSkip(cur)) continue;\n"
        "                TOKEN_RE.lastIndex = 0;\n"
        "                if (TOKEN_RE.test(cur.nodeValue)) nodes.push(cur);\n"
        "            }\n"
        "            for (var i = 0; i < nodes.length; i++) {\n"
        "                var tn = nodes[i];\n"
        "                var txt = tn.nodeValue;\n"
        "                if (!txt || !tn.parentNode) continue;\n"
        "                var mathRanges = getMathRanges(txt);\n"
        "                if (mathRanges.length === 1 && mathRanges[0][0] === 0 && mathRanges[0][1] === txt.length) continue;\n"
        "                TOKEN_RE.lastIndex = 0;\n"
        "                var frag = document.createDocumentFragment();\n"
        "                var last = 0;\n"
        "                var changed = false;\n"
        "                var m;\n"
        "                while ((m = TOKEN_RE.exec(txt)) !== null) {\n"
        "                    var tok = m[0];\n"
        "                    var idx = m.index;\n"
        "                    var tip = null;\n"
        "                    var endIdx = idx + tok.length;\n"
        "                    if (mathRanges.length && inRanges(idx, endIdx, mathRanges)) continue;\n"
        "                    if (SYM_MAP[tok]) {\n"
        "                        var symPrevOk = (idx === 0) || !SYM_JOIN_CH.test(txt.charAt(idx - 1));\n"
        "                        var symNextOk = (endIdx >= txt.length) || !SYM_JOIN_CH.test(txt.charAt(endIdx));\n"
        "                        if (symPrevOk && symNextOk) tip = SYM_MAP[tok];\n"
        "                    } else {\n"
        "                        var prevOk = (idx === 0) || !WORD_CH.test(txt.charAt(idx - 1));\n"
        "                        var nextOk = (endIdx >= txt.length) || !WORD_CH.test(txt.charAt(endIdx));\n"
        "                        if (prevOk && nextOk) tip = ABBR_MAP[tok];\n"
        "                    }\n"
        "                    if (!tip) continue;\n"
        "                    if (idx > last) frag.appendChild(document.createTextNode(txt.slice(last, idx)));\n"
        "                    var span = document.createElement('span');\n"
        "                    span.className = 'edn-sym-tip';\n"
        "                    span.setAttribute('title', tip);\n"
        "                    span.setAttribute('data-edn-tip', tip);\n"
        "                    span.textContent = tok;\n"
        "                    frag.appendChild(span);\n"
        "                    last = idx + tok.length;\n"
        "                    changed = true;\n"
        "                }\n"
        "                if (changed) {\n"
        "                    if (last < txt.length) frag.appendChild(document.createTextNode(txt.slice(last)));\n"
        "                    tn.parentNode.replaceChild(frag, tn);\n"
        "                }\n"
        "            }\n"
        "        } catch (e) {}\n"
        "    };\n"
        "    if (typeof document !== 'undefined' && !window._ednSymTipClickBound) {\n"
        "        window._ednSymTipClickBound = true;\n"
        "        var _hasNativePopover = typeof HTMLElement !== 'undefined' && Object.hasOwn(HTMLElement.prototype, 'popover');\n"
        "        function getPopover() {\n"
        "            var pop = document.getElementById('edn-sym-tip-popover');\n"
        "            if (!pop && document.body) {\n"
        "                pop = document.createElement('div');\n"
        "                pop.id = 'edn-sym-tip-popover';\n"
        "                pop.setAttribute('role', 'tooltip');\n"
        "                if (_hasNativePopover) {\n"
        "                    try { pop.setAttribute('popover', 'manual'); } catch (e) {}\n"
        "                }\n"
        "                document.body.appendChild(pop);\n"
        "            }\n"
        "            return pop;\n"
        "        }\n"
        "        function hideTip() {\n"
        "            var pop = document.getElementById('edn-sym-tip-popover');\n"
        "            if (pop) {\n"
        "                pop.classList.remove('edn-sym-tip-visible');\n"
        "                if (_hasNativePopover && typeof pop.hidePopover === 'function') {\n"
        "                    try { pop.hidePopover(); } catch (e) {}\n"
        "                }\n"
        "            }\n"
        "            if (window._ednSymTipActiveTarget) {\n"
        "                try {\n"
        "                    window._ednSymTipActiveTarget.classList.remove('edn-sym-tip-active');\n"
        "                    if (window._ednSymTipActiveTarget.getAttribute('aria-describedby') === 'edn-sym-tip-popover') {\n"
        "                        window._ednSymTipActiveTarget.removeAttribute('aria-describedby');\n"
        "                    }\n"
        "                } catch (e) {}\n"
        "                window._ednSymTipActiveTarget = null;\n"
        "            }\n"
        "        }\n"
        "        window._ednHideSymbolTooltip = hideTip;\n"
        "        function showTip(targetEl, text) {\n"
        "            var pop = getPopover();\n"
        "            if (!pop || !targetEl || !text) return;\n"
        "            hideTip();\n"
        "            pop.textContent = text;\n"
        "            pop.classList.add('edn-sym-tip-visible');\n"
        "            if (_hasNativePopover && typeof pop.showPopover === 'function') {\n"
        "                try { pop.showPopover(); } catch (e) {}\n"
        "            }\n"
        "            var rect = targetEl.getBoundingClientRect();\n"
        "            var popRect = pop.getBoundingClientRect();\n"
        "            var tipW = popRect.width || 200;\n"
        "            var tipH = popRect.height || 32;\n"
        "            var topPos = rect.top - tipH - 8;\n"
        "            if (topPos < 8) topPos = rect.bottom + 8;\n"
        "            var maxTop = Math.max(8, (window.innerHeight || 600) - tipH - 8);\n"
        "            if (topPos > maxTop) topPos = maxTop;\n"
        "            var leftPos = rect.left + (rect.width - tipW) / 2;\n"
        "            var maxLeft = Math.max(8, (window.innerWidth || 800) - tipW - 8);\n"
        "            if (leftPos < 8) leftPos = 8;\n"
        "            if (leftPos > maxLeft) leftPos = maxLeft;\n"
        "            pop.style.top = Math.round(topPos) + 'px';\n"
        "            pop.style.left = Math.round(leftPos) + 'px';\n"
        "            targetEl.setAttribute('aria-describedby', 'edn-sym-tip-popover');\n"
        "            targetEl.classList.add('edn-sym-tip-active');\n"
        "            window._ednSymTipActiveTarget = targetEl;\n"
        "        }\n"
        "        document.addEventListener('click', function(e) {\n"
        "            var tipEl = e.target && e.target.closest ? e.target.closest('.edn-sym-tip') : null;\n"
        "            if (tipEl) {\n"
        "                var tipText = tipEl.getAttribute('data-edn-tip') || tipEl.getAttribute('title');\n"
        "                if (!tipText) return;\n"
        "                e.stopPropagation();\n"
        "                var pop = document.getElementById('edn-sym-tip-popover');\n"
        "                if (window._ednSymTipActiveTarget === tipEl && pop && pop.classList.contains('edn-sym-tip-visible')) {\n"
        "                    hideTip();\n"
        "                } else {\n"
        "                    showTip(tipEl, tipText);\n"
        "                }\n"
        "                return;\n"
        "            }\n"
        "            if (e.target && e.target.closest && e.target.closest('#edn-sym-tip-popover')) return;\n"
        "            hideTip();\n"
        "        });\n"
        "        document.addEventListener('keydown', function(e) {\n"
        "            if (e.key === 'Escape') hideTip();\n"
        "        });\n"
        "        if (typeof window !== 'undefined') {\n"
        "            window.addEventListener('scroll', hideTip, { capture: true, passive: true });\n"
        "            window.addEventListener('resize', hideTip, { passive: true });\n"
        "        }\n"
        "    }\n"
        "    function scheduleTips() {\n"
        "        window._ednApplySymbolTooltips();\n"
        "        if (typeof setTimeout === 'function') setTimeout(window._ednApplySymbolTooltips, 40);\n"
        "    }\n"
        "    if (typeof document !== 'undefined') {\n"
        "        if (document.readyState === 'loading') {\n"
        "            document.addEventListener('DOMContentLoaded', scheduleTips);\n"
        "        } else {\n"
        "            scheduleTips();\n"
        "        }\n"
        "    }\n"
        "})();"
    )


_SYMBOL_TOOLTIPS_JS_CACHE = None


def get_symbol_tooltips_js() -> str:
    """Retourne le script JS mis en cache pour les infobulles symboles/abréviations."""
    global _SYMBOL_TOOLTIPS_JS_CACHE
    if _SYMBOL_TOOLTIPS_JS_CACHE is None:
        _SYMBOL_TOOLTIPS_JS_CACHE = _build_symbol_tooltips_js()
    return _SYMBOL_TOOLTIPS_JS_CACHE

ANKI_FLAGS = [
    ("flag1", "Rouge (Drapeau 1)"),
    ("flag2", "Orange (Drapeau 2)"),
    ("flag3", "Vert (Drapeau 3)"),
    ("flag4", "Bleu (Drapeau 4)"),
    ("flag5", "Rose (Drapeau 5)"),
    ("flag6", "Turquoise (Drapeau 6)"),
    ("flag7", "Violet (Drapeau 7)"),
]

FLAG_COLORS = {
    "flag1": {"name": "Rouge", "hex": "#E53E3E", "border": "#FCA5A5"},
    "flag2": {"name": "Orange", "hex": "#DD6B20", "border": "#FDBA74"},
    "flag3": {"name": "Vert", "hex": "#38A169", "border": "#86EFAC"},
    "flag4": {"name": "Bleu", "hex": "#3182CE", "border": "#93C5FD"},
    "flag5": {"name": "Rose", "hex": "#D53F8C", "border": "#F472B6"},
    "flag6": {"name": "Turquoise", "hex": "#00A3C4", "border": "#67E8F9"},
    "flag7": {"name": "Violet", "hex": "#805AD5", "border": "#D8B4FE"},
}


# ─────────────────────────────────────────────
#  Lecture / Écriture des préférences
# ─────────────────────────────────────────────

def _prefs_file() -> str:
    """Chemin vers le fichier JSON de préférences (dans le dossier profil)."""
    if mw.pm and mw.pm.name:
        return os.path.join(mw.pm.profileFolder(), "edn_card_prefs.json")
    return os.path.join(ADDON_PATH, "edn_card_prefs.json")


_CACHED_PREFS = None
_CACHED_PREFS_PATH = None
_CACHED_PREFS_MTIME = None


def load_prefs() -> dict:
    global _CACHED_PREFS, _CACHED_PREFS_PATH, _CACHED_PREFS_MTIME
    has_profile = bool(mw and getattr(mw, "pm", None) and mw.pm.name)
    if not has_profile:
        return dict(DEFAULT_PREFS)
    p = _prefs_file()
    try:
        if os.path.exists(p):
            mtime = os.path.getmtime(p)
            if (
                _CACHED_PREFS is not None
                and _CACHED_PREFS_PATH == p
                and _CACHED_PREFS_MTIME == mtime
            ):
                return dict(_CACHED_PREFS)
            with open(p, "r", encoding="utf-8") as f:
                _CACHED_PREFS = {**DEFAULT_PREFS, **json.load(f)}
            _CACHED_PREFS_PATH = p
            _CACHED_PREFS_MTIME = mtime
            return dict(_CACHED_PREFS)
    except Exception:
        pass
    return dict(DEFAULT_PREFS)


def _generate_dynamic_css(prefs: dict) -> str:
    """Génère le CSS dynamique pour les couleurs de rang, variables CSS et infobulles symboles."""
    css_parts = ["""
        .card img {
            touch-action: manipulation;
        }
    """]
    if prefs.get("showRankBadge", False):
        color_a = prefs.get("rank_color_a", DEFAULT_PREFS["rank_color_a"])
        color_b = prefs.get("rank_color_b", DEFAULT_PREFS["rank_color_b"])
        color_c = prefs.get("rank_color_c", DEFAULT_PREFS["rank_color_c"])
        css_parts.append(f"""
        :root {{
            --edn-rang-a: {color_a};
            --edn-rang-b: {color_b};
            --edn-rang-c: {color_c};
        }}
        .bar.edn-rang-A, .barHider.edn-rang-A, .edn-rang-bar.edn-rang-A {{
            background-color: {color_a} !important;
        }}
        .edn-specialty-icons.edn-rang-A, .edn-tombe-stars.edn-rang-A {{
            border-color: {color_a} !important;
        }}
        .bar.edn-rang-B, .barHider.edn-rang-B, .edn-rang-bar.edn-rang-B {{
            background-color: {color_b} !important;
        }}
        .edn-specialty-icons.edn-rang-B, .edn-tombe-stars.edn-rang-B {{
            border-color: {color_b} !important;
        }}
        .bar.edn-rang-C, .barHider.edn-rang-C, .edn-rang-bar.edn-rang-C {{
            background-color: {color_c} !important;
        }}
        .edn-specialty-icons.edn-rang-C, .edn-tombe-stars.edn-rang-C {{
            border-color: {color_c} !important;
        }}
        """)

    if prefs.get("showSymbolTooltips", True):
        css_parts.append("""
        .edn-sym-tip {
            border-bottom: 1px dotted rgba(100, 116, 139, 0.55);
            cursor: help;
            touch-action: manipulation;
        }
        .edn-sym-tip.edn-sym-tip-active {
            background: rgba(59, 130, 246, 0.14);
            border-radius: 3px;
        }
        #edn-sym-tip-popover {
            position: fixed;
            inset: auto;
            margin: 0;
            z-index: 99998;
            display: none;
            max-width: min(320px, calc(100vw - 16px));
            padding: 6px 10px;
            border-radius: 6px;
            font-size: 13px;
            line-height: 1.4;
            background: #1e293b;
            color: #f8fafc;
            border: 1px solid rgba(148, 163, 184, 0.35);
            box-shadow: 0 4px 14px rgba(0, 0, 0, 0.22);
            text-align: left;
            white-space: normal;
            word-wrap: break-word;
        }
        #edn-sym-tip-popover.edn-sym-tip-visible {
            display: block;
        }
        .nightMode #edn-sym-tip-popover,
        .night_mode #edn-sym-tip-popover {
            background: #334155;
            color: #f8fafc;
            border-color: #64748b;
        }
        """)

    return "\n".join(css_parts)


def _write_prefs_to_media_folder(prefs: dict):
    try:
        if mw.col:
            media_dir = mw.col.media.dir()
            js_path = os.path.join(media_dir, "_edn_prefs.js")
            color_a = prefs.get("rank_color_a", DEFAULT_PREFS["rank_color_a"])
            color_b = prefs.get("rank_color_b", DEFAULT_PREFS["rank_color_b"])
            color_c = prefs.get("rank_color_c", DEFAULT_PREFS["rank_color_c"])
            show_rank = "true" if prefs.get("showRankBadge", False) else "false"

            js_content = (
                f"var edn_prefs = {json.dumps(prefs, ensure_ascii=False)};\n"
                f"(function() {{\n"
                f"    if (typeof document === 'undefined') return;\n"
                f"    var cssText = '';\n"
                f"    if ({show_rank}) {{\n"
                f"        cssText += `:root {{ --edn-rang-a: {color_a}; --edn-rang-b: {color_b}; --edn-rang-c: {color_c}; }}` +\n"
                f"            `.bar.edn-rang-A, .barHider.edn-rang-A, .edn-rang-bar.edn-rang-A {{ background-color: {color_a} !important; }}` +\n"
                f"            `.edn-specialty-icons.edn-rang-A, .edn-tombe-stars.edn-rang-A {{ border-color: {color_a} !important; }}` +\n"
                f"            `.bar.edn-rang-B, .barHider.edn-rang-B, .edn-rang-bar.edn-rang-B {{ background-color: {color_b} !important; }}` +\n"
                f"            `.edn-specialty-icons.edn-rang-B, .edn-tombe-stars.edn-rang-B {{ border-color: {color_b} !important; }}` +\n"
                f"            `.bar.edn-rang-C, .barHider.edn-rang-C, .edn-rang-bar.edn-rang-C {{ background-color: {color_c} !important; }}` +\n"
                f"            `.edn-specialty-icons.edn-rang-C, .edn-tombe-stars.edn-rang-C {{ border-color: {color_c} !important; }}`;\n"
                f"    }}\n"
                f"    if (cssText) {{\n"
                f"        var s = document.getElementById('edn-dynamic-card-styles');\n"
                f"        if (!s) {{\n"
                f"            s = document.createElement('style');\n"
                f"            s.id = 'edn-dynamic-card-styles';\n"
                f"            document.head.appendChild(s);\n"
                f"        }}\n"
                f"        s.textContent = cssText;\n"
                f"    }}\n"
                f"}})();\n"
            )
            with open(js_path, "w", encoding="utf-8") as f:
                f.write(js_content)
            print(f"[EDN Card Styles] Prefs ecrites dans _edn_prefs.js")
    except Exception as e:
        print(f"[EDN Card Styles] Erreur ecriture _edn_prefs.js: {e}")


def save_prefs(prefs: dict):
    global _CACHED_PREFS, _CACHED_PREFS_PATH, _CACHED_PREFS_MTIME, _LAST_PUSHED_PREFS_JSON
    _CACHED_PREFS = dict(prefs)
    _LAST_PUSHED_PREFS_JSON = None
    try:
        p = _prefs_file()
        with open(p, "w", encoding="utf-8") as f:
            json.dump(prefs, f, ensure_ascii=False, indent=2)
        _CACHED_PREFS_PATH = p
        _CACHED_PREFS_MTIME = os.path.getmtime(p)
        # Également écrire dans le dossier média d'Anki pour les mobiles
        _write_prefs_to_media_folder(prefs)
    except Exception as e:
        print(f"[EDN Card Styles] Erreur sauvegarde: {e}")


# ─────────────────────────────────────────────
#  Injection localStorage dans le reviewer
# ─────────────────────────────────────────────

_LAST_PUSHED_PREFS_JSON = None


def _push_prefs_to_webview(card=None):
    """Écrit les préférences dans localStorage via eval JS et injecte isNewCard / isDifficultCard."""
    global _LAST_PUSHED_PREFS_JSON
    try:
        prefs = load_prefs()
        is_new_js = "false"
        is_diff_js = "false"
        lapses_val = 0
        
        target_card = card
        if target_card is None and mw and mw.reviewer and mw.reviewer.card:
            target_card = mw.reviewer.card
            
        if target_card is not None:
            reps = getattr(target_card, 'reps', 0)
            card_type = getattr(target_card, 'type', 0)
            queue = getattr(target_card, 'queue', 0)
            is_new = (reps == 0 and (card_type == 0 or queue == 0 or queue == 1))
            is_new_js = "true" if (is_new and prefs.get("virtualBlueFlagForNewCards", False)) else "false"
            
            lapses = getattr(target_card, 'lapses', 0)
            lapses_val = lapses
            again_threshold = prefs.get("flagAgainCount", 7)
            is_diff = (prefs.get("flagAgainEnabled", False) and lapses >= again_threshold)
            is_diff_js = "true" if is_diff else "false"

        prefs_json = json.dumps(prefs)
        storage_js = ""
        if prefs_json != _LAST_PUSHED_PREFS_JSON:
            _LAST_PUSHED_PREFS_JSON = prefs_json
            storage_js = (
                f"window.edn_prefs = {prefs_json}; "
                f"localStorage.setItem('edn_card_prefs', JSON.stringify({prefs_json}));"
            )

        tip_call = " if (window._ednApplySymbolTooltips) window._ednApplySymbolTooltips();" if prefs.get("showSymbolTooltips", True) else ""
        js = (
            f"window._ednIsNewCard = {is_new_js}; "
            f"window._ednIsDifficultCard = {is_diff_js}; "
            f"window._ednCardLapses = {lapses_val}; "
            f"{storage_js}"
            f"{tip_call}"
        )
        if mw and mw.reviewer and mw.reviewer.web:
            mw.reviewer.web.eval(js)
    except Exception as e:
        print(f"[EDN Card Styles] Erreur injection: {e}")


def _on_card_will_show(text: str, card, kind: str) -> str:
    """Injecte l'état is_new, is_difficult et le CSS dynamique dans le HTML de la carte avant son affichage."""
    try:
        # 1. Supprimer le script externe bloquant sur desktop pour éviter tout gel du reviewer
        if '_edn_prefs.js' in text:
            text = re.sub(r'<script\s+src=["\']_edn_prefs\.js["\']\s*>\s*</script>', '', text, flags=re.IGNORECASE)

        # 2. Éviter les injections redondantes si un autre module a déjà injecté les styles
        if "id='edn-dynamic-card-styles'" in text or 'id="edn-dynamic-card-styles"' in text:
            return text

        prefs = load_prefs()
        injections = []
        
        dynamic_css = _generate_dynamic_css(prefs)
        if dynamic_css:
            injections.append(f"<style id='edn-dynamic-card-styles'>{dynamic_css}</style>")
            
        reps = getattr(card, 'reps', 0)
        card_type = getattr(card, 'type', 0)
        queue = getattr(card, 'queue', 0)
        is_new = (reps == 0 and (card_type == 0 or queue == 0 or queue == 1))
        is_new_js = "true" if (is_new and prefs.get("virtualBlueFlagForNewCards", False)) else "false"
        
        lapses = getattr(card, 'lapses', 0)
        again_threshold = prefs.get("flagAgainCount", 7)
        is_diff = (prefs.get("flagAgainEnabled", False) and lapses >= again_threshold)
        is_diff_js = "true" if is_diff else "false"
        
        sentinel_tags = []
        if is_new and prefs.get("virtualBlueFlagForNewCards", False):
            sentinel_tags.append("<div id='ednVirtualFlagData' style='display:none;'>new</div>")
        if is_diff:
            sentinel_tags.append("<div id='ednDifficultFlagData' style='display:none;'>difficult</div>")
            
        injections.append(
            f"<script>"
            f"window.edn_prefs = {json.dumps(prefs)}; "
            f"window._ednIsNewCard = {is_new_js}; "
            f"window._ednIsDifficultCard = {is_diff_js}; "
            f"window._ednCardLapses = {lapses};"
            f"</script>"
        )
        if sentinel_tags:
            injections.append("".join(sentinel_tags))

        suffix = ""
        if prefs.get("showSymbolTooltips", True):
            suffix = f"<script>{get_symbol_tooltips_js()}</script>"

        if injections or suffix:
            return "".join(injections) + text + suffix
    except Exception as e:
        print(f"[EDN Card Styles] Erreur card_will_show: {e}")
    return text


def _on_reviewer_did_show_question(card) -> None:
    """Injecte les préférences au chargement de chaque question (recto)."""
    _push_prefs_to_webview(card)


# ─────────────────────────────────────────────
#  Dialog de réglages Cartes
# ─────────────────────────────────────────────

try:
    from .ui_theme import (
        NoWheelComboBox,
        NoWheelSpinBox,
        build_tooltip_qss,
        clamp_dialog_size,
        get_edn_palette,
    )
except ImportError:
    from ui_theme import (
        NoWheelComboBox,
        NoWheelSpinBox,
        build_tooltip_qss,
        clamp_dialog_size,
        get_edn_palette,
    )


class CardStylesDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.T = get_edn_palette()
        T = self.T
        is_night = T["dark"]
        muted_color = T["text_muted"]
        self.setObjectName("ednCardStylesDialog")
        self.setWindowTitle("Réglages Cartes EDN")
        self.setMinimumSize(460, 480)
        clamp_dialog_size(self, 540, 640)
        self.setStyleSheet(f"""
            QDialog#ednCardStylesDialog {{
                background-color: {T["bg_dialog"]};
                color: {T["text_main"]};
            }}
            QDialog#ednCardStylesDialog QLabel {{
                color: {T["text_main"]};
                background: transparent;
            }}
            QDialog#ednCardStylesDialog QCheckBox {{
                color: {T["text_main"]};
                spacing: 8px;
                background: transparent;
            }}
            QDialog#ednCardStylesDialog QCheckBox:disabled {{
                color: {T["text_muted"]};
            }}
            {build_tooltip_qss(T, "ednCardStylesDialog")}
        """)
        self.prefs = load_prefs()
        self._build_ui(is_night, muted_color)

    def _build_ui(self, is_night, muted_color):
        T = self.T
        outer_layout = QVBoxLayout(self)
        outer_layout.setContentsMargins(16, 16, 16, 14)
        outer_layout.setSpacing(10)

        title = QLabel("<h3>Réglages visuels des cartes</h3>")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        outer_layout.addWidget(title)

        desc = QLabel(
            "Ces réglages s'appliquent à toutes les cartes EDN. "
            "Ils sont enregistrés localement sur votre profil.<br>"
            f"<small style='color:{muted_color}'>Rechargez la carte courante après modification.</small>"
        )
        desc.setWordWrap(True)
        desc.setAlignment(Qt.AlignmentFlag.AlignCenter)
        outer_layout.addWidget(desc)

        sep = QFrame()
        sep.setFrameShape(QFrame.Shape.HLine)
        sep.setStyleSheet(f"border: none; border-top: 1px solid {T['border']}; max-height: 1px;")
        outer_layout.addWidget(sep)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setStyleSheet("QScrollArea { background: transparent; border: none; }")

        container = QWidget()
        container.setObjectName("scrollContent")
        container.setStyleSheet("QWidget#scrollContent { background: transparent; }")
        layout = QVBoxLayout(container)
        layout.setContentsMargins(2, 4, 8, 4)
        layout.setSpacing(10)

        # Toggle 1 : Couleur de rang sur le premier champ
        self.cb_rank = QCheckBox("Colorer la barre d'icône du premier champ selon le rang")
        self.cb_rank.setChecked(self.prefs.get("showRankBadge", DEFAULT_PREFS["showRankBadge"]))
        self.cb_rank.setToolTip(
            "Colore la barre verticale d'icône du premier champ en fonction du rang de la carte.\n"
            "Rouge = Rang A   Bleu = Rang B   Vert = Rang C   Gris = non classé"
        )
        layout.addWidget(self.cb_rank)

        rank_desc = QLabel(
            "<small>La barre verticale d'icône (gauche) prend la couleur du rang.<br>"
            "Rouge = Rang A (Essentiel) | Bleu = Rang B (Important) | Vert = Rang C.</small>"
        )
        rank_desc.setWordWrap(True)
        rank_desc.setStyleSheet(f"color: {muted_color};")
        rank_desc.setContentsMargins(24, 0, 0, 0)
        layout.addWidget(rank_desc)

        # Toggle 2 : Pictogrammes de matière (Desktop & Mobile)
        self.cb_icons = QCheckBox("Afficher les pictogrammes de matière sur cet ordinateur")
        self.cb_icons.setChecked(self.prefs.get("showSpecialtyIcon", DEFAULT_PREFS["showSpecialtyIcon"]))
        self.cb_icons.setToolTip(
            "Affiche les icônes des matières médicales concernées par la carte,\n"
            "juste au-dessus du recto."
        )
        layout.addWidget(self.cb_icons)

        self.cb_icons_mobile = QCheckBox("Afficher les pictogrammes de matière sur mobile")
        self.cb_icons_mobile.setChecked(self.prefs.get("showSpecialtyIconMobile", DEFAULT_PREFS["showSpecialtyIconMobile"]))
        self.cb_icons_mobile.setToolTip(
            "Affiche les icônes des matières médicales concernées par la carte\n"
            "lorsque vous révisez sur mobile."
        )
        layout.addWidget(self.cb_icons_mobile)

        icons_desc = QLabel(
            "<small>Ex : Cardiologie, Neurologie, Hématologie… "
            "Basé sur les tags de spécialité racine de la carte.</small>"
        )
        icons_desc.setWordWrap(True)
        icons_desc.setStyleSheet(f"color: {muted_color};")
        icons_desc.setContentsMargins(24, 0, 0, 0)
        layout.addWidget(icons_desc)

        # Toggle 2b : Étoiles "tombé" (Desktop & Mobile)
        self.cb_tombe_stars = QCheckBox("Afficher les étoiles « tombé » sur cet ordinateur")
        self.cb_tombe_stars.setChecked(self.prefs.get("showTombeStars", DEFAULT_PREFS["showTombeStars"]))
        self.cb_tombe_stars.setToolTip(
            "Affiche en haut à gauche des cartes (recto et verso) autant d'étoiles que d'occurrences\n"
            "d'annales où la carte est tombée (tag tombé::X-fois ; nombre maximal configurable, 3 par défaut ; sources dans Références)."
        )
        layout.addWidget(self.cb_tombe_stars)

        self.cb_tombe_stars_mobile = QCheckBox("Afficher les étoiles « tombé » sur mobile")
        self.cb_tombe_stars_mobile.setChecked(self.prefs.get("showTombeStarsMobile", DEFAULT_PREFS["showTombeStarsMobile"]))
        self.cb_tombe_stars_mobile.setToolTip(
            "Affiche les étoiles « tombé » en haut à gauche des cartes lorsque vous révisez sur mobile."
        )
        layout.addWidget(self.cb_tombe_stars_mobile)

        max_stars_row = QHBoxLayout()
        max_stars_row.setContentsMargins(24, 0, 0, 0)
        max_stars_label = QLabel("Nombre maximal d'étoiles affichées :")
        self.spin_max_tombe_stars = NoWheelSpinBox()
        self.spin_max_tombe_stars.setRange(1, 20)
        self.spin_max_tombe_stars.setValue(int(self.prefs.get("maxTombeStars", DEFAULT_PREFS["maxTombeStars"])))
        self.spin_max_tombe_stars.setSuffix(" ★")
        self.spin_max_tombe_stars.setMaximumWidth(80)
        self.spin_max_tombe_stars.setToolTip(
            "Nombre maximal d'étoiles « tombé » affichées en haut à gauche des cartes (3 par défaut)."
        )
        max_stars_row.addWidget(max_stars_label)
        max_stars_row.addWidget(self.spin_max_tombe_stars)
        max_stars_row.addStretch()
        layout.addLayout(max_stars_row)

        def _update_tombe_stars_state():
            self.spin_max_tombe_stars.setEnabled(
                self.cb_tombe_stars.isChecked() or self.cb_tombe_stars_mobile.isChecked()
            )

        self.cb_tombe_stars.stateChanged.connect(lambda _s: _update_tombe_stars_state())
        self.cb_tombe_stars_mobile.stateChanged.connect(lambda _s: _update_tombe_stars_state())
        _update_tombe_stars_state()

        # Toggle 3 : Encadrement selon drapeaux
        self.cb_flags = QCheckBox("Encadrer les cartes selon les drapeaux")
        self.cb_flags.setChecked(self.prefs.get("showFlagBorders", DEFAULT_PREFS["showFlagBorders"]))
        self.cb_flags.setToolTip(
            "Encadre la carte (recto et verso) de la couleur du drapeau Anki actif.\n"
            "Prend en charge les 7 drapeaux Anki (Rouge, Orange, Vert, Bleu, Rose, Turquoise, Violet)."
        )
        layout.addWidget(self.cb_flags)

        flags_desc = QLabel(
            "<small>La bordure extérieure des sections hérite de la couleur du drapeau. "
            "Désactivez ce réglage pour conserver la bordure neutre.</small>"
        )
        flags_desc.setWordWrap(True)
        flags_desc.setStyleSheet(f"color: {muted_color};")
        flags_desc.setContentsMargins(24, 0, 0, 0)
        layout.addWidget(flags_desc)

        # Toggle 3b : Drapeau virtuel (indenté proprement via widget/layout)
        vf_container = QWidget()
        vf_layout = QVBoxLayout(vf_container)
        vf_layout.setContentsMargins(24, 0, 0, 0)
        vf_layout.setSpacing(6)

        self.cb_virtual_flag = QCheckBox("Drapeau virtuel pour les cartes inconnues")
        self.cb_virtual_flag.setChecked(self.prefs.get("virtualBlueFlagForNewCards", DEFAULT_PREFS["virtualBlueFlagForNewCards"]))
        self.cb_virtual_flag.setToolTip(
            "Si activé, les cartes new (jamais vues) et suspendues affichent une bordure de couleur dans les aperçus.\n"
            "Nécessite que « Encadrer les cartes selon les drapeaux » soit activé.\n"
            "Un drapeau Anki réel reste prioritaire sur ce drapeau virtuel."
        )
        vf_layout.addWidget(self.cb_virtual_flag)

        self.flag_colors_widget = QWidget()
        flag_colors_layout = QGridLayout(self.flag_colors_widget)
        flag_colors_layout.setContentsMargins(16, 2, 10, 2)
        flag_colors_layout.setHorizontalSpacing(10)
        flag_colors_layout.setVerticalSpacing(6)

        label_new = QLabel("Couleur cartes <b>New</b> :")
        self.combo_flag_new = NoWheelComboBox()
        for flag_id, label in ANKI_FLAGS:
            self.combo_flag_new.addItem(label, flag_id)
        current_new = self.prefs.get("virtual_flag_color_new", DEFAULT_PREFS["virtual_flag_color_new"])
        idx_new = self.combo_flag_new.findData(current_new)
        if idx_new >= 0:
            self.combo_flag_new.setCurrentIndex(idx_new)

        label_sus = QLabel("Couleur cartes <b>Suspendues</b> :")
        self.combo_flag_sus = NoWheelComboBox()
        for flag_id, label in ANKI_FLAGS:
            self.combo_flag_sus.addItem(label, flag_id)
        current_sus = self.prefs.get("virtual_flag_color_suspended", DEFAULT_PREFS["virtual_flag_color_suspended"])
        idx_sus = self.combo_flag_sus.findData(current_sus)
        if idx_sus >= 0:
            self.combo_flag_sus.setCurrentIndex(idx_sus)

        flag_colors_layout.addWidget(label_new, 0, 0)
        flag_colors_layout.addWidget(self.combo_flag_new, 0, 1)
        flag_colors_layout.addWidget(label_sus, 1, 0)
        flag_colors_layout.addWidget(self.combo_flag_sus, 1, 1)

        vf_layout.addWidget(self.flag_colors_widget)

        self.cb_dual_flags_review = QCheckBox("Double drapeau en révision : virtuel (50%) + réel (50%)")
        self.cb_dual_flags_review.setChecked(self.prefs.get("reviewDualFlags", False))
        self.cb_dual_flags_review.setToolTip(
            "Pour les cartes ayant un drapeau réel ET un drapeau virtuel (nouvelle carte),\n"
            "divise l'encadrement en révision : drapeau virtuel à gauche (50%) et drapeau réel à droite (50%)."
        )
        vf_layout.addWidget(self.cb_dual_flags_review)

        self.cb_preview_dual_flags = QCheckBox("Double drapeau dans les aperçus : virtuel (50%) + réel (50%)")
        self.cb_preview_dual_flags.setChecked(self.prefs.get("previewDualFlags", False))
        self.cb_preview_dual_flags.setToolTip(
            "Pour les cartes qui ont un drapeau réel ET un statut virtuel (nouvelle ou suspendue),\n"
            "divise l'encadrement en deux : drapeau virtuel à gauche (50%) et drapeau réel à droite (50%)."
        )
        vf_layout.addWidget(self.cb_preview_dual_flags)

        virtual_flag_desc = QLabel(
            "<small>Couleur utilisée pour les cartes sans drapeau ou en mode double drapeau.</small>"
        )
        virtual_flag_desc.setWordWrap(True)
        virtual_flag_desc.setStyleSheet(f"color: {muted_color};")
        virtual_flag_desc.setContentsMargins(16, 0, 0, 0)
        vf_layout.addWidget(virtual_flag_desc)

        layout.addWidget(vf_container)

        def _update_virtual_flags_state():
            flags_enabled = self.cb_flags.isChecked()
            self.cb_virtual_flag.setEnabled(flags_enabled)
            vf_enabled = flags_enabled and self.cb_virtual_flag.isChecked()
            self.flag_colors_widget.setEnabled(vf_enabled)
            self.cb_dual_flags_review.setEnabled(vf_enabled)
            self.cb_preview_dual_flags.setEnabled(vf_enabled)

        self.cb_flags.stateChanged.connect(lambda state: _update_virtual_flags_state())
        self.cb_virtual_flag.stateChanged.connect(lambda state: _update_virtual_flags_state())
        _update_virtual_flags_state()

        # ── Groupe : Formatage visuel automatique ──
        sep_fmt = QFrame()
        sep_fmt.setFrameShape(QFrame.Shape.HLine)
        sep_fmt.setStyleSheet(f"border: none; border-top: 1px solid {T['border']}; max-height: 1px;")
        layout.addWidget(sep_fmt)

        fmt_title = QLabel("<b>Formatage visuel automatique</b>")
        layout.addWidget(fmt_title)

        fmt_desc = QLabel(
            "<small>Personnalisez ou désactivez les règles de mise en page automatique appliquées à vos cartes.</small>"
        )
        fmt_desc.setWordWrap(True)
        fmt_desc.setStyleSheet(f"color: {muted_color};")
        layout.addWidget(fmt_desc)

        self.cb_clean_duplicate_br = QCheckBox("Compresser les sauts de ligne multiples consécutifs")
        self.cb_clean_duplicate_br.setChecked(self.prefs.get("cleanDuplicateLineBreaks", True))
        self.cb_clean_duplicate_br.setToolTip(
            "Si activé (par défaut), remplace les suites de sauts de ligne consécutifs (<br><br>) par un saut unique.\n"
            "Si désactivé, préserve l'intégralité des sauts de ligne et lignes vides de vos cartes."
        )
        layout.addWidget(self.cb_clean_duplicate_br)

        self.cb_auto_lb_linked = QCheckBox("Saut de ligne automatique après chaque carte liée")
        self.cb_auto_lb_linked.setChecked(self.prefs.get("autoLineBreakLinkedCards", True))
        self.cb_auto_lb_linked.setToolTip(
            "Si activé, insère automatiquement un saut de ligne après chaque carte liée et nettoie les sauts en début/fin de section."
        )
        layout.addWidget(self.cb_auto_lb_linked)

        self.cb_auto_cap_fields = QCheckBox("Mettre en majuscule la première lettre des champs et des puces")
        self.cb_auto_cap_fields.setChecked(self.prefs.get("autoCapitalizeFields", True))
        self.cb_auto_cap_fields.setToolTip(
            "Si activé, met automatiquement en majuscule la première lettre de chaque champ et de chaque puce."
        )
        layout.addWidget(self.cb_auto_cap_fields)

        self.cb_auto_cap_linked = QCheckBox("Mettre en majuscule la première lettre des cartes liées")
        self.cb_auto_cap_linked.setChecked(self.prefs.get("autoCapitalizeLinkedCards", True))
        self.cb_auto_cap_linked.setToolTip(
            "Si activé, met automatiquement en majuscule le premier mot de chaque entrée de carte liée."
        )
        layout.addWidget(self.cb_auto_cap_linked)

        self.cb_clean_clipboard = QCheckBox("Nettoyer les styles de couleur et de fond au copier-coller")
        self.cb_clean_clipboard.setChecked(self.prefs.get("cleanClipboardFormatting", True))
        self.cb_clean_clipboard.setToolTip(
            "Si activé, supprime les couleurs et styles d'arrière-plan résiduels lors de la copie du texte d'une carte."
        )
        layout.addWidget(self.cb_clean_clipboard)

        self.cb_symbol_tooltips = QCheckBox("Infobulles explicatives au survol des symboles et abréviations")
        self.cb_symbol_tooltips.setChecked(self.prefs.get("showSymbolTooltips", True))
        self.cb_symbol_tooltips.setToolTip(
            "Entoure automatiquement les symboles (☐, ◊, ∀, ¬...) et abréviations médicales (PDCB, TMO, aTDM...)\n"
            "d'une infobulle explicative au survol de la souris pendant la révision."
        )
        layout.addWidget(self.cb_symbol_tooltips)

        # Info synchronisation multi-appareils
        sentinel_info = QLabel(
            "<small><b>Synchronisation multi-appareils :</b> les préférences sont enregistrées localement "
            "(<code>edn_card_prefs.json</code>) et synchronisées automatiquement avec vos appareils mobiles "
            "via <code>collection.media/_edn_prefs.js</code>.</small>"
        )
        sentinel_info.setWordWrap(True)
        sentinel_info.setStyleSheet(
            f"background: {T['success_bg']}; border: 1px solid {T['success_border']}; border-radius: 6px; "
            f"padding: 8px 10px; color: {T['success']};"
        )
        layout.addWidget(sentinel_info)
        layout.addStretch()

        scroll.setWidget(container)
        outer_layout.addWidget(scroll, 1)

        # Boutons fixes en pied de page
        btn_layout = QHBoxLayout()
        btn_layout.setSpacing(10)
        btn_layout.addStretch()

        cancel_btn = QPushButton("Annuler")
        cancel_btn.setStyleSheet(f"""
            QPushButton {{
                background-color: {T['btn_sec_bg']}; color: {T['text_main']};
                border: 1px solid {T['btn_sec_border']};
                padding: 8px 18px; border-radius: 6px; font-weight: 600;
            }}
            QPushButton:hover {{ background-color: {T['btn_sec_hover']}; }}
        """)
        cancel_btn.clicked.connect(self.reject)
        btn_layout.addWidget(cancel_btn)

        save_btn = QPushButton("Enregistrer")
        save_btn.setDefault(True)
        save_btn.setStyleSheet(f"""
            QPushButton {{
                background-color: {T['accent']}; color: {T['accent_text']};
                padding: 8px 20px; border: none; border-radius: 6px;
                font-weight: 700;
            }}
            QPushButton:hover {{ background-color: {T['accent_hover']}; }}
        """)
        save_btn.clicked.connect(self._save)
        btn_layout.addWidget(save_btn)

        outer_layout.addLayout(btn_layout)

    def _save(self):
        self.prefs["showRankBadge"]     = self.cb_rank.isChecked()
        self.prefs["showSpecialtyIcon"] = self.cb_icons.isChecked()
        self.prefs["showSpecialtyIconMobile"] = self.cb_icons_mobile.isChecked()
        self.prefs["showTombeStars"] = self.cb_tombe_stars.isChecked()
        self.prefs["showTombeStarsMobile"] = self.cb_tombe_stars_mobile.isChecked()
        self.prefs["maxTombeStars"] = self.spin_max_tombe_stars.value()
        self.prefs["showFlagBorders"]   = self.cb_flags.isChecked()
        self.prefs["virtualBlueFlagForNewCards"] = self.cb_virtual_flag.isChecked()
        self.prefs["virtual_flag_color_new"] = self.combo_flag_new.currentData()
        self.prefs["virtual_flag_color_suspended"] = self.combo_flag_sus.currentData()
        self.prefs["reviewDualFlags"]   = self.cb_dual_flags_review.isChecked()
        self.prefs["previewDualFlags"]  = self.cb_preview_dual_flags.isChecked()
        self.prefs["cleanDuplicateLineBreaks"] = self.cb_clean_duplicate_br.isChecked()
        self.prefs["autoLineBreakLinkedCards"] = self.cb_auto_lb_linked.isChecked()
        self.prefs["autoCapitalizeFields"] = self.cb_auto_cap_fields.isChecked()
        self.prefs["autoCapitalizeLinkedCards"] = self.cb_auto_cap_linked.isChecked()
        self.prefs["cleanClipboardFormatting"] = self.cb_clean_clipboard.isChecked()
        self.prefs["showSymbolTooltips"] = self.cb_symbol_tooltips.isChecked()
        save_prefs(self.prefs)
        _push_prefs_to_webview()
        tooltip("Préférences cartes sauvegardées !")
        self.accept()


def open_card_styles_dialog():
    try:
        if __package__:
            from .settings_dialog import EDNSettingsDialog
        else:
            from settings_dialog import EDNSettingsDialog
        dlg = EDNSettingsDialog(mw, initial_tab=2)
        dlg.exec()
    except Exception:
        dlg = CardStylesDialog(mw)
        dlg.exec()


# ─────────────────────────────────────────────
#  Synchronisation multi-appareils via _edn_prefs.js
# ─────────────────────────────────────────────

def _sync_prefs_from_media_file():
    """
    Lit le fichier _edn_prefs.js dans le dossier média.
    N'écrase les préférences locales QUE si elles n'existent pas encore (premier démarrage/
    appareil sans JSON local). Si le JSON local existe, il est la source de vérité.
    """
    try:
        import re
        if not mw.col:
            return

        # Si le fichier JSON local existe déjà, il est prioritaire : on ne le remplace jamais.
        local_path = _prefs_file()
        if local_path and os.path.exists(local_path):
            return

        media_dir = mw.col.media.dir()
        js_path = os.path.join(media_dir, "_edn_prefs.js")
        if not os.path.exists(js_path):
            return

        with open(js_path, "r", encoding="utf-8") as f:
            content = f.read().strip()

        match = re.search(r"var\s+edn_prefs\s*=\s*(\{.*?\})\s*;?", content, re.DOTALL)
        if match:
            prefs_str = match.group(1)
            prefs = json.loads(prefs_str)
            if prefs:
                merged_prefs = {**DEFAULT_PREFS, **prefs}
                with open(local_path, "w", encoding="utf-8") as f:
                    json.dump(merged_prefs, f, ensure_ascii=False, indent=2)
                global _CACHED_PREFS
                _CACHED_PREFS = merged_prefs
                print(f"[EDN Card Styles] Prefs initialisees depuis _edn_prefs.js (premier demarrage)")
    except Exception as e:
        print(f"[EDN Card Styles] Erreur sync depuis _edn_prefs.js: {e}")


def setup_card_styles_menu():
    """Obsolète : Les réglages de cartes sont directement accessibles via Paramètres EDN."""
    pass

def _on_profile_opened():
    global _CACHED_PREFS, _CACHED_PREFS_PATH, _CACHED_PREFS_MTIME
    _CACHED_PREFS = None
    _CACHED_PREFS_PATH = None
    _CACHED_PREFS_MTIME = None
    # 1) Initialiser depuis _edn_prefs.js uniquement si le JSON local est absent (premier démarrage sur cet appareil)
    _sync_prefs_from_media_file()
    # 2) Toujours (ré)écrire le _edn_prefs.js depuis le JSON local — le JSON local est la source de vérité
    try:
        p = load_prefs()
        _write_prefs_to_media_folder(p)
    except Exception as e:
        print(f"[EDN Card Styles] Erreur ecriture demarrage: {e}")


def init_card_styles():
    """Initialise les hooks du reviewer."""
    if getattr(mw, "_edn_card_styles_hooks_registered", False):
        return
    mw._edn_card_styles_hooks_registered = True
    gui_hooks.reviewer_did_show_question.append(_on_reviewer_did_show_question)
    gui_hooks.card_will_show.append(_on_card_will_show)
    gui_hooks.profile_did_open.append(_on_profile_opened)
    gui_hooks.sync_did_finish.append(_sync_prefs_from_media_file)
    print("[EDN Card Styles] Hooks installes avec succes.")
