# GMAO hospitalière (Python / Streamlit / SQLite)
```
pip install -r requirements.txt
streamlit run app.py
```
Comptes de démo : `admin / admin123` (complet) · `technicien / tech123` (Équipements, Interventions, Documentation).
La base `gmao.db` est créée avec des données de démonstration au premier lancement (supprimez-la pour repartir de zéro).
Logo du rapport PDF : placez `assets/logo.png`.

## Mise en ligne (Streamlit Community Cloud)
1. Déposer ce dossier dans un dépôt GitHub.
2. Sur share.streamlit.io : New app -> choisir le dépôt, branche main, fichier principal `app.py`.
3. Advanced settings -> choisir Python 3.12 (ou 3.13) -> Deploy.
