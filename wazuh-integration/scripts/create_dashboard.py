"""Cree le tableau de bord CloudGuard dans Wazuh Dashboard, puis l'exporte en NDJSON."""
import json
import urllib.parse

from common import HERE
from indexer_api import dashboard

OUT = HERE / "dashboard" / "cloudguard-dashboard.ndjson"
CLASSIC = "rule.groups:cloudguard_baseline"
ML = "rule.groups:cloudguard_ml"
RAW = 'data.eventSource:"s3.amazonaws.com"'
WINDOW = "data.event_type:cloudguard_window"
PREDICTION = "data.event_type:cloudguard_prediction"


def save(kind, ident, attributes, references=()):
    dashboard("POST", f"/api/saved_objects/{kind}/{ident}?overwrite=true",
              {"attributes": attributes, "references": list(references)})


def index_pattern(ident, pattern):
    q = urllib.parse.urlencode({"pattern": pattern, "meta_fields": ["_source", "_id"]}, doseq=True)
    fields = json.loads(dashboard("GET", f"/api/index_patterns/_fields_for_wildcard?{q}"))["fields"]
    save("index-pattern", ident, {"title": pattern, "timeFieldName": "timestamp", "fields": json.dumps(fields)})


def source(query, index):
    name = "kibanaSavedObjectMeta.searchSourceJSON.index"
    body = {"query": {"query": query, "language": "kuery"}, "filter": [], "indexRefName": name}
    return {"searchSourceJSON": json.dumps(body)}, [{"name": name, "type": "index-pattern", "id": index}]


def terms(field, label, schema="segment", size=20, order="1"):
    return {"id": "2" if schema == "segment" else "3", "enabled": True, "type": "terms", "schema": schema,
            "params": {"field": field, "orderBy": order, "order": "desc" if order == "1" else "asc", "size": size,
                       "otherBucket": False, "missingBucket": False, "customLabel": label}}


def chart(kind, aggs, x="", y="Nombre"):
    if kind == "pie":
        params = {"type": "pie", "addTooltip": True, "addLegend": True, "legendPosition": "right", "isDonut": True,
                  "labels": {"show": True, "values": True, "last_level": True, "truncate": 100}}
    elif kind == "metric":
        params = {"type": "metric", "addTooltip": True, "addLegend": False, "metric": {
            "percentageMode": False, "useRanges": False, "colorSchema": "Green to Red", "metricColorMode": "None",
            "colorsRange": [{"from": 0, "to": 10000}], "labels": {"show": True}, "invertColors": False,
            "style": {"bgFill": "#000", "bgColor": False, "labelColor": False, "subText": "", "fontSize": 40}}}
    else:
        params = {"type": "histogram", "grid": {"categoryLines": False}, "addTooltip": True, "addLegend": True,
                  "legendPosition": "right", "times": [], "addTimeMarker": False, "labels": {"show": False},
                  "thresholdLine": {"show": False, "value": 10, "width": 1, "style": "full", "color": "#E7664C"},
                  "categoryAxes": [{"id": "CategoryAxis-1", "type": "category", "position": "bottom", "show": True,
                                    "style": {}, "scale": {"type": "linear"}, "title": {"text": x},
                                    "labels": {"show": True, "filter": True, "truncate": 100}}],
                  "valueAxes": [{"id": "ValueAxis-1", "name": "LeftAxis-1", "type": "value", "position": "left",
                                 "show": True, "style": {}, "scale": {"type": "linear", "mode": "normal"},
                                 "labels": {"show": True, "rotate": 0, "filter": False, "truncate": 100},
                                 "title": {"text": y}}],
                  "seriesParams": [{"show": True, "type": "histogram", "mode": "stacked", "valueAxis": "ValueAxis-1",
                                    "data": {"label": y, "id": "1"}, "drawLinesBetweenPoints": True,
                                    "showCircles": True}]}
    count = {"id": "1", "enabled": True, "type": "count", "schema": "metric", "params": {"customLabel": y}}
    return {"type": kind, "params": params, "aggs": [count, *aggs]}


def filters(named):
    return {"id": "2", "enabled": True, "type": "filters", "schema": "group", "params": {"filters": [
        {"input": {"query": q, "language": "kuery"}, "label": label} for label, q in named]}}


def interval(field, step, label):
    return {"id": "2", "enabled": True, "type": "histogram", "schema": "segment", "params": {
        "field": field, "interval": step, "min_doc_count": False, "has_extended_bounds": False, "customLabel": label}}


TIME = {"id": "2", "enabled": True, "type": "date_histogram", "schema": "segment", "params": {
    "field": "data.eventTime", "interval": "10m", "useNormalizedOpenSearchInterval": False, "scaleMetricValues": False,
    "drop_partials": False, "min_doc_count": 1, "extended_bounds": {}, "customLabel": "Heure de l'evenement (fictive)"}}

# (id, titre, index, requete, graphique, largeur sur 48, hauteur)
VIEWS = [
    ("cg-counts", "Evenements archives", "cg-archives", "",
     chart("metric", [filters([("Journaux S3", RAW), ("Fenetres", WINDOW), ("Predictions", PREDICTION)])], y=""), 24, 8),
    ("cg-alerts-count", "Alertes", "cg-alerts", "rule.groups:cloudguard",
     chart("metric", [filters([("Classiques (niveau 7)", CLASSIC), ("ML (niveau 10)", ML)])], y=""), 24, 8),
    ("cg-time", "Operations S3 par tranche de 10 minutes", "cg-archives", RAW,
     chart("histogram", [TIME, terms("data.eventName", "Operation", "group")], "Heure (dates fictives)"), 48, 13),
    ("cg-op", "Operations S3", "cg-archives", RAW, chart("pie", [terms("data.eventName", "Operation")]), 16, 12),
    ("cg-role", "Activite par compte", "cg-archives", RAW,
     chart("histogram", [terms("data.userIdentity.sessionContext.sessionIssuer.userName", "Compte")]), 16, 12),
    ("cg-bucket", "Activite par bucket", "cg-archives", RAW,
     chart("histogram", [terms("data.requestParameters.bucketName", "Bucket")]), 16, 12),
    ("cg-rules", "Alertes par regle", "cg-alerts", "rule.groups:cloudguard",
     chart("histogram", [terms("rule.id", "Regle", order="_key")]), 16, 12),
    ("cg-objects", "Signal de risque : objets distincts par fenetre", "cg-archives", WINDOW,
     chart("histogram", [interval("data.distinct_objects", 1, "Objets distincts (seuil 5)")], y="Fenetres"), 16, 12),
    ("cg-score", "Signal de risque : score du modele", "cg-archives", PREDICTION,
     chart("histogram", [interval("data.risk_score", 0.05, "Score (seuil 0,25)")], y="Fenetres"), 16, 12),
]


def main():
    index_pattern("cg-archives", "wazuh-archives-*")
    index_pattern("cg-alerts", "wazuh-alerts-*")
    panels, refs, x, y, row = [], [], 0, 0, 0

    def panel(kind, ident, w, h):
        nonlocal x, y, row
        if x + w > 48:
            x, y = 0, y + row
        n = str(len(panels))
        panels.append({"version": "2.19.0", "gridData": {"x": x, "y": y, "w": w, "h": h, "i": n}, "panelIndex": n,
                       "embeddableConfig": {}, "panelRefName": f"panel_{n}"})
        refs.append({"name": f"panel_{n}", "type": kind, "id": ident})
        x, row = x + w, h

    for ident, title, index, query, state, w, h in VIEWS:
        meta, links = source(query, index)
        save("visualization", ident, {"title": title, "visState": json.dumps({"title": title, **state}),
                                      "uiStateJSON": "{}", "description": "", "version": 1,
                                      "kibanaSavedObjectMeta": meta}, links)
        panel("visualization", ident, w, h)
    for ident, title, query, columns in (
            ("cg-ml-list", "Alertes ML : window_id et score", ML, ["rule.id", "data.risk_score", "data.window_id"]),
            ("cg-classic-list", "Alertes classiques : compte et fenetre", CLASSIC,
             ["rule.id", "data.role_name", "data.distinct_objects", "data.max_repeats", "data.window_id"])):
        meta, links = source(query, "cg-alerts")
        save("search", ident, {"title": title, "description": "", "columns": columns, "hits": 0, "version": 1,
                               "sort": [["timestamp", "desc"]], "kibanaSavedObjectMeta": meta}, links)
        panel("search", ident, 24, 14)

    save("dashboard", "cloudguard", {
        "title": "CloudGuard-ML", "description": "Detection classique et ML des acces S3 inhabituels (membre 4)",
        "panelsJSON": json.dumps(panels), "optionsJSON": json.dumps({"useMargins": True, "hidePanelTitles": False}),
        "timeRestore": True, "timeFrom": "now-7d", "timeTo": "now", "version": 1,
        "kibanaSavedObjectMeta": {"searchSourceJSON": json.dumps(
            {"query": {"query": "", "language": "kuery"}, "filter": []})}}, refs)
    OUT.write_text(dashboard("POST", "/api/saved_objects/_export", {
        "objects": [{"type": "dashboard", "id": "cloudguard"}], "includeReferencesDeep": True}).rstrip() + "\n",
        encoding="utf-8")
    print(f"Tableau de bord cree ({len(panels)} panneaux) -> {OUT}")


if __name__ == "__main__":
    main()
