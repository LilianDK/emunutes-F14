"""Kodierprofile in zwei Sprachen über die API."""
import translations
from conftest import WS

DE, EN = "Aussagen zu möglichen Schäden.", "Statements about possible damage."
ENGLISH = {**WS, "X-Language": "en"}


def run(answers):
    def ask(prompt):
        return answers.get(prompt.split("<text>\n", 2)[-1].rsplit("\n</text>", 1)[0], "")
    translations.worker.ask = ask
    translations.worker.stopped.clear()   # vorige Tests haben die App schon beendet
    translations.worker.refused.clear()
    return translations.worker.run_once()


def profile(definition, **more):
    return {"name": "Risiken", "categories": [{"key": "", "name": "Risiko", "form": "liste", "definition": definition}], **more}


def definition(client, i, headers):
    return next(p for p in client.get("/api/profiles", headers=headers).json()["profiles"] if p["id"] == i)["categories"][0]["definition"]


def test_profil_in_beiden_sprachen(client):
    saved = client.post("/api/profiles", json=profile(EN), headers=ENGLISH).json()
    assert saved["categories"][0]["definition"] == EN
    assert run({EN: DE}) == 1
    assert (definition(client, saved["id"], WS), definition(client, saved["id"], ENGLISH)) == (DE, EN)
    lineage = client.get(f"/api/profiles/{saved['id']}/translations", headers=WS).json()
    assert lineage["waiting"] == 0 and [(e["source"], e["de"], e["en"]) for e in lineage["log"]] == [("en", DE, EN)]
    # unverändert gespeichert: keine neue Übersetzung
    client.put(f"/api/profiles/{saved['id']}", json=profile(EN), headers=ENGLISH)
    assert definition(client, saved["id"], WS) == DE and run({}) == 0
    # andere Browser sehen nichts davon
    assert client.get(f"/api/profiles/{saved['id']}/translations", headers={"X-Workspace": "b" * 32}).status_code == 404


def test_vorlage_auf_englisch_angepasst(client):
    standard = client.get("/api/profiles", headers=WS).json()["profiles"][0]
    german = standard["categories"][0]["definition"]
    run({german: "Something that was agreed on."})
    english = next(p for p in client.get("/api/profiles", headers=ENGLISH).json()["profiles"] if p["id"] == "standard")
    assert english["categories"][0]["definition"] == "Something that was agreed on."
    english["name"] = "Meine Vorlage"
    client.put("/api/profiles/standard", json=english, headers=ENGLISH)
    assert definition(client, "standard", WS) == german
    assert definition(client, "standard", ENGLISH) == "Something that was agreed on."
