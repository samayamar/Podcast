from django.db import migrations

SQL = """
CREATE OR REPLACE FUNCTION protokoll_kein_update() RETURNS trigger AS $$
BEGIN
    -- Ausnahme: das Feld 'akteur_id' darf auf NULL gesetzt werden, wenn die
    -- handelnde Kennung nach Ablauf der Aufbewahrungsfrist gelöscht wird.
    IF NEW.akteur_id IS NULL AND OLD.akteur_id IS NOT NULL
       AND (to_jsonb(NEW) - 'akteur_id') = (to_jsonb(OLD) - 'akteur_id') THEN
        RETURN NEW;
    END IF;
    RAISE EXCEPTION 'Protokolleinträge dürfen nicht geändert werden';
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER protokoll_eintrag_kein_update
    BEFORE UPDATE ON protokoll_eintrag
    FOR EACH ROW EXECUTE FUNCTION protokoll_kein_update();
"""

RUECKGAENGIG = """
DROP TRIGGER IF EXISTS protokoll_eintrag_kein_update ON protokoll_eintrag;
DROP FUNCTION IF EXISTS protokoll_kein_update();
"""


class Migration(migrations.Migration):
    dependencies = [("protokoll", "0001_initial")]
    operations = [migrations.RunSQL(SQL, RUECKGAENGIG)]
