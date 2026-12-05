"""Build the browser's wordfreq lookup for the Twin and Sentinel held-out reference vocabularies."""

import json
from pathlib import Path

from wordfreq import zipf_frequency

from bench.scripts.score_twin import norm

PAGE = Path(__file__).resolve().parent
METAS = [PAGE.parent / "results" / "twin" / "meta.json",
         PAGE.parent / "results" / "sentinel" / "transcripts" / "meta.json"]


def main():
    words = {word for meta in METAS if meta.exists()
             for clip in json.loads(meta.read_text()) for word in norm(clip["transcript"])}
    rare = sorted(word for word in words if not word.isdigit() and zipf_frequency(word, "en") < 4)
    (PAGE / "rare_words.json").write_text(json.dumps(rare, indent=2) + "\n")


if __name__ == "__main__":
    main()
