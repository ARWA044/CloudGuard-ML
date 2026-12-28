"""Simulation STATIQUE d'un sous-ensemble du moteur de regles Wazuh.

Ce n'est PAS Wazuh : elle sert a detecter tot une erreur de logique et a
predire les alertes attendues. La preuve reelle vient de ci/run_wazuh.sh.
Reproduit : JSON aplati en texte, <field>, <if_sid>, niveau 0 evalue en premier
(priorite interne 9900 de Wazuh) puis niveaux decroissants, arret au premier
arbre qui correspond. Ordre corrige apres un essai sur le vrai Wazuh.
"""
import re
import xml.etree.ElementTree as ET

KNOWN = {"decoded_as", "field", "if_sid", "description", "mitre", "group", "options", "info"}


def flatten(obj, prefix=""):
    out = {}
    for k, v in obj.items():
        if isinstance(v, dict):
            out.update(flatten(v, prefix + k + "."))
        elif isinstance(v, bool):
            out[prefix + k] = str(v).lower()
        elif isinstance(v, float) and not v.is_integer():
            out[prefix + k] = f"{v:f}"
        elif isinstance(v, list):
            out[prefix + k] = str(v)
        elif v is not None:
            out[prefix + k] = str(int(v)) if isinstance(v, float) else str(v)
    return out


def pattern(node):
    text = node.text or ""
    if node.get("type") != "pcre2":  # OS_Regex : "\." = tout caractere, "." = un point
        text = text.replace("\\.", "\0").replace(".", "\\.").replace("\0", ".")
    return re.compile(text, re.S)


class Rules:
    def __init__(self, *xml_texts):
        self.roots, self.children = [], {}
        for text in xml_texts:
            text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
            for r in ET.fromstring(f"<root>{text}</root>").iter("rule"):
                rule = {"id": r.get("id"), "level": int(r.get("level")),
                        "fields": [(f.get("name"), pattern(f)) for f in r.findall("field")],
                        "supported": {c.tag for c in r} <= KNOWN}
                parents = [s.strip() for s in (r.findtext("if_sid") or "").split(",") if s.strip()]
                if parents:
                    for sid in parents:
                        self._add(self.children.setdefault(sid, []), rule)
                elif r.findtext("decoded_as") == "json":
                    self._add(self.roots, rule)

    @staticmethod
    def _add(rules, rule):
        rank = lambda r: r["level"] or 99
        at = next((i for i, r in enumerate(rules) if rank(rule) > rank(r)), len(rules))
        rules.insert(at, rule)

    def _match(self, rule, event):
        if not rule["supported"]:
            return None
        if not all(n in event and p.search(event[n]) for n, p in rule["fields"]):
            return None
        for child in self.children.get(rule["id"], []):
            found = self._match(child, event)
            if found:
                return found
        return rule

    def evaluate(self, record):
        """Renvoie (id, niveau) de la regle finale, ou None."""
        event = flatten(record)
        for rule in self.roots:
            found = self._match(rule, event)
            if found:
                return found["id"], found["level"]
        return None
