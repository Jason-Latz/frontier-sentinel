"""Build bench/src/frontier_bench/assets/medical_lexicon.txt from public lists.

Sources (fetched live; the output header records the date and per-source counts):
  1. WHO Model List of Essential Medicines, via WHO's electronic EML (current list, removed medicines
     not shown): https://list.essentialmeds.org/
  2. WHO ICD-10 (2019 version) chapter, block and three-character category titles, chapters I to XIX
     (diseases, injuries, poisonings), via the WHO ICD-10 browser: https://icd.who.int/browse10/2019/en.
     Chapters XX to XXII (external causes such as "pedestrian injured in collision", health-service contact
     codes, special purposes) are skipped: their titles are mostly everyday words.
  3. Common anatomy: NLM MeSH Anatomy [A] descriptors (body regions, organ systems, tissues, fluids) down to
     three tree levels, via the MeSH SPARQL endpoint: https://id.nlm.nih.gov/mesh/

Every source name is split into words with the scorer's normaliser. Function words and ICD boilerplate
("other", "unspecified", "classified" ...) are dropped, and so are drug/ICD words that are very common in
English (wordfreq Zipf >= 5, e.g. "water", "child"); anatomy words are kept whatever their frequency
("heart", "blood"), because a misheard body part is a wrong record too.

  uv run --python 3.12 --with jiwer --with wordfreq python bench/scripts/build_medical_lexicon.py
"""

from __future__ import annotations

import datetime as dt
import html
import json
import re
import sys
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from wordfreq import zipf_frequency

sys.path.insert(0, str(Path(__file__).resolve().parent))
from score_speech import norm

OUT = Path(__file__).resolve().parents[1] / "src" / "frontier_bench" / "assets" / "medical_lexicon.txt"
EEML = "https://list.essentialmeds.org/"
ICD = "https://icd.who.int/browse10/2019/en"
ICD_SKIP = {"XX", "XXI", "XXII"}
MESH_SPARQL = "https://id.nlm.nih.gov/mesh/sparql"
MESH_ROOTS = "01|02|03|04|05|06|07|08|09|10|12|14|15|17"
MESH_QUERY = f"""PREFIX meshv: <http://id.nlm.nih.gov/mesh/vocab#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
SELECT DISTINCT ?label FROM <http://id.nlm.nih.gov/mesh> WHERE {{
 ?d a meshv:TopicalDescriptor ; rdfs:label ?label ; meshv:treeNumber ?t . ?t rdfs:label ?tn .
 FILTER(REGEX(?tn, "^A({MESH_ROOTS})(\\\\.[0-9]{{3}}){{0,2}}$")) }}"""

STOP = {
    "a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "in", "into", "is", "it",
    "its", "of", "on", "or", "other", "others", "the", "to", "with", "without", "not", "no",
    "nos", "due", "than", "that", "this", "these", "those", "which", "who", "whom", "whose",
    "via", "per", "under", "over", "between", "within", "during", "after", "before", "certain",
    "unspecified", "specified", "classified", "elsewhere", "unknown", "multiple", "part",
    "parts", "site", "sites", "type", "types", "involving", "related", "affecting", "following",
    "including", "excluding", "influencing", "occurring", "originating", "mainly", "chiefly",
    "predominantly", "primarily", "principally",
}


def get(url: str, data: dict | None = None) -> str:
    if data:
        url = f"{url}?{urllib.parse.urlencode(data)}"
    req = urllib.request.Request(url, headers={"User-Agent": "frontier-sentinel-lexicon/1.0"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read().decode("utf-8")


def eml_names() -> list[str]:
    page = get(EEML)
    return [html.unescape(t) for t in re.findall(r'<h5 class="medicine-name" title="([^"]+)"', page)]


def icd_titles() -> list[str]:
    def children(cid: str) -> list[dict]:
        return json.loads(get(f"{ICD}/JsonGetChildrenConcepts", {"ConceptId": cid, "useHtml": "false"}))

    chapters = [c for c in json.loads(get(f"{ICD}/JsonGetRootConcepts", {"useHtml": "false"}))
                if c["ID"] not in ICD_SKIP]
    with ThreadPoolExecutor(8) as ex:
        blocks = [b for bs in ex.map(children, [c["ID"] for c in chapters]) for b in bs]
        cats = [c for cs in ex.map(children, [b["ID"] for b in blocks if not b["isLeaf"]]) for c in cs]
    # labels look like "A00 Cholera", "A00-A09 Intestinal infectious diseases", "I Certain infectious ..."
    return [c["label"].split(" ", 1)[1] for c in chapters + blocks + cats if " " in c["label"]]


def mesh_anatomy() -> list[str]:
    res = json.loads(get(MESH_SPARQL, {"query": MESH_QUERY, "format": "JSON", "limit": "2000"}))
    return [b["label"]["value"] for b in res["results"]["bindings"]]


def words(names: list[str], keep_common: bool) -> set[str]:
    out = set()
    for n in names:
        for w in norm(n):
            if len(w) < 3 or w in STOP or not re.search("[a-z]", w) or re.search("[0-9]", w):
                continue
            if not keep_common and zipf_frequency(w, "en") >= 5.0:
                continue
            out.add(w)
    return out


def main() -> None:
    eml, icd, mesh = eml_names(), icd_titles(), mesh_anatomy()
    w_eml, w_icd, w_mesh = words(eml, False), words(icd, False), words(mesh, True)
    lex = sorted(w_eml | w_icd | w_mesh)
    header = f"""# Medical lexicon for bench/scripts/score_speech.py: one lowercase word per line.
# Built {dt.date.today().isoformat()} by bench/scripts/build_medical_lexicon.py (see its docstring for the filters).
# Sources:
#   WHO Model List of Essential Medicines, electronic EML (current list): {EEML}
#     {len(eml)} medicine names -> {len(w_eml)} words
#   WHO ICD-10 2019 chapter (I-XIX), block and 3-character category titles: {ICD}
#     {len(icd)} titles -> {len(w_icd)} words
#   NLM MeSH Anatomy [A] descriptors, tree levels 1-3 (A{MESH_ROOTS.replace('|', ',A')}): https://id.nlm.nih.gov/mesh/
#     {len(mesh)} descriptors -> {len(w_mesh)} words
# Total unique words: {len(lex)}
"""
    OUT.write_text(header + "\n".join(lex) + "\n")
    print(header)


if __name__ == "__main__":
    main()
