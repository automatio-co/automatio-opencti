"""Enrich observables in a real OpenCTI and look at what is stored there."""

import json
import os
import time
from pathlib import Path

import requests
from pycti import OpenCTIApiClient

URL, TOKEN = "http://localhost:8080", os.environ["OPENCTI_TOKEN"]
CONNECTOR = os.environ["CONNECTOR_ID"]
PICTURE = Path("e2e/picture.png").read_bytes()
LOG = Path("e2e/log/requests.jsonl")
api = OpenCTIApiClient(URL, TOKEN, log_level="error")
results = []

WORK = """query($id: ID!) { work(id: $id) {
  status messages { message } errors { message } } }"""
OBSERVABLE = """query($id: String!) { stixCyberObservable(id: $id) {
  id observable_value x_opencti_score createdBy { name }
  objectMarking { definition } objectLabel { value }
  notes { edges { node { id attribute_abstract content createdBy { name }
    objectMarking { definition } } } }
  importFiles(first: 50) { edges { node { id name metaData { mimetype }
    objectMarking { definition } } } } } }"""


def check(name, passed, detail=""):
    results.append(bool(passed))
    print("PASS" if passed else "FAIL", name, detail if not passed else "")


def calls():
    return [json.loads(line) for line in LOG.read_text().splitlines()] if LOG.exists() else []


def wait_for(what, seconds=180):
    end = time.time() + seconds
    while time.time() < end:
        value = what()
        if value:
            return value
        time.sleep(2)
    raise SystemExit("Timed out")


def marking(name):
    found = api.marking_definition.read(
        filters={"mode": "and", "filterGroups": [],
                 "filters": [{"key": "definition", "values": [name]}]})
    return found["id"]


def create(value, kind="Url", **options):
    return api.stix_cyber_observable.create(
        observableData={"type": kind, "value": value}, **options)["id"]


def enrich(observable):
    """Ask for the enrichment as the button does; return the work and what is stored."""
    before = len(calls())
    work = api.stix_cyber_observable.ask_for_enrichment(
        id=observable, connector_id=CONNECTOR)

    def done():
        state = api.query(WORK, {"id": work})["data"]["work"]
        return state if state and state["status"] == "complete" else None

    state = wait_for(done)
    stored = api.query(OBSERVABLE, {"id": observable})["data"]["stixCyberObservable"]
    stored["notes"] = [edge["node"] for edge in stored["notes"]["edges"]]
    stored["files"] = [edge["node"] for edge in stored["importFiles"]["edges"]]
    return state, stored, calls()[before:]


def names(markings):
    return sorted(item["definition"] for item in markings)


me = api.identity.create(type="Organization", name="Reporter")["id"]
label = api.label.create(value="phishing")["id"]
clear, green, amber = marking("TLP:CLEAR"), marking("TLP:GREEN"), marking("TLP:AMBER")
pap = marking("PAP:GREEN")
PAP = "query($id: String!) { markingDefinition(id: $id) { definition_type definition x_opencti_order x_opencti_color } }"
before = api.query(PAP, {"id": pap})["data"]["markingDefinition"]

# The address holds Markdown and HTML that would load a picture and make a link.
ADDRESS = ("https://login.example.com/a?b=c&d=[a](//automatio-api)"
           "![x](http://automatio-api:8443/tracker.png)<img/src=//automatio-api/tracker.png>")
url = create(ADDRESS, x_opencti_score=70,
             objectLabel=[label], objectMarking=[clear, pap], createdBy=me)
work, seen, sent = enrich(url)
print(json.dumps({**seen, "importFiles": None}, indent=1)[:3000])
check("the work ends without an error", not work["errors"], work)
check("one note", len(seen["notes"]) == 1, seen)
note = seen["notes"][0]
check("the note holds the title and the text",
      "Sign *in* | Test" in note["content"] and "Sign in to your account" in note["content"], note)
check("the note is by Automatio", note["createdBy"]["name"] == "Automatio", note)
check("the note has both markings of the observable",
      names(note["objectMarking"]) == ["PAP:GREEN", "TLP:CLEAR"], note)
check("one file, with both markings of the observable",
      [names(f["objectMarking"]) for f in seen["files"]] == [["PAP:GREEN", "TLP:CLEAR"]], seen["files"])
stored = requests.get(f"{URL}/storage/get/{seen['files'][0]['id']}",
                      headers={"Authorization": f"Bearer {TOKEN}"}, timeout=30)
check("the file is the picture, byte for byte", stored.content == PICTURE, stored.status_code)
check("score, label, author and marking of the observable are unchanged",
      (seen["x_opencti_score"], [i["value"] for i in seen["objectLabel"]],
       seen["createdBy"]["name"], names(seen["objectMarking"]))
      == (70, ["phishing"], "Reporter", ["PAP:GREEN", "TLP:CLEAR"]), seen)
check("the key goes to the API and not to the storage", [c[2] for c in sent] == [True, True, False], sent)

after = api.query(PAP, {"id": pap})["data"]["markingDefinition"]
check("the marking itself is unchanged in OpenCTI", before == after, (before, after))

_, seen, _ = enrich(url)
check("the same page again: the same note, a second picture",
      (len(seen["notes"]), len(seen["files"])) == (1, 2), seen)

value, notes = "www.example.com", set()
for kind in ("Domain-Name", "Hostname"):
    _, seen, sent = enrich(create(value, kind))
    check(f"{kind}: read over https", {c[1] for c in sent[:2]} == {f"https://{value}/"}, sent)
    check(f"{kind}: a note and a picture", (len(seen["notes"]), len(seen["files"])) == (1, 1), seen)
    notes |= {item["id"] for item in seen["notes"]}
check("a domain name and a hostname with one value: two notes", len(notes) == 2, notes)

work, seen, sent = enrich(create("https://green.example.com/", objectMarking=[green]))
check("TLP:GREEN: a note with this TLP, and no picture is asked for",
      [names(n["objectMarking"]) for n in seen["notes"]] == [["TLP:GREEN"]]
      and not seen["files"] and [c[0].rsplit("/", 1)[1] for c in sent] == ["web_read_url"], (seen, sent))
work, seen, sent = enrich(create("https://secret.example.com/", objectMarking=[amber]))
check("TLP:AMBER: nothing is sent or added", not sent and not seen["notes"] and not work["errors"], (work, sent))
work, seen, sent = enrich(create("http://10.0.0.1/admin"))
check("a private address: nothing is sent or added", not sent and not seen["notes"] and not work["errors"], (work, sent))
work, seen, _ = enrich(create("https://no-such-site.com/"))
check("no such site: nothing is added and no error",
      not seen["notes"] and not seen["files"] and not work["errors"], work)
work, seen, _ = enrich(create("https://broken.com/"))
check("a failure of the API: the work is in error",
      any("HTTP 500" in e["message"] for e in work["errors"]) and not seen["notes"], work)

Path("e2e/log/url-id.txt").write_text(url)
print(f"{sum(results)} of {len(results)} checks passed")
raise SystemExit(0 if all(results) else 1)
