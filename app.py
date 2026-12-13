"""GMAO hospitalière – Streamlit. Lancer : streamlit run app.py"""
import re, sqlite3
from datetime import date, datetime, timedelta
import pandas as pd, plotly.express as px, streamlit as st
import db, indicateurs as ind, rapports

st.set_page_config(page_title="GMAO Hôpital", page_icon="🏥", layout="wide")
db.init_db()
ADMIN = lambda: st.session_state.get("role") == "admin"

def opts(sql, label):
    """Liste déroulante {libellé: id} à partir d'une requête."""
    df = db.query(sql)
    return {label(r): r.id for r in df.itertuples()}

def eq_options(service=None):
    sql = """SELECT e.id, e.n_serie, e.designation, s.nom AS service FROM equipement e
             JOIN service s ON s.id=e.service_id"""
    df = db.query(sql)
    if service and service != "Tous":
        df = df[df.service == service]
    return {f"{r.n_serie} – {r.designation} ({r.service})": r.id for r in df.itertuples()}

def services_list():
    return db.query("SELECT nom FROM service ORDER BY nom").nom.tolist()

# ------------------------------------------------------------------ connexion
def login():
    st.title("🏥 GMAO – Maintenance biomédicale hospitalière")
    with st.form("login"):
        u = st.text_input("Nom d'utilisateur")
        p = st.text_input("Mot de passe", type="password")
        if st.form_submit_button("Se connecter"):
            r = db.query("SELECT * FROM utilisateur WHERE username=?", (u,))
            if len(r) and db.check_pw(p, r.iloc[0]["password"]):
                st.session_state.user, st.session_state.role = r.iloc[0]["username"], r.iloc[0]["role"]
                st.rerun()
            st.error("Identifiants incorrects")
    st.caption("Démo : admin / admin123 (accès complet) · technicien / tech123 (accès limité)")

# ------------------------------------------------------------------ tableau de bord
def page_dashboard():
    st.header("📊 Tableau de bord")
    c1, c2 = st.columns(2)
    service = c1.selectbox("Service", ["Tous"] + services_list())
    hpj = c2.slider("Heures de fonctionnement par jour", 1, 24, 24)
    k = ind.calcul(hpj, service)
    iv = db.interventions_df()
    if service != "Tous":
        iv = iv[iv.service == service]
    eq = db.query("SELECT e.etat, s.nom AS service FROM equipement e JOIN service s ON s.id=e.service_id")
    if service != "Tous":
        eq = eq[eq.service == service]
    m = st.columns(5)
    m[0].metric("Équipements", len(eq))
    m[1].metric("En panne", int((eq.etat == "En panne").sum()))
    m[2].metric("Pannes (correctives)", int((iv.type == "Corrective").sum()))
    m[3].metric("Coût total (MAD)", f"{iv.cout_total.sum():,.0f}")
    m[4].metric("Disponibilité moyenne", f"{k.dispo.mean()*100:.2f} %" if len(k) else "-")

    a, b = st.columns(2)
    pan = k.groupby("service").nb.sum().reset_index()
    a.plotly_chart(px.bar(pan, x="service", y="nb", title="Pannes par service",
                          labels={"nb": "Pannes", "service": ""}), width="stretch")
    b.plotly_chart(px.bar(k.sort_values("dispo"), x="dispo", y="designation", color="service", orientation="h",
                          title="Disponibilité par équipement", labels={"dispo": "Disponibilité", "designation": ""}),
                   width="stretch")
    if len(iv):
        iv = iv.assign(mois=pd.to_datetime(iv.date_debut).dt.strftime("%Y-%m"))
        cm = iv.groupby("mois")[["cout_mo", "cout_pieces"]].sum().reset_index()
        a.plotly_chart(px.bar(cm, x="mois", y=["cout_mo", "cout_pieces"], title="Coûts de maintenance par mois (MAD)",
                              labels={"value": "MAD", "variable": ""}), width="stretch")
        b.plotly_chart(px.pie(iv, names="type", title="Répartition des interventions"), width="stretch")
    st.subheader("Indicateurs par équipement")
    t = k[["service", "n_serie", "designation", "nb", "mtbf", "mttr", "taux_def", "dispo"]].copy()
    t.columns = ["Service", "N° série", "Équipement", "Pannes", "MTBF (h)", "MTTR (h)", "Taux défaillance (/1000h)", "Disponibilité"]
    st.dataframe(t.round(4), width="stretch", hide_index=True)
    st.caption("Disponibilité = MTBF / (MTBF + MTTR). Période d'observation : mise en service → aujourd'hui.")

# ------------------------------------------------------------------ équipements
def page_equipements():
    st.header("🩺 Équipements")
    service = st.selectbox("Filtrer par service", ["Tous"] + services_list())
    tabs = st.tabs(["Liste", "Fiche équipement"] + (["➕ Ajouter"] if ADMIN() else []))
    df = db.query("""SELECT e.id, s.nom AS service, e.n_serie, e.designation, e.marque, e.modele, e.categorie,
                     e.etat, e.date_mise_service, e.garantie_ans FROM equipement e
                     JOIN service s ON s.id=e.service_id ORDER BY s.nom, e.designation""")
    if service != "Tous":
        df = df[df.service == service]
    with tabs[0]:
        st.dataframe(df.drop(columns="id"), width="stretch", hide_index=True)
        st.download_button("Exporter la liste (CSV)", df.to_csv(index=False).encode("utf-8-sig"), "equipements.csv")
    with tabs[1]:
        o = eq_options(service)
        if not o:
            st.info("Aucun équipement."); return
        eid = o[st.selectbox("Équipement", list(o))]
        e = db.query("""SELECT e.*, s.nom AS service, f.nom AS fournisseur FROM equipement e
                        JOIN service s ON s.id=e.service_id LEFT JOIN fournisseur f ON f.id=e.fournisseur_id
                        WHERE e.id=?""", (eid,)).iloc[0]
        c1, c2 = st.columns(2)
        for col, keys in ((c1, ["service", "designation", "n_serie", "marque", "modele", "categorie"]),
                          (c2, ["n_marche", "fournisseur", "etat", "date_installation", "date_mise_service", "garantie_ans"])):
            for kk in keys:
                col.markdown(f"**{kk.replace('_', ' ').capitalize()}** : {e[kk]}")
        k = ind.calcul().set_index("id").loc[eid]
        m = st.columns(4)
        m[0].metric("Pannes", int(k.nb)); m[1].metric("MTBF (h)", "-" if k.mtbf != k.mtbf else f"{k.mtbf:.0f}")
        m[2].metric("MTTR (h)", "-" if k.mttr != k.mttr else f"{k.mttr:.1f}"); m[3].metric("Disponibilité", f"{k.dispo*100:.2f} %")
        ivs = db.interventions_df(); ivs = ivs[ivs.equipement_id == eid]
        st.subheader("Historique des interventions")
        st.dataframe(ivs[["id", "date_debut", "type", "cause", "intervenant", "duree_h", "cout_total", "statut"]],
                     width="stretch", hide_index=True)
        docs = db.query("SELECT type, nom_fichier, date_ajout FROM documentation WHERE equipement_id=?", (eid,))
        st.subheader("Documentation technique")
        st.dataframe(docs, width="stretch", hide_index=True)
        st.download_button("📄 Fiche d'identification (PDF)", rapports.fiche_equipement(e, ivs, k),
                           f"fiche_{e['n_serie']}.pdf", "application/pdf")
        if ADMIN():
            n = st.selectbox("Changer l'état", ["En service", "En panne", "Hors service"],
                             index=["En service", "En panne", "Hors service"].index(e["etat"]) if e["etat"] in ["En service", "En panne", "Hors service"] else 0)
            c1, c2 = st.columns(2)
            if c1.button("Enregistrer l'état"):
                db.execute("UPDATE equipement SET etat=? WHERE id=?", (n, eid)); st.rerun()
            if c2.button("🗑️ Supprimer l'équipement"):
                db.execute("DELETE FROM equipement WHERE id=?", (eid,)); st.rerun()
    if ADMIN():
        with tabs[2]:
            sv = opts("SELECT id, nom FROM service", lambda r: r.nom)
            fr = {"—": None, **opts("SELECT id, nom FROM fournisseur", lambda r: r.nom)}
            with st.form("add_eq", clear_on_submit=True):
                c1, c2 = st.columns(2)
                service_n = c1.selectbox("Service", list(sv)); ns = c2.text_input("N° de série *")
                des = c1.text_input("Désignation *"); marque = c2.text_input("Marque")
                modele = c1.text_input("Modèle"); cat = c2.text_input("Catégorie")
                marche = c1.text_input("N° de marché"); four = c2.selectbox("Fournisseur", list(fr))
                di = c1.date_input("Date d'installation", date.today()); dm = c2.date_input("Date de mise en service", date.today())
                gar = c1.number_input("Garantie (ans)", 0, 20, 2)
                if st.form_submit_button("Ajouter"):
                    if not ns or not des:
                        st.error("N° de série et désignation obligatoires.")
                    else:
                        try:
                            db.execute("""INSERT INTO equipement(n_serie,designation,marque,modele,categorie,n_marche,
                                date_installation,date_mise_service,garantie_ans,service_id,fournisseur_id)
                                VALUES(?,?,?,?,?,?,?,?,?,?,?)""", (ns, des, marque, modele, cat, marche, str(di), str(dm),
                                                                   gar, sv[service_n], fr[four]))
                            st.success("Équipement ajouté.")
                        except sqlite3.IntegrityError:
                            st.error("Ce N° de série existe déjà.")

# ------------------------------------------------------------------ interventions
def page_interventions():
    st.header("🔧 Interventions")
    tabs = st.tabs(["Liste & rapports", "➕ Nouvelle intervention"])
    with tabs[0]:
        c1, c2 = st.columns(2)
        service = c1.selectbox("Service", ["Tous"] + services_list(), key="iv_s")
        typ = c2.selectbox("Type", ["Tous", "Corrective", "Préventive", "Installation"])
        iv = db.interventions_df()
        if service != "Tous": iv = iv[iv.service == service]
        if typ != "Tous": iv = iv[iv.type == typ]
        st.dataframe(iv[["id", "date_debut", "service", "equipement", "type", "cause", "intervenant", "duree_h",
                         "cout_total", "statut"]], width="stretch", hide_index=True)
        if len(iv):
            sel = st.selectbox("Rapport de l'intervention n°", iv.id.tolist())
            row = iv[iv.id == sel].iloc[0]
            pieces = db.query("""SELECT st.designation, pu.qte, st.prix FROM piece_utilisee pu
                                 JOIN stock st ON st.id=pu.stock_id WHERE pu.intervention_id=?""", (int(sel),))
            st.download_button("📄 Rapport d'intervention (PDF)", rapports.rapport_intervention(row, pieces),
                               f"rapport_{sel}.pdf", "application/pdf")
            iv_open = iv[iv.statut == "En cours"]
            if len(iv_open):
                st.warning(f"{len(iv_open)} intervention(s) en cours.")
    with tabs[1]:
        svc = st.selectbox("Service concerné", ["Tous"] + services_list(), key="new_s")
        eqs = eq_options(svc); ints = opts("SELECT id, nom, prenom FROM intervenant", lambda r: f"{r.nom} {r.prenom}")
        c1, c2 = st.columns(2)
        eq = c1.selectbox("Équipement", list(eqs)); it = c2.selectbox("Intervenant", list(ints))
        typ = c1.selectbox("Type", ["Corrective", "Préventive", "Installation"], key="new_t")
        statut = c2.selectbox("Statut", ["Terminée", "En cours"])
        cause = c1.text_input("Cause de défaillance") if typ == "Corrective" else ""
        d = c1.date_input("Date de début", date.today()); hd = c2.time_input("Heure de début", datetime.now().time().replace(second=0, microsecond=0))
        duree = c1.number_input("Durée (heures)", 0.0, 500.0, 2.0, 0.5)
        desc = st.text_area("Description des actions effectuées")
        stock = db.query("SELECT id, designation, qte FROM stock WHERE qte>0")
        pcs = st.multiselect("Pièces utilisées", [f"{r.id} | {r.designation} (stock : {r.qte})" for r in stock.itertuples()])
        qtes = {}
        for p in pcs:
            pid = int(p.split("|")[0]); mx = int(stock[stock.id == pid].qte.iloc[0])
            qtes[pid] = st.number_input(f"Quantité – {p.split('|')[1].strip()}", 1, mx, 1, key=f"q{pid}")
        if st.button("Enregistrer l'intervention", type="primary"):
            debut = datetime.combine(d, hd)
            cur = db.execute("""INSERT INTO intervention(equipement_id,intervenant_id,type,cause,description,date_debut,
                date_fin,duree_h,statut) VALUES(?,?,?,?,?,?,?,?,?)""",
                (eqs[eq], ints[it], typ, cause, desc, debut.strftime("%Y-%m-%d %H:%M"),
                 (debut + timedelta(hours=duree)).strftime("%Y-%m-%d %H:%M"), duree, statut))
            for pid, q in qtes.items():
                db.execute("INSERT INTO piece_utilisee(intervention_id,stock_id,qte) VALUES(?,?,?)", (cur, pid, q))
                db.execute("UPDATE stock SET qte=qte-? WHERE id=?", (q, pid))
            if typ == "Corrective":
                db.execute("UPDATE equipement SET etat=? WHERE id=?", ("En panne" if statut == "En cours" else "En service", eqs[eq]))
            st.success(f"Intervention n°{cur} enregistrée.")

# ------------------------------------------------------------------ planning
def page_planning():
    st.header("📅 Planning des maintenances préventives")
    p = db.query("""SELECT p.id, s.nom AS service, e.designation, e.n_serie, p.date_prevue, p.periodicite_jours,
                    TRIM(COALESCE(t.nom,'')||' '||COALESCE(t.prenom,'')) AS intervenant, p.statut, p.equipement_id, p.intervenant_id
                    FROM planning p JOIN equipement e ON e.id=p.equipement_id JOIN service s ON s.id=e.service_id
                    LEFT JOIN intervenant t ON t.id=p.intervenant_id ORDER BY p.date_prevue""")
    todo = p[p.statut == "Planifiée"].copy()
    todo["retard"] = pd.to_datetime(todo.date_prevue).dt.date < date.today()
    st.metric("Maintenances en retard", int(todo.retard.sum()))
    st.dataframe(todo[["service", "designation", "n_serie", "date_prevue", "intervenant", "retard"]],
                 width="stretch", hide_index=True)
    if len(todo):
        lab = {f"{r.date_prevue} – {r.designation} ({r.service})": r for r in todo.itertuples()}
        r = lab[st.selectbox("Maintenance à clôturer", list(lab))]
        if st.button("✅ Marquer comme réalisée (crée l'intervention)"):
            debut = datetime.combine(date.today(), datetime.min.time()) + timedelta(hours=9)
            db.execute("""INSERT INTO intervention(equipement_id,intervenant_id,type,description,date_debut,date_fin,duree_h,statut)
                VALUES(?,?,?,?,?,?,?,?)""", (r.equipement_id, r.intervenant_id, "Préventive", "Maintenance préventive planifiée",
                debut.strftime("%Y-%m-%d %H:%M"), (debut + timedelta(hours=2)).strftime("%Y-%m-%d %H:%M"), 2, "Terminée"))
            db.execute("UPDATE planning SET statut='Réalisée' WHERE id=?", (r.id,))
            if r.periodicite_jours:
                db.execute("INSERT INTO planning(equipement_id,intervenant_id,date_prevue,periodicite_jours) VALUES(?,?,?,?)",
                           (r.equipement_id, r.intervenant_id, str(date.today() + timedelta(days=r.periodicite_jours)), r.periodicite_jours))
            st.rerun()
    if ADMIN():
        with st.expander("➕ Planifier une maintenance"):
            eqs = eq_options(); ints = opts("SELECT id, nom, prenom FROM intervenant", lambda r: f"{r.nom} {r.prenom}")
            with st.form("plan"):
                e = st.selectbox("Équipement", list(eqs)); i = st.selectbox("Intervenant", list(ints))
                d = st.date_input("Date prévue", date.today() + timedelta(days=30))
                per = st.number_input("Périodicité (jours, 0 = ponctuelle)", 0, 3650, 180)
                if st.form_submit_button("Planifier"):
                    db.execute("INSERT INTO planning(equipement_id,intervenant_id,date_prevue,periodicite_jours) VALUES(?,?,?,?)",
                               (eqs[e], ints[i], str(d), per)); st.rerun()

# ------------------------------------------------------------------ intervenants
def page_intervenants():
    st.header("👷 Intervenants")
    df = db.query("SELECT id, nom, prenom, fonction, tel, email, cout_horaire FROM intervenant")
    st.dataframe(df.drop(columns="id"), width="stretch", hide_index=True)
    iv = db.interventions_df()
    lab = {f"{r.nom} {r.prenom}": r for r in df.itertuples()}
    n = st.selectbox("Frais d'intervention de", list(lab))
    x = iv[iv.intervenant == n.strip()].copy()
    if len(x):
        x["mois"] = pd.to_datetime(x.date_debut).dt.strftime("%Y-%m"); x["annee"] = pd.to_datetime(x.date_debut).dt.year
        a, b = st.columns(2)
        a.subheader("Par mois"); a.dataframe(x.groupby("mois").cout_total.sum().reset_index(), hide_index=True)
        b.subheader("Par année"); b.dataframe(x.groupby("annee").cout_total.sum().reset_index(), hide_index=True)
    if ADMIN():
        with st.expander("➕ Ajouter un intervenant"), st.form("add_int", clear_on_submit=True):
            c = st.columns(3)
            nom, pre, fon = c[0].text_input("Nom *"), c[1].text_input("Prénom"), c[2].text_input("Fonction")
            tel, em, ch = c[0].text_input("Téléphone"), c[1].text_input("Email"), c[2].number_input("Coût horaire (MAD)", 0.0, 2000.0, 120.0)
            if st.form_submit_button("Ajouter") and nom:
                db.execute("INSERT INTO intervenant(nom,prenom,tel,email,fonction,cout_horaire) VALUES(?,?,?,?,?,?)",
                           (nom, pre, tel, em, fon, ch)); st.rerun()

# ------------------------------------------------------------------ stock
def page_stock():
    st.header("📦 Stock")
    df = db.query("SELECT id, designation, type, qte, qte_min, prix, date_reception FROM stock ORDER BY designation")
    low = df[df.qte <= df.qte_min]
    if len(low):
        st.error("Stock bas : " + ", ".join(low.designation))
    st.dataframe(df.drop(columns="id"), width="stretch", hide_index=True)
    if ADMIN():
        c1, c2 = st.columns(2)
        with c1, st.form("entree"):
            st.subheader("Entrée de stock")
            lab = {r.designation: r.id for r in df.itertuples()}
            a = st.selectbox("Article", list(lab)); q = st.number_input("Quantité reçue", 1, 10000, 1)
            if st.form_submit_button("Valider"):
                db.execute("UPDATE stock SET qte=qte+?, date_reception=? WHERE id=?", (q, str(date.today()), lab[a])); st.rerun()
        with c2, st.form("new_art", clear_on_submit=True):
            st.subheader("Nouvel article")
            des = st.text_input("Désignation *"); t = st.selectbox("Type", ["Pièce de rechange", "Consommable", "Instrumentation"])
            q = st.number_input("Quantité", 0, 10000, 0); mn = st.number_input("Seuil minimal", 0, 10000, 1)
            pr = st.number_input("Prix unitaire (MAD)", 0.0, 1e6, 0.0)
            if st.form_submit_button("Ajouter") and des:
                db.execute("INSERT INTO stock(designation,type,qte,qte_min,prix,date_reception) VALUES(?,?,?,?,?,?)",
                           (des, t, q, mn, pr, str(date.today()))); st.rerun()

# ------------------------------------------------------------------ documentation
def page_docs():
    st.header("📁 Documentation technique")
    df = db.query("""SELECT d.id, s.nom AS service, e.designation, e.n_serie, d.type, d.nom_fichier, d.chemin, d.date_ajout
                     FROM documentation d JOIN equipement e ON e.id=d.equipement_id JOIN service s ON s.id=e.service_id""")
    st.dataframe(df.drop(columns=["id", "chemin"]), width="stretch", hide_index=True)
    for r in df.itertuples():
        p = db.DOC_DIR / r.chemin
        if p.exists():
            st.download_button(f"⬇️ {r.nom_fichier} ({r.designation})", p.read_bytes(), r.nom_fichier, key=f"d{r.id}")
    if ADMIN():
        with st.expander("➕ Ajouter un document"):
            eqs = eq_options()
            e = st.selectbox("Équipement", list(eqs)); t = st.selectbox("Type", ["Manuel d'utilisation", "Documentation technique", "Certificat", "Contrat", "Autre"])
            f = st.file_uploader("Fichier")
            if f and st.button("Enregistrer le document"):
                safe = f"{eqs[e]}_{datetime.now():%Y%m%d%H%M%S}_{re.sub(r'[^A-Za-z0-9._-]', '_', f.name)}"
                (db.DOC_DIR / safe).write_bytes(f.getvalue())
                db.execute("INSERT INTO documentation(equipement_id,type,nom_fichier,chemin,date_ajout) VALUES(?,?,?,?,?)",
                           (eqs[e], t, f.name, safe, str(date.today()))); st.rerun()

# ------------------------------------------------------------------ administration
def page_admin():
    st.header("⚙️ Administration")
    t = st.tabs(["Services", "Fournisseurs", "Utilisateurs"])
    with t[0]:
        df = db.query("""SELECT s.nom, s.responsable, s.localisation, COUNT(e.id) AS nb_equipements
                         FROM service s LEFT JOIN equipement e ON e.service_id=s.id GROUP BY s.id""")
        st.dataframe(df, width="stretch", hide_index=True)
        with st.form("add_s", clear_on_submit=True):
            c = st.columns(3); n, r, l = c[0].text_input("Nom du service *"), c[1].text_input("Responsable"), c[2].text_input("Localisation")
            if st.form_submit_button("Ajouter le service") and n:
                try: db.execute("INSERT INTO service(nom,responsable,localisation) VALUES(?,?,?)", (n, r, l)); st.rerun()
                except sqlite3.IntegrityError: st.error("Service déjà existant.")
    with t[1]:
        st.dataframe(db.query("SELECT nom, tel, email, adresse FROM fournisseur"), width="stretch", hide_index=True)
        with st.form("add_f", clear_on_submit=True):
            c = st.columns(4); n, tl, em, ad = c[0].text_input("Nom *"), c[1].text_input("Tél"), c[2].text_input("Email"), c[3].text_input("Adresse")
            if st.form_submit_button("Ajouter le fournisseur") and n:
                try: db.execute("INSERT INTO fournisseur(nom,tel,email,adresse) VALUES(?,?,?,?)", (n, tl, em, ad)); st.rerun()
                except sqlite3.IntegrityError: st.error("Fournisseur déjà existant.")
    with t[2]:
        st.dataframe(db.query("SELECT username, role FROM utilisateur"), width="stretch", hide_index=True)
        with st.form("add_u", clear_on_submit=True):
            c = st.columns(3); u, p, r = c[0].text_input("Nom d'utilisateur *"), c[1].text_input("Mot de passe *", type="password"), c[2].selectbox("Rôle", ["utilisateur", "admin"])
            if st.form_submit_button("Créer l'utilisateur") and u and p:
                try: db.execute("INSERT INTO utilisateur(username,password,role) VALUES(?,?,?)", (u, db.hash_pw(p), r)); st.rerun()
                except sqlite3.IntegrityError: st.error("Nom déjà utilisé.")

# ------------------------------------------------------------------ navigation
PAGES = {"📊 Tableau de bord": page_dashboard, "🩺 Équipements": page_equipements,
         "🔧 Interventions": page_interventions, "📅 Planning préventif": page_planning,
         "👷 Intervenants": page_intervenants, "📦 Stock": page_stock,
         "📁 Documentation": page_docs, "⚙️ Administration": page_admin}
USER_PAGES = ["🩺 Équipements", "🔧 Interventions", "📁 Documentation"]   # accès limité

if "user" not in st.session_state:
    login()
else:
    allowed = list(PAGES) if ADMIN() else USER_PAGES
    st.sidebar.title("🏥 GMAO")
    st.sidebar.write(f"👤 {st.session_state.user} ({st.session_state.role})")
    choice = st.sidebar.radio("Navigation", allowed)
    if st.sidebar.button("Se déconnecter"):
        st.session_state.clear(); st.rerun()
    PAGES[choice]()
