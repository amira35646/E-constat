import io
from xml.sax.saxutils import escape

from django.utils import timezone
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.lib.utils import ImageReader
from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

BLEU = colors.HexColor('#1f5fbf')
JAUNE = colors.HexColor('#e0a000')

styles = getSampleStyleSheet()
S_TITRE = ParagraphStyle('titre', parent=styles['Title'], fontSize=18, spaceAfter=4)
S_SOUS = ParagraphStyle('sous', parent=styles['Normal'], fontSize=9, textColor=colors.grey, alignment=1)
S_H2 = ParagraphStyle('h2', parent=styles['Heading2'], fontSize=12, spaceBefore=10, spaceAfter=4)
S_TXT = ParagraphStyle('txt', parent=styles['Normal'], fontSize=9.5, leading=13)
S_PETIT = ParagraphStyle('petit', parent=styles['Normal'], fontSize=8, textColor=colors.grey)


def _p(texte, style=S_TXT):
    return Paragraph(escape(str(texte or '—')).replace('\n', '<br/>'), style)


def _fmt_date(d):
    return timezone.localtime(d).strftime('%d/%m/%Y à %H:%M') if d else '—'


def _bloc_partie(partie, couleur):
    if partie is None:
        return [Paragraph("Conducteur B : n'a pas encore rejoint le constat.", S_TXT)]

    v = getattr(partie, 'vehicule', None)
    statut = f"Validée le {_fmt_date(partie.date_validation)}" if partie.valide else "Non validée"

    lignes = [
        ['Nom', _p(f"{partie.prenom} {partie.nom}"), 'Téléphone', _p(partie.telephone)],
        ['Adresse', _p(partie.adresse), 'Permis', _p(partie.numero_permis)],
    ]
    if v:
        lignes += [
            ['Véhicule', _p(f"{v.marque} {v.modele}"), 'Immatriculation', _p(v.immatriculation)],
            ['Assurance', _p(v.compagnie_assurance), 'N° de police', _p(v.numero_police)],
        ]
    t = Table(lignes, colWidths=[2.3 * cm, 6.2 * cm, 3 * cm, 5.5 * cm])
    t.setStyle(TableStyle([
        ('FONTSIZE', (0, 0), (-1, -1), 9),
        ('TEXTCOLOR', (0, 0), (0, -1), colors.grey),
        ('TEXTCOLOR', (2, 0), (2, -1), colors.grey),
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('LINEBELOW', (0, 0), (-1, -1), 0.25, colors.lightgrey),
        ('LINEBEFORE', (0, 0), (0, -1), 3, couleur),
    ]))

    elements = [t, Spacer(1, 4)]
    if v and v.degats:
        elements.append(Paragraph('<b>Dégâts apparents :</b>', S_TXT))
        elements.append(_p(v.degats))
    if partie.circonstances:
        elements.append(Spacer(1, 3))
        elements.append(Paragraph("<b>Circonstances :</b>", S_TXT))
        elements.append(_p(partie.circonstances))
    elements.append(Spacer(1, 3))
    elements.append(Paragraph(f"<b>Statut :</b> {escape(statut)}", S_TXT))
    elements.append(_bloc_photos(partie))
    return elements


def _bloc_photos(partie):
    photos = list(partie.photos.select_related('analyse'))
    if not photos:
        return Paragraph("Aucune photo jointe.", S_PETIT)

    cellules = []
    for photo in photos:
        try:
            largeur, hauteur = ImageReader(photo.image.path).getSize()
            ratio = min(7.5 * cm / largeur, 5.5 * cm / hauteur)
            img = Image(photo.image.path, width=largeur * ratio, height=hauteur * ratio)
        except Exception:
            img = Paragraph("(image illisible)", S_PETIT)

        legende = "Analyse IA : non effectuée"
        analyse = getattr(photo, 'analyse', None)
        if analyse:
            legende = f"Analyse IA : {analyse.get_verdict_display()}"
            if analyse.score is not None:
                legende += f" (probabilité d'authenticité {analyse.score * 100:.0f} %)"
        cellules.append([img, Paragraph(escape(legende), S_PETIT)])

    # 2 photos par ligne
    lignes = []
    for i in range(0, len(cellules), 2):
        paire = cellules[i:i + 2]
        while len(paire) < 2:
            paire.append(['', ''])
        lignes.append([paire[0][0], paire[1][0]])
        lignes.append([paire[0][1], paire[1][1]])

    t = Table(lignes, colWidths=[8.5 * cm, 8.5 * cm])
    t.setStyle(TableStyle([('VALIGN', (0, 0), (-1, -1), 'TOP'),
                           ('BOTTOMPADDING', (0, 1), (-1, 1), 8)]))
    return t


def _pied(canvas, doc):
    canvas.saveState()
    canvas.setFont('Helvetica', 8)
    canvas.setFillColor(colors.grey)
    canvas.drawString(2 * cm, 1.2 * cm, f"Constat {doc.constat_code} - généré le "
                      f"{timezone.localtime().strftime('%d/%m/%Y %H:%M')}")
    canvas.drawRightString(A4[0] - 2 * cm, 1.2 * cm, f"Page {doc.page}")
    canvas.restoreState()


def generer_pdf_constat(constat):
    """Renvoie le PDF du constat sous forme de bytes."""
    tampon = io.BytesIO()
    doc = SimpleDocTemplate(tampon, pagesize=A4, leftMargin=2 * cm, rightMargin=2 * cm,
                            topMargin=1.8 * cm, bottomMargin=2 * cm,
                            title=f"Constat amiable {constat.code}")
    doc.constat_code = constat.code

    el = [
        Paragraph("CONSTAT AMIABLE D'ACCIDENT", S_TITRE),
        Paragraph(f"Référence : <b>{constat.code}</b> &nbsp;|&nbsp; Statut : "
                  f"{escape(constat.get_statut_display())}", S_SOUS),
        Spacer(1, 10),
        Paragraph("Circonstances générales", S_H2),
        Table([
            ['Date et heure', _p(_fmt_date(constat.date_accident))],
            ['Lieu', _p(constat.lieu)],
        ], colWidths=[3 * cm, 14 * cm], style=TableStyle([
            ('FONTSIZE', (0, 0), (-1, -1), 9),
            ('TEXTCOLOR', (0, 0), (0, -1), colors.grey),
            ('LINEBELOW', (0, 0), (-1, -1), 0.25, colors.lightgrey),
        ])),
        Paragraph("Conducteur A", S_H2),
        *_bloc_partie(constat.partie_a, BLEU),
        Paragraph("Conducteur B", S_H2),
        *_bloc_partie(constat.partie_b, JAUNE),
        Spacer(1, 12),
        Paragraph(
            "Les analyses automatiques des photos sont une aide à la vérification : "
            "un verdict « suspecte » ou « à vérifier » doit être confirmé par un expert "
            "et ne constitue pas une preuve de fraude.", S_PETIT),
    ]
    if not constat.est_complet:
        el.insert(2, Paragraph("<font color='#c0392b'>Document provisoire : "
                               "toutes les parties n'ont pas encore validé.</font>", S_SOUS))

    doc.build(el, onFirstPage=_pied, onLaterPages=_pied)
    return tampon.getvalue()