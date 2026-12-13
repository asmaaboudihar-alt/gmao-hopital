"""Indicateurs de maintenance : MTBF, MTTR, taux de défaillance, disponibilité."""
import numpy as np, pandas as pd
import db

def calcul(heures_par_jour=24, service=None):
    eq = db.query("""SELECT e.id, e.n_serie, e.designation, e.date_mise_service, s.nom AS service
                     FROM equipement e JOIN service s ON s.id=e.service_id""")
    if service and service != "Tous":
        eq = eq[eq.service == service]
    iv = db.interventions_df()
    iv = iv[(iv.type == "Corrective") & (iv.statut == "Terminée")]
    g = iv.groupby("equipement_id")["duree_h"].agg(nb="count", ttr="sum")
    df = eq.merge(g, left_on="id", right_index=True, how="left").fillna({"nb": 0, "ttr": 0})
    jours = (pd.Timestamp.today().normalize() - pd.to_datetime(df.date_mise_service, errors="coerce")).dt.days
    df["obs_h"] = jours.clip(lower=1) * heures_par_jour
    df["uptime_h"] = (df.obs_h - df.ttr).clip(lower=0)
    n = df.nb.replace(0, np.nan)
    df["mtbf"] = df.uptime_h / n
    df["mttr"] = df.ttr / n
    df["dispo"] = np.where(df.nb > 0, df.mtbf / (df.mtbf + df.mttr), 1.0)   # MTBF / (MTBF + MTTR)
    df["taux_def"] = df.nb / df.uptime_h.replace(0, np.nan) * 1000          # pannes / 1000 h
    return df
