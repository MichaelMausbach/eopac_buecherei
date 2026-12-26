# eOPAC Bücherei – Home Assistant Integration

Custom Integration für Büchereien mit dem **BVS eOPAC**-Portal (eopac.net,
z.B. eure Bücherei Niederbrechen). Liest dein Leserkonto (Ausleihen,
Vormerkungen, Kontostand) aus und stellt es als Sensoren bereit.

Getestet gegen die reale Seitenstruktur von `eopac.net/niederbrechen/reader/`
(Stand August 2026). Da es keine offizielle API gibt, wird die HTML-Seite
geparst – ändert die Bücherei-Software mal ihr Template, kann das brechen.
In dem Fall bitte kurz Bescheid geben, dann passen wir den Parser an.

## Installation

1. Ordner `custom_components/eopac_buecherei/` in dein Home-Assistant-Config-
   Verzeichnis kopieren (neben deine anderen `custom_components/`, z.B.
   Docker-Volume-Mount `/config/custom_components/eopac_buecherei/`).
2. Home Assistant neu starten.
3. **Einstellungen → Geräte & Dienste → Integration hinzufügen** → nach
   "eOPAC Bücherei" suchen.
4. Eingeben:
   - **Büchereikürzel**: das Kürzel aus der URL, z.B. `niederbrechen`
     (aus `https://eopac.net/niederbrechen/reader/`)
   - **Leser-/Ausweisnummer**
   - **Passwort**
   - optional: Anzeigename, z.B. `Michael`, `Mona`, `Simon` – damit du für
     jedes Familienmitglied einen eigenen Eintrag anlegen kannst (einfach
     die Integration mehrfach hinzufügen, ein Ausweis = ein Eintrag).

Die Zugangsdaten werden im normalen HA Config-Entry-Storage gehalten (wie bei
jeder anderen Integration mit Login), nicht in der YAML.

## Entities pro Leserkonto

- `sensor.<name>_ausgeliehene_medien` – Anzahl, Attribut `medien` = Liste mit
  `title`, `author`, `status`, `due_date` (ISO), `days_remaining`,
  außerdem `naechste_faelligkeit` und `ueberfaellig` (Anzahl überfälliger Medien)
- `sensor.<name>_vorgemerkte_medien` – Anzahl, Attribut `medien` mit
  Titel/Autor/Status (`abholbereit` / `vorgemerkt`)
- `sensor.<name>_kontostand` – Gebührenstand in €
- `binary_sensor.<name>_rueckgabe_bald_faellig` – AN, wenn ein Medium
  überfällig ist oder in ≤3 Tagen fällig wird (Schwellwert in `const.py`
  über `DEFAULT_DUE_SOON_DAYS` anpassbar)

Standard-Abfrageintervall: alle 6 Stunden (`const.py` → `DEFAULT_SCAN_INTERVAL`,
bewusst nicht kürzer, um die kleine Bücherei-IT nicht unnötig zu belasten).

## Beispiel-Automation: Sonos-Erinnerung

Passend zu deinem bestehenden Muster (Jingle → Delay → Piper TTS):

```yaml
automation:
  - alias: "Bücherei: Rückgabe-Erinnerung"
    trigger:
      - platform: state
        entity_id: binary_sensor.michael_rueckgabe_bald_faellig
        to: "on"
    condition:
      - condition: time
        after: "17:00:00"
        before: "21:00:00"
    action:
      - service: script.sonos_tts_jingle_ansage   # dein bestehendes Blueprint/Script
        data:
          ziel_player: media_player.sonos_kueche
          text: >
            Achtung, {{ state_attr('binary_sensor.michael_rueckgabe_bald_faellig', 'medien')
              | map(attribute='title') | join(', ') }}
            {{ 'ist' if (state_attr('binary_sensor.michael_rueckgabe_bald_faellig','medien')|length)==1 else 'sind' }}
            bald in der Bücherei fällig.
```

## Beispiel-Dashboard-Karte (Markdown-Card)

```yaml
type: markdown
title: 📚 Bücherei
content: >
  {% for m in state_attr('sensor.michael_ausgeliehene_medien', 'medien') %}
  - {{ '⚠️ ' if m.status in ['faellig','faellig_vorgemerkt'] else '' }}**{{ m.title }}**
    {{ '(' + m.author + ')' if m.author else '' }} — fällig {{ m.due_date }}
  {% endfor %}
```

## Bekannte Grenzen

- Reine HTML-Parsing-Lösung, keine offizielle API — bei Portal-Updates ggf.
  Anpassungsbedarf im `coordinator.py`.
- "Vorgemerkte Medien" zeigen teils eine Warteposition (`A - 1`) statt eines
  Datums — dafür gibt es aktuell kein separates Datumsfeld im Portal.
