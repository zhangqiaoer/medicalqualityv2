import hashlib
import json
import re
import unicodedata
from pathlib import Path

from app.schemas.result import Citation


def normalize(name):
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", name).casefold())


def bigrams(name):
    return set(zip(name, name[1:]))


class Medicine:
    """V1 的精确优先与 Dice 字符召回，直接读取原始药品字典。"""

    def __init__(self, directory: Path):
        self.entries = []
        for path in sorted(directory.glob("*_QC.json")):
            dictionary = json.loads(path.read_text(encoding="utf-8"))
            version = re.search(r"(?:19|20)\d{2}(?:[^_]*?第\d+版)?", path.name)
            for name, value in dictionary.items():
                if isinstance(value, dict):
                    identity = hashlib.sha256((path.name + "\0" + name).encode()).hexdigest()[:20]
                    citation = Citation(guideline_id="MED-" + identity, name=name, source=path.name,
                                        version=version[0] if version else None, entry=value)
                    key = normalize(name)
                    self.entries.append((key, bigrams(key), citation))

    def retrieve(self, name, limit=5):
        query = normalize(name)
        if not query:
            return []
        query_pairs = bigrams(query)
        candidates = {key: pairs for key, pairs, _ in self.entries}
        scores = {}
        if query in candidates:
            scores[query] = 1.0
        else:
            for key, pairs in candidates.items():
                if query_pairs and pairs:
                    score = 2 * len(query_pairs & pairs) / (len(query_pairs) + len(pairs))
                    if score >= 0.30:
                        scores[key] = score
        selected = set(sorted(scores, key=lambda key: (-scores[key], key))[:limit])
        ranked = [(scores[key], entry) for key, _, entry in self.entries if key in selected]
        return [entry for _, entry in sorted(
            ranked, key=lambda item: (-item[0], item[1].name, item[1].source)
        )]
