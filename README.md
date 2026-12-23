# Stride 2.0 — openbare beta

Nederlandstalige hardloopcoach met trainingsschema's, prestatieanalyse, GPS en interval-audio.

## Render + Neon
Deploy via render.yaml (gratis webservice in Frankfurt). Gebruik een extern Neon Free PostgreSQL-project in Frankfurt, met DATABASE_URL als geheime omgevingsvariabele in Render. Bewaar de URL nooit in Git. De gratis abonnementen hebben gebruikslimieten; de webservice slaapt bij inactiviteit. Exporteer regelmatig je gegevens.

## Lokaal
Python 3.10+; voer python server.py uit voor SQLite. Open http://localhost:8000. Voor PostgreSQL: pip install -r requirements.txt en stel DATABASE_URL in.

## Beperkingen
Beta: geen e-mailverificatie of wachtwoordherstel; geen formele beveiligingsaudit. Gelijktijdige wijzigingen kunnen elkaar overschrijven. Maak regelmatig een export. GPS en gesproken audio kunnen worden onderbroken als het scherm vergrendelt. Test eerst op je telefoon.
