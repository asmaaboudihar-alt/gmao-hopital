"""Base de données SQLite de la GMAO hospitalière + données de démonstration."""
import sqlite3, hashlib, secrets, random
from datetime import date, datetime, timedelta
from pathlib import Path
import pandas as pd

BASE = Path(__file__).parent
DB_PATH = BASE / "gmao.db"
DOC_DIR = BASE / "documents"

SCHEMA = """
CREATE TABLE IF NOT EXISTS service(
  id INTEGER PRIMARY KEY, nom TEXT UNIQUE NOT NULL, responsable TEXT, localisation TEXT);
CREATE TABLE IF NOT EXISTS fournisseur(
  id INTEGER PRIMARY KEY, nom TEXT UNIQUE NOT NULL, tel TEXT, email TEXT, adresse TEXT);
CREATE TABLE IF NOT EXISTS equipement(
  id INTEGER PRIMARY KEY, n_serie TEXT UNIQUE NOT NULL, designation TEXT NOT NULL,
  marque TEXT, modele TEXT, categorie TEXT, n_marche TEXT, etat TEXT DEFAULT 'En service',
  date_installation TEXT, date_mise_service TEXT, garantie_ans INTEGER DEFAULT 0,
  service_id INTEGER NOT NULL REFERENCES service(id),
  fournisseur_id INTEGER REFERENCES fournisseur(id));
CREATE TABLE IF NOT EXISTS intervenant(
  id INTEGER PRIMARY KEY, nom TEXT NOT NULL, prenom TEXT, tel TEXT, email TEXT,
  fonction TEXT, cout_horaire REAL DEFAULT 0);
CREATE TABLE IF NOT EXISTS intervention(
  id INTEGER PRIMARY KEY,
  equipement_id INTEGER NOT NULL REFERENCES equipement(id) ON DELETE CASCADE,
  intervenant_id INTEGER REFERENCES intervenant(id),
  type TEXT, cause TEXT, description TEXT, date_debut TEXT, date_fin TEXT,
  duree_h REAL DEFAULT 0, statut TEXT DEFAULT 'Terminée');
CREATE TABLE IF NOT EXISTS stock(
  id INTEGER PRIMARY KEY, designation TEXT NOT NULL, type TEXT, qte INTEGER DEFAULT 0,
  qte_min INTEGER DEFAULT 0, prix REAL DEFAULT 0, date_reception TEXT);
CREATE TABLE IF NOT EXISTS piece_utilisee(
  id INTEGER PRIMARY KEY,
  intervention_id INTEGER NOT NULL REFERENCES intervention(id) ON DELETE CASCADE,
  stock_id INTEGER NOT NULL REFERENCES stock(id), qte INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS documentation(
  id INTEGER PRIMARY KEY,
  equipement_id INTEGER NOT NULL REFERENCES equipement(id) ON DELETE CASCADE,
  type TEXT, nom_fichier TEXT, chemin TEXT, date_ajout TEXT);
CREATE TABLE IF NOT EXISTS planning(
  id INTEGER PRIMARY KEY,
  equipement_id INTEGER NOT NULL REFERENCES equipement(id) ON DELETE CASCADE,
  intervenant_id INTEGER REFERENCES intervenant(id),
  date_prevue TEXT, periodicite_jours INTEGER DEFAULT 0, statut TEXT DEFAULT 'Planifiée');
CREATE TABLE IF NOT EXISTS utilisateur(
  id INTEGER PRIMARY KEY, username TEXT UNIQUE NOT NULL, password TEXT NOT NULL, role TEXT NOT NULL);
"""

def conn():
    c = sqlite3.connect(DB_PATH)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys=ON")
    return c

def query(sql, params=()):
    c = conn()
    try:
        return pd.read_sql_query(sql, c, params=params)
    finally:
        c.close()

def execute(sql, params=()):
    c = conn()
    try:
        cur = c.execute(sql, params)
        c.commit()
        return cur.lastrowid
    finally:
        c.close()

def hash_pw(pw, salt=None):
    salt = salt or secrets.token_hex(8)
    h = hashlib.pbkdf2_hmac("sha256", pw.encode(), salt.encode(), 100_000).hex()
    return f"{salt}${h}"

def check_pw(pw, stored):
    return hash_pw(pw, stored.split("$")[0]) == stored

def interventions_df():
    """Toutes les interventions avec service, équipement, intervenant et coûts."""
    df = query("""
      SELECT i.id, i.date_debut, i.date_fin, i.type, i.cause, i.description, i.statut, i.duree_h,
        e.id AS equipement_id, e.n_serie, e.designation AS equipement, s.nom AS service,
        TRIM(COALESCE(t.nom,'')||' '||COALESCE(t.prenom,'')) AS intervenant,
        COALESCE(i.duree_h*t.cout_horaire,0) AS cout_mo,
        COALESCE((SELECT SUM(pu.qte*st.prix) FROM piece_utilisee pu
                  JOIN stock st ON st.id=pu.stock_id WHERE pu.intervention_id=i.id),0) AS cout_pieces
      FROM intervention i
      JOIN equipement e ON e.id=i.equipement_id
      JOIN service s ON s.id=e.service_id
      LEFT JOIN intervenant t ON t.id=i.intervenant_id
      ORDER BY i.date_debut DESC""")
    df["cout_total"] = df.cout_mo + df.cout_pieces
    return df

# ------------------------------------------------------------------ démo
EQUIP = {
 "Urgences": [("Moniteur multiparamétrique","Philips","IntelliVue MX450","Monitorage"),
              ("Défibrillateur","Zoll","R Series","Urgence vitale"),
              ("Électrocardiographe","GE","MAC 2000","Diagnostic")],
 "Réanimation": [("Respirateur","Dräger","Evita V500","Ventilation"),
                 ("Pousse-seringue","B. Braun","Perfusor Space","Perfusion"),
                 ("Moniteur multiparamétrique","Mindray","BeneVision N17","Monitorage")],
 "Radiologie": [("Scanner","Siemens","SOMATOM go.Top","Imagerie"),
                ("Échographe","Samsung","HS70A","Imagerie"),
                ("Table de radiologie","Carestream","DRX-Evolution","Imagerie")],
 "Bloc opératoire": [("Table d'opération","Maquet","Alphamaxx","Chirurgie"),
                     ("Bistouri électrique","Erbe","VIO 300 D","Chirurgie"),
                     ("Scialytique","Trumpf","TruLight 5000","Chirurgie")],
 "Cardiologie": [("Échocardiographe","GE","Vivid E95","Imagerie"),
                 ("Holter ECG","Schiller","MT-101","Diagnostic"),
                 ("Défibrillateur","Philips","HeartStart XL+","Urgence vitale")],
}

def _seed(c):
    rnd = random.Random(42)
    today = date.today()
    fourn = [("Promamec","0522000001","contact@promamec.example","Casablanca"),
             ("Medicalex","0537000002","info@medicalex.example","Rabat"),
             ("Saharamed","0524000003","ventes@saharamed.example","Marrakech")]
    c.executemany("INSERT INTO fournisseur(nom,tel,email,adresse) VALUES(?,?,?,?)", fourn)
    for i, (nom, resp) in enumerate([("Urgences","Dr Alami"),("Réanimation","Dr Bennani"),
            ("Radiologie","Dr Chraibi"),("Bloc opératoire","Dr Daoudi"),("Cardiologie","Dr El Fassi")], 1):
        c.execute("INSERT INTO service(nom,responsable,localisation) VALUES(?,?,?)",
                  (nom, resp, f"Bâtiment {'ABCDE'[i-1]}"))
    c.executemany("INSERT INTO intervenant(nom,prenom,tel,email,fonction,cout_horaire) VALUES(?,?,?,?,?,?)",
        [("Amrani","Youssef","0600000001","y.amrani@hopital.example","Ingénieur biomédical",200),
         ("Idrissi","Salma","0600000002","s.idrissi@hopital.example","Technicien biomédical",120),
         ("Tazi","Omar","0600000003","o.tazi@hopital.example","Technicien biomédical",120)])
    c.executemany("INSERT INTO stock(designation,type,qte,qte_min,prix,date_reception) VALUES(?,?,?,?,?,?)",
        [("Câble d'alimentation","Pièce de rechange",12,4,150,"2026-01-15"),
         ("Batterie rechargeable","Pièce de rechange",6,3,900,"2026-02-10"),
         ("Capteur SpO2","Consommable",20,8,350,"2026-03-05"),
         ("Filtre antibactérien","Consommable",50,20,40,"2026-03-05"),
         ("Carte électronique","Pièce de rechange",2,2,4200,"2026-04-01"),
         ("Électrodes patient","Consommable",200,50,5,"2026-05-20")])
    causes = ["Usure normale","Erreur d'utilisation","Défaut d'alimentation","Panne électronique",
              "Batterie défaillante","Capteur défectueux"]
    eid = 0
    for sid, (svc, lst) in enumerate(EQUIP.items(), 1):
        for d, m, mod, cat in lst:
            eid += 1
            ms = today - timedelta(days=rnd.randint(500, 2500))
            c.execute("""INSERT INTO equipement(n_serie,designation,marque,modele,categorie,n_marche,etat,
                date_installation,date_mise_service,garantie_ans,service_id,fournisseur_id)
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
                (f"SN{100000+eid*37}", d, m, mod, cat, f"M{2019+eid%5}/{eid:03d}", "En service",
                 str(ms - timedelta(days=7)), str(ms), rnd.choice([1,2,3,5]), sid, rnd.randint(1,3)))
            for _ in range(rnd.randint(0, 4)):          # pannes
                debut = datetime.combine(ms, datetime.min.time()) + timedelta(
                    days=rnd.randint(30, (today - ms).days - 1), hours=rnd.randint(7, 17))
                h = rnd.choice([2, 4, 6, 8, 12, 24, 48])
                cur = c.execute("""INSERT INTO intervention(equipement_id,intervenant_id,type,cause,description,
                    date_debut,date_fin,duree_h,statut) VALUES(?,?,?,?,?,?,?,?,?)""",
                    (eid, rnd.randint(1,3), "Corrective", rnd.choice(causes), "Dépannage et remise en service",
                     debut.strftime("%Y-%m-%d %H:%M"), (debut+timedelta(hours=h)).strftime("%Y-%m-%d %H:%M"),
                     h, "Terminée"))
                if rnd.random() < .5:
                    c.execute("INSERT INTO piece_utilisee(intervention_id,stock_id,qte) VALUES(?,?,?)",
                              (cur.lastrowid, rnd.randint(1,6), rnd.randint(1,2)))
            for k in range(2):                           # préventives
                debut = datetime.combine(today, datetime.min.time()) - timedelta(days=180*(k+1)+rnd.randint(0,20), hours=-9)
                c.execute("""INSERT INTO intervention(equipement_id,intervenant_id,type,cause,description,
                    date_debut,date_fin,duree_h,statut) VALUES(?,?,?,?,?,?,?,?,?)""",
                    (eid, rnd.randint(1,3), "Préventive", "", "Maintenance préventive semestrielle",
                     debut.strftime("%Y-%m-%d %H:%M"), (debut+timedelta(hours=2)).strftime("%Y-%m-%d %H:%M"), 2, "Terminée"))
            c.execute("INSERT INTO planning(equipement_id,intervenant_id,date_prevue,periodicite_jours) VALUES(?,?,?,?)",
                      (eid, rnd.randint(1,3), str(today + timedelta(days=rnd.randint(-20, 90))), 180))
    c.execute("INSERT INTO utilisateur(username,password,role) VALUES(?,?,?)", ("admin", hash_pw("admin123"), "admin"))
    c.execute("INSERT INTO utilisateur(username,password,role) VALUES(?,?,?)", ("technicien", hash_pw("tech123"), "utilisateur"))

def init_db():
    DOC_DIR.mkdir(exist_ok=True)
    c = conn()
    try:
        c.executescript(SCHEMA)
        if c.execute("SELECT COUNT(*) FROM service").fetchone()[0] == 0:
            _seed(c)
        c.commit()
    finally:
        c.close()
