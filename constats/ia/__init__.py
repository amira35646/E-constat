"""
Interface entre l'application et le module d'intelligence artificielle.

CONTRAT utilisé par constats/services.py :

    analyser_image(chemin_fichier: str) -> dict

    Sortie : {
        "verdict": "authentique", "suspecte", "incertain" ou "non_voiture",
        "score":   nombre entre 0 et 1 : probabilité que la photo soit VRAIE,
                   pour tous les verdicts (bas = probablement truquée,
                   haut = probablement authentique),
        "gradcam": chemin d'une image Grad-CAM, ou None,
        "details": dictionnaire enregistré tel quel (avis de chaque détecteur),
    }
    En cas de problème, la fonction lève une exception : l'application
    enregistre alors le verdict « erreur » sans planter.

Mode choisi dans settings.py (facultatif) :
    IA_MODE = 'modele'       # valeur par défaut : le vrai détecteur (ia/detecteur.py)
    IA_MODE = 'simulateur'   # démonstration sans modèle
"""
import hashlib
from pathlib import Path

from django.conf import settings


def analyser_image(chemin_fichier):
    if getattr(settings, 'IA_MODE', 'modele') == 'simulateur':
        return _simuler(chemin_fichier)

    # Import tardif : PyTorch et les modèles ne sont chargés qu'à la première analyse,
    # pas au démarrage du serveur
    from . import detecteur

    r = detecteur.analyser(chemin_fichier)

    # Selon la version de detecteur.py, la probabilité s'appelle « p_vraie » ou « score »
    p_vraie = float(r['p_vraie'] if 'p_vraie' in r else r['score'])
    verdict = r['verdict']

    return {
        'verdict': verdict,
        'score': round(p_vraie, 4),    # toujours la probabilité d'authenticité
        'gradcam': None,
        'details': {
            'p_vraie': round(p_vraie, 4),
            'avis_clip': round(r['p_clip'], 4),
            'avis_resnet': round(r['p_resnet'], 4),
            'p_voiture': round(r['p_voiture'], 4),
            'ne_semble_pas_etre_une_voiture': verdict == 'non_voiture',
        },
    }


def _simuler(chemin_fichier):
    """SIMULATEUR : « suspecte » si le nom du fichier contient « fake », « incertain » s'il contient « incertain »."""
    chemin = Path(chemin_fichier)
    empreinte = int(hashlib.sha256(chemin.read_bytes()).hexdigest(), 16)
    nom = chemin.name.lower()
    if 'fake' in nom:
        verdict = 'suspecte'
        score = 0.05 + (empreinte % 25) / 100      # 0.05 à 0.29
    elif 'incertain' in nom:
        verdict = 'incertain'
        score = 0.40 + (empreinte % 20) / 100      # 0.40 à 0.59
    else:
        verdict = 'authentique'
        score = 0.70 + (empreinte % 30) / 100      # 0.70 à 0.99
    return {'verdict': verdict, 'score': round(score, 2), 'gradcam': None,
            'details': {'mode': 'simulateur'}}