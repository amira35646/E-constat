import logging
import tempfile
from pathlib import Path

from django.core.files.base import ContentFile
from django.utils import timezone

from . import ia
from .models import AnalyseIA, Photo

logger = logging.getLogger(__name__)


def _supprimer_si_temporaire(fichier):
    """Supprime le fichier Grad-CAM s'il a été créé dans le dossier temporaire du système."""
    try:
        if fichier.resolve().is_relative_to(Path(tempfile.gettempdir()).resolve()):
            fichier.unlink(missing_ok=True)
    except OSError:
        pass


VERDICTS_ATTENDUS = {
    AnalyseIA.Verdict.AUTHENTIQUE.value,
    AnalyseIA.Verdict.SUSPECTE.value,
    AnalyseIA.Verdict.INCERTAIN.value,
    AnalyseIA.Verdict.NON_VOITURE.value,

}


def analyser_photo(photo):
    """Analyse une photo avec le module IA et enregistre le résultat."""
    analyse, _ = AnalyseIA.objects.get_or_create(photo=photo)

    try:
        resultat = ia.analyser_image(photo.image.path)

        verdict = resultat['verdict']
        score = float(resultat['score'])
        if verdict not in VERDICTS_ATTENDUS or not 0 <= score <= 1:
            raise ValueError(f"Réponse IA invalide : {resultat!r}")

        analyse.verdict = verdict
        analyse.score = score
        analyse.details = resultat.get('details') or {}

        gradcam = resultat.get('gradcam')
        if gradcam:
            fichier = Path(gradcam)
            analyse.gradcam.save(fichier.name, ContentFile(fichier.read_bytes()), save=False)
            _supprimer_si_temporaire(fichier)

        analyse.analyse_le = timezone.now()

    except Exception:
        # L'analyse ne doit jamais empêcher l'enregistrement de la photo
        logger.exception("Échec de l'analyse IA de la photo %s", photo.pk)
        analyse.verdict = AnalyseIA.Verdict.ERREUR
        analyse.score = None

    analyse.save()
    return analyse


def ajouter_photos(partie, fichiers):
    """Enregistre les photos d'une partie puis les analyse. Retourne la liste des analyses."""
    analyses = []
    for fichier in fichiers:
        photo = Photo.objects.create(partie=partie, image=fichier)
        analyses.append(analyser_photo(photo))
    return analyses