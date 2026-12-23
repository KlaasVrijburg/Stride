# Stride 2.0 — openbare beta

Nederlandstalige hardloopcoach met trainingsschema's, prestatieanalyse, GPS en interval-audio.

## Render
Deploy via `render.yaml` (gratis webservice en gratis PostgreSQL-proefdatabase in Frankfurt). De gratis database verloopt na 30 dagen; exporteer gegevens of upgrade vóór die tijd. Gratis webservice slaapt bij inactiviteit. DATABASE_URL wordt door Render gekoppeld en staat niet in Git.

## Lokaal
Python 3.10+; voer `python server.py` uit voor SQLite. Open http://localhost:8000. Voor PostgreSQL: `pip install -r requirements.txt` en stel DATABASE_URL in.

## Beperkingen
Beta: geen e-mailverificatie of wachtwoordherstel; geen formele beveiligingsaudit. Gelijktijdige wijzigingen kunnen elkaar overschrijven. Maak regelmatig een export. GPS en gesproken audio kunnen worden onderbroken als het scherm vergrendelt. Test eerst op je telefoon.
