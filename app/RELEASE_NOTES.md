# Release Notes

<!-- Hier pflegen. Aufbau: "## Abschnitt", "### Unterabschnitt" (z. B. eine Version), Stichpunkte mit "- ",
     sonst normaler Absatz. Neue Versionen oben unter "## Versionen" eintragen.
     Der Text erscheint in der App beim Klick auf das Info-Symbol neben der Versionsnummer.
     Die englische Fassung steht in RELEASE_NOTES.en.md und bekommt dieselben Versionen. -->

## Zusammenfassung

emunutes-F14 schreibt Gespräche mit, kodiert sie mit der qualitativen Inhaltsanalyse nach Mayring und erstellt daraus ein Protokoll. Whisper wandelt die Aufnahme in Text um, ein Sprachmodell übernimmt Kodierung und Protokoll. Beide Modelle laufen auf eigenen Servern und sind austauschbar.

## Versionen

### 0.5.0
- Kodierprofile gibt es jetzt auf Deutsch und Englisch: Wer Beschreibung, Definition, Ankerbeispiel oder Kodierregel in einer Sprache ändert, überschreibt damit die andere Fassung. Das eigene LLM übersetzt im Hintergrund und holt nach, was ohne Verbindung liegen bleibt
- Unter „Übersetzungen“ steht zu jeder Übersetzung Quelle, Richtung, Zeitpunkt, Modell und Version der Anweisung

### 0.4.0
- Die ganze App gibt es jetzt auch auf Englisch: Der Knopf „EN“ oder „DE“ oben rechts schaltet die Sprache um, der Browser merkt sich die Wahl

### 0.3.4
- Oben auf jeder Seite steht jetzt der Hinweis, dass emunutes-F14 ein Prototyp ist und gerade nutzerzentrierte Tests laufen

### 0.3.3
- Sicherheit: Pakete für Webserver und Datei-Uploads in App und Audio-Dienst aktualisiert (FastAPI, Starlette, uvicorn, python-multipart). Damit sind 14 bekannte Schwachstellen behoben, an der Bedienung ändert sich nichts

### 0.3.2
- App und Audio-Dienst laufen auf gehärteten Docker-Images ohne Shell und Paketmanager und immer ohne Root-Rechte

### 0.3.1
- Neue Farben für den Orbit: Ultramarin hinten, Rosa in der Mitte, Flieder mit Pfirsich und Blau vorne. Er ist jetzt wie mit Gouache gemalt, mit sichtbaren Pinselstrichen und durchscheinenden Schichten
- Hinter der Aufnahme liegt dezent eine gemalte Wolkenwelt mit kleinen Sternen. Das Symbol im Browser-Tab passt dazu

### 0.3.0
- Die Live-Kodierung arbeitet jetzt induktiv: Das Sprachmodell bildet während der Aufnahme selbst Themen aus dem Gesagten, ordnet neue Aussagen zu, legt ähnliche Themen zusammen und fasst jedes kurz zusammen. Zu jedem Thema stehen die Zahl der Textstellen und das jüngste Zitat
- Das Kodierprofil (z. B. Beschluss, Aufgabe, Offene Frage) gilt für die zweite Iteration nach „Meeting beenden“
- Steht die Kodierung still, nennt der Mitschnitt jetzt dauerhaft den Grund, zum Beispiel ein nicht anerkanntes Zertifikat. Vorher verschwand die Meldung nach jedem neuen Abschnitt
- Behoben: Kennt der LLM-Server den JSON-Modus nicht, fragt die App ohne ihn weiter. Endlose oder unbrauchbare Antworten halten die Kodierung nicht mehr an, und ein nicht erreichbarer Server wird nach 10 Sekunden gemeldet statt nach 10 Minuten
- HTML- und JSON-Export enthalten die Themen mit Zusammenfassung und allen Textstellen

### 0.2.2
- Das Info-Symbol neben der Versionsnummer ist jetzt genauso hoch wie die Nummer und steht auf derselben Linie. Es ist besser anklickbar als vorher

### 0.2.1
- Der Orbit besteht jetzt aus drei durchsichtigen Schichten in Lila, Blauviolett und Blau. Sie wabern, drehen sich langsam und atmen ruhig. Spricht jemand, pulsieren sie direkt mit der Stimme
- Hinter der Aufnahme liegt ein dezentes Weltall mit zarten Nebeln und kleinen Sternen
- Das Symbol im Browser-Tab zeigt dieselben Formen. Sie atmen, solange aufgenommen wird
- Löschen geht jetzt direkt in der Liste der Besprechungen, auch bei fehlgeschlagenen. Vorher kommt eine Rückfrage
- Behoben: Nach „Neu auswerten“ schloss sich die Ansicht rechts

### 0.2.0
- Dritte Spalte: Neben Rohfassung und Kodierung steht jetzt je Kategorie eine kurze Zusammenfassung. Sie aktualisiert sich während der Aufnahme
- „Meeting beenden“ erstellt die Zusammenfassungen je Kategorie aus der zweiten Iteration neu. Sie stehen auch im HTML- und JSON-Export
- Freundlicherer Orbit: runde, weiche Bahnen und schwebende Lichtpunkte in Lila und Hellblau statt Blitzen, dazu ein ruhiges Atmen

### 0.1.0
- Aufnahme direkt im Browser, mit Pause. Solange sie läuft, pulsiert ein Orbit, der auf die Stimme reagiert
- Über dem Orbit läuft der Mitschnitt mit: links die Rohfassung, rechts die erste Kodierung, dazu eine Anzeige, wie gut die Erkennung ist
- Lange Termine: Die Aufnahme wird laufend in kleinen Stücken gesichert, geschnitten wird in Sprechpausen
- „Meeting beenden“ startet die zweite Iteration der Kodierung über das ganze Material und danach das Protokoll
- Kodierprofile mit anpassbaren Kategorien, Vorlagen für Besprechungen und Auditgespräche
- Upload von Audio- und Videodateien
- Zeitmarken führen vom Protokoll zur Stelle in der Rohfassung
- Export als HTML und JSON
