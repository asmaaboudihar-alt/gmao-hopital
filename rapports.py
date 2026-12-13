"""Documents PDF : rapport d'intervention et fiche d'identification d'équipement."""
from pathlib import Path
from fpdf import FPDF

HOPITAL = "Centre Hospitalier - Service de maintenance biomédicale"
LOGO = Path(__file__).parent / "assets" / "logo.png"

def _s(x):
    return str(x if x is not None else "").encode("latin-1", "replace").decode("latin-1")

class _PDF(FPDF):
    def header(self):
        if LOGO.exists():
            self.image(str(LOGO), 10, 8, 18)
            self.set_x(32)
        self.set_font("Helvetica", "B", 12)
        self.cell(0, 8, _s(HOPITAL), new_x="LMARGIN", new_y="NEXT")
        self.ln(4)
    def footer(self):
        self.set_y(-12)
        self.set_font("Helvetica", "I", 8)
        self.cell(0, 6, f"Page {self.page_no()}", align="C")

def _title(pdf, t):
    pdf.set_font("Helvetica", "B", 15)
    pdf.set_fill_color(30, 80, 130); pdf.set_text_color(255)
    pdf.cell(0, 10, _s(t), fill=True, align="C", new_x="LMARGIN", new_y="NEXT")
    pdf.set_text_color(0); pdf.ln(4)

def _kv(pdf, rows):
    for k, v in rows:
        pdf.set_font("Helvetica", "B", 10); pdf.cell(55, 7, _s(k), border=1)
        pdf.set_font("Helvetica", "", 10); pdf.cell(0, 7, _s(v), border=1, new_x="LMARGIN", new_y="NEXT")
    pdf.ln(3)

def _table(pdf, headers, widths, rows):
    pdf.set_font("Helvetica", "B", 9); pdf.set_fill_color(220, 230, 240)
    for h, w in zip(headers, widths):
        pdf.cell(w, 7, _s(h), border=1, fill=True)
    pdf.ln()
    pdf.set_font("Helvetica", "", 9)
    for r in rows:
        for v, w in zip(r, widths):
            pdf.cell(w, 7, _s(v)[: int(w / 1.9)], border=1)
        pdf.ln()
    pdf.ln(3)

def rapport_intervention(iv, pieces):
    pdf = _PDF(); pdf.add_page(); _title(pdf, f"RAPPORT D'INTERVENTION N° {iv['id']}")
    _kv(pdf, [("Service", iv["service"]), ("Équipement", iv["equipement"]), ("N° de série", iv["n_serie"]),
              ("Type d'intervention", iv["type"]), ("Cause de défaillance", iv["cause"] or "-"),
              ("Début", iv["date_debut"]), ("Fin", iv["date_fin"]), ("Durée (h)", iv["duree_h"]),
              ("Intervenant", iv["intervenant"]), ("Statut", iv["statut"])])
    pdf.set_font("Helvetica", "B", 10); pdf.cell(0, 7, "Description des actions effectuées", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 10); pdf.multi_cell(0, 6, _s(iv["description"] or "-"), border=1); pdf.ln(3)
    pdf.set_font("Helvetica", "B", 10); pdf.cell(0, 7, "Pièces fournies ou échangées", new_x="LMARGIN", new_y="NEXT")
    _table(pdf, ["Désignation", "Qté", "Prix unitaire"], [100, 25, 40],
           [(p.designation, p.qte, f"{p.prix:.2f}") for p in pieces.itertuples()] or [("-", "", "")])
    _kv(pdf, [("Coût main d'oeuvre (MAD)", f"{iv['cout_mo']:.2f}"), ("Coût pièces (MAD)", f"{iv['cout_pieces']:.2f}"),
              ("Coût total (MAD)", f"{iv['cout_total']:.2f}")])
    pdf.ln(8)
    for t in ["Signature intervenant", "Signature responsable du service"]:
        pdf.cell(90, 25, t, border=1, align="C")
    return bytes(pdf.output())

def fiche_equipement(eq, ivs, kpi):
    pdf = _PDF(); pdf.add_page(); _title(pdf, "FICHE D'IDENTIFICATION D'ÉQUIPEMENT")
    _kv(pdf, [("Service", eq["service"]), ("Désignation", eq["designation"]), ("N° de série", eq["n_serie"]),
              ("Marque / Modèle", f"{eq['marque']} / {eq['modele']}"), ("Catégorie", eq["categorie"]),
              ("N° de marché", eq["n_marche"]), ("Fournisseur", eq["fournisseur"]), ("État", eq["etat"]),
              ("Date d'installation", eq["date_installation"]), ("Mise en service", eq["date_mise_service"]),
              ("Garantie (ans)", eq["garantie_ans"])])
    pdf.set_font("Helvetica", "B", 11); pdf.cell(0, 8, "Indicateurs de performance", new_x="LMARGIN", new_y="NEXT")
    f = lambda v, u="": "-" if v != v else f"{v:.1f}{u}"
    _kv(pdf, [("Nombre de pannes", int(kpi["nb"])), ("MTBF (h)", f(kpi["mtbf"])), ("MTTR (h)", f(kpi["mttr"])),
              ("Disponibilité", f"{kpi['dispo']*100:.2f} %")])
    pdf.set_font("Helvetica", "B", 11); pdf.cell(0, 8, "Historique des interventions", new_x="LMARGIN", new_y="NEXT")
    _table(pdf, ["N°", "Date", "Type", "Cause", "Durée (h)", "Coût (MAD)"], [12, 38, 28, 52, 24, 30],
           [(r.id, str(r.date_debut)[:16], r.type, r.cause, r.duree_h, f"{r.cout_total:.0f}") for r in ivs.itertuples()])
    return bytes(pdf.output())
