# Zepp Portable

Deutschsprachiger Windows-Downloader für persönliche Zepp-Daten. Python und Tkinter werden in einer portablen EXE gebündelt. Die App verwendet inoffizielle Schnittstellen.

## Download für Windows x64

**[Zepp Portable 1.5 herunterladen (EXE)](https://github.com/code-by-fh/ZeppPortable/releases/download/v1.5/ZeppPortable_1_5.exe)** · [SHA-256-Prüfsumme](https://github.com/code-by-fh/ZeppPortable/releases/download/v1.5/SHA256.txt) · [Release-Hinweise](https://github.com/code-by-fh/ZeppPortable/releases/tag/v1.5)

Die EXE in einem eigenen beschreibbaren Ordner speichern und direkt starten. Eine Installation ist nicht erforderlich. Weitere Hinweise stehen in der [Anleitung](Anleitung.txt).

## App-Token und Zepp-ID

App-Token (apptoken)

1. „Zepp-Portal öffnen“ anklicken. Im Browser „Daten exportieren“ wählen und bei Zepp anmelden.

2. F12 drücken und „Netzwerk“ öffnen. Erneut „Daten exportieren“ wählen. Eine Zepp-Anfrage anklicken und unter „Anfrageheader“ oder „Cookies“ nach apptoken suchen.

3. Nur den Wert ins Feld „App-Token“ kopieren. Zwischenablage und Verlauf leeren. Den Token wie ein Passwort schützen.



Zepp-ID (Benutzer-ID)

Das Feld zunächst leer lassen und „Synchronisieren“ wählen. Die App erkennt die ID beim Abruf. Falls sie fehlt, in der Zepp-App auf der Startseite oben rechts das Profil öffnen. Die Zahl unter dem Profilbild eintragen und erneut synchronisieren.



Eine separate App-ID brauchst du nicht.

**Synchronisieren** lädt zuerst die Historie ab dem gewählten Startdatum für Schlaf, Schritte und Puls. Später prüft die App offene Zeiträume und die letzten sieben Tage. Ältere Archive werden einmal neu abgefragt. Für Ernährung, Training und Gewicht bleibt der vollständige Abruf aktiv.

**Nur Gewicht** lädt alle erreichbaren Seiten mit Körperwerten. Auch die regulären Abrufe folgen der Zepp-Seitenmarke. Automatische ID-Erkennung kann dafür auf Profil, Tagesdaten oder Ernährungsdaten zugreifen.

Archiv und Exporte liegen lokal im Klartext. Das optionale Sitzungstoken wird per Windows-DPAPI geschützt. Pro Konto einen separaten Ordner außerhalb des Git-Verzeichnisses verwenden. Keine Gesundheitsdaten, Sitzungen oder Diagnosedumps hochladen.

## Kategorien und Dateien auswählen

Markierte Kategorien werden exportiert. Ein Klick schaltet jede Kategorie
einzeln ein oder aus. Für eine einzelne Kategorie zuerst „Keine“ wählen.
„Alle“ markiert das gesamte Archiv. Die Auswahl gilt für alle gewählten
Formate und ändert die Synchronisierung nicht.

Nach dem Export öffnet sich „Meine Exporte“. Dort kannst du auch ältere
Dateien nach Datum, Name oder Format suchen. Ein Klick zeigt eine Vorschau
mit bis zu 50 Zeilen, 80 Spalten und gekürzten Zellinhalten. Bei Excel
kannst du das Blatt wechseln. Ein Doppelklick oder „Datei öffnen“ startet
das Windows-Standardprogramm. „Exportordner“ zeigt den jeweiligen Ordner.

## Ernährung ab Version 1.5

Die App ruft alle Ernährungsseiten ab und speichert jedes Lebensmittel einer Mahlzeit separat. Die Summen folgen dem Tagebuchdatum von Zepp. Bestehende Exportdateien bleiben unverändert. Nach dem Synchronisieren bitte neu exportieren.

## Lokaler Build unter Windows x64

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe Zepp.py --selftest
.\.venv\Scripts\python.exe -m PyInstaller --clean --noconfirm ZeppPortable_1_5.spec
```

Der Workflow läuft bei Push auf main, bei Versions-Tags und manuell. Er prüft Quellcode und EXE mit synthetischen Daten ohne Zepp-Anmeldung. Zum Hinzufügen neuer Projektdateien die Positivliste in .gitignore erweitern.

## Referenzen

- [Ernährung](https://github.com/lcanis/zepp-food-extractor)
- [Training](https://github.com/rolandsz/Mi-Fit-and-Zepp-workout-exporter)
- [Aktivität und Körperdaten](https://github.com/kubulashvili/zepp-life-mcp)
- [Gewichtshistorie](https://github.com/AlexxIT/SmartScaleConnect/blob/master/pkg/zepp/client.go)
- [API-Formate](https://github.com/EvanCooke/zepp-export/blob/main/docs/api-reference.md)
