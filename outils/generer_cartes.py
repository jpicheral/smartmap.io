"""Génère les fichiers Cartograph, OruxMaps et AlpineQuest à partir des fichiers Locus.

Les fichiers locus/*.xml sont la source unique : les modifier, puis lancer depuis la racine du dépôt
    python outils/generer_cartes.py
"""
import json
import xml.etree.ElementTree as ET
from pathlib import Path
from xml.sax.saxutils import escape

RACINE = Path(__file__).resolve().parent.parent
UA = "Mozilla/5.0 (Windows NT 6.1; Win64; x64; rv:47.0) Gecko/20100101 Firefox/47.0"

# Zooms réellement servis, quand le fichier Locus est plus large (mesurés le 25/12/2026)
ZOOMS = {1100: (0, 18), 1111: (6, 16), 1210: (0, 17), 1211: (0, 17), 1213: (0, 18), 1214: (0, 18),
         1215: (0, 18), 1400: (0, 16), 1810: (8, 16)}
# Serveurs OSM : on laisse l'application s'identifier elle-même
SANS_UA = {"OSM", "Waymarked Trails"}
# Pas de téléchargement de zones (serveur bénévole d'OSM France)
SANS_TELECHARGEMENT = {10932}
ATTRIBUTION = {"IGN France": "© IGN", "IGN LiDAR": "© IGN", "SwissTopo": "© swisstopo", "IGN Espagne": "© IGN España",
               "Autriche": "© BEV", "Belgique": "© IGN Belgique (NGI)", "Google": "© Google", "Bing": "© Microsoft",
               "Waymarked Trails": "© waymarkedtrails.org, OpenStreetMap contributors",
               "OSM": "© OpenStreetMap contributors", "Strava": "© Strava.com"}
ATTRIBUTION_CARTE = {1215: "© OFT", 1214: "© OFROU / SuisseMobile",
                     10930: "© OpenStreetMap contributors, SRTM, OpenTopoMap (CC-BY-SA)"}

# Cartograph : identifiant et nom déjà installés chez les utilisateurs, à ne pas changer
CG_NOM = {1100: "Scan FR", 1102: "Orthophoto FR", 1104: "Plan FR", 1110: "Pente FR", 1111: "Iti ski FR",
          1200: "Scan CH", 1210: "Pente CH", 1211: "Iti ski CH", 1213: "Iti pedestre CH", 1214: "Iti VTT CH",
          1215: "Arret TP CH", 1300: "Scan ES", 1301: "Image ES", 1400: "Scan AU",
          1401: "Strava All", 1402: "Strava Run", 1403: "Strava Ride", 1404: "Strava Ski", 1405: "Strava VTT",
          1406: "Strava Gravel", 1407: "Strava Skirando"}
CG_DOSSIER = {"IGN France": "France", "IGN LiDAR": "France", "SwissTopo": "Suisse", "IGN Espagne": "Espagne",
              "Catalogne": "Espagne", "Autriche": "Autriche", "Belgique": "Belgique", "Italie": "Italie",
              "OpenSlopeMap": "Alpes", "Google": "Google", "Bing": "Monde", "Waymarked Trails": "Waymarked",
              "OSM": "OSM", "Strava": "strava"}
CG_TITRE = {"strava": "Strava", "Waymarked": "Waymarked Trails"}
CG_PARENT = {"Google": "Monde", "Waymarked": "Monde", "OSM": "Monde"}


def lire(fichier):
    cartes = []
    for p in ET.parse(RACINE / "locus" / fichier).getroot():
        t = lambda b: (p.findtext(b) or "").strip()
        n, bing = int(p.get("id")), p.get("type") == "5"
        decalage = 0 if bing else int(t("zoomPart").split("-")[1])
        # Bing : zoomPart « 25-{z} », Locus numérote à l'envers
        zmin, zmax = (1, 19) if bing else (int(t("zoomMin")) - decalage, int(t("zoomMax")) - decalage)
        if n in ZOOMS:
            zmin, zmax = ZOOMS[n]
        cartes.append(dict(
            id=n, groupe=t("name"), mode=t("mode"), url=t("url").replace("{x}.jpg", "{x}").replace("&&", "&"),
            serveurs=[s for s in t("serverPart").split(";") if s], zmin=zmin, zmax=zmax, px=int(t("tileSize")),
            fond=int(p.get("background")), usage=t("usage"), entete=t("extraHeader"), bing=bing,
            attribution=t("attribution").replace("(c)", "©") if n not in ATTRIBUTION_CARTE and t("name") != "Google" and t("attribution")
            else ATTRIBUTION_CARTE.get(n, ATTRIBUTION.get(t("name"), ""))))
    return cartes


def cartograph(cartes, sortie):
    # Les superpositions se font dans l'application : pas de carte composée
    cartes = [c for c in cartes if c["fond"] == -1]
    cles = []
    for c in cartes:
        d = CG_DOSSIER[c["groupe"]]
        for k in (CG_PARENT.get(d), d):
            if k and k not in cles:
                cles.append(k)
    maps = []
    for c in cartes:
        nom = CG_NOM.get(c["id"], f'{c["groupe"]} {c["mode"]}')
        url = c["url"]
        if c["bing"]:
            url = url.replace("{c}", "{quadkey}")
        if c["serveurs"]:  # Cartograph remplace toujours {s} par « a »
            url = url.replace("{s}", c["serveurs"][0])
        m = {"name": {"default": nom}, "description": {"default": ""},
             "type": "onlinemap_bing" if c["bing"] else "onlinemap", "url": url, "attribution": c["attribution"],
             "defaultLatitude": 45.2, "defaultLongitude": 5.7, "defaultZoom": 8,
             "minZoom": c["zmin"], "maxZoom": c["zmax"], "projection": "EPSG_4326"}
        if c["groupe"] not in SANS_UA:
            m["headers"] = [{"key": "User-Agent", "value": UA}]
        m["unique_id"] = CG_NOM.get(c["id"], f'smartmap-{c["id"]}')
        m["folder_key"] = CG_DOSSIER[c["groupe"]]
        maps.append(m)
    dossiers = [{"name": {"default": CG_TITRE.get(k, k)}, "description": {"default": ""},
                 "folder_key": CG_PARENT.get(k, ""), "key": k} for k in cles]
    ecrire(sortie, json.dumps({"version": 3, "folders": dossiers, "maps": maps}, ensure_ascii=False, indent="\t") + "\n")


def variables(url):
    for v in "xyzs":
        url = url.replace("{%s}" % v, "{$%s}" % v)
    return url


def orux(cartes, sortie):
    s = '<?xml version="1.0" encoding="UTF-8"?>\n<!-- À copier dans oruxmaps/mapfiles/customonlinemaps/ -->\n<onlinemapsources>\n'
    for c in cartes:
        # Superpositions à faire dans l'application ; Bing : codage quadkey non documenté pour OruxMaps
        if c["fond"] != -1 or c["bing"]:
            continue
        ua = "{om}" if c["groupe"] in SANS_UA else UA
        proj = "MERCATORESFERICAx512" if c["px"] == 512 else "MERCATORESFERICA"
        s += f'''	<onlinemapsource uid="{700000 + c["id"]}">
		<name>{escape(c["groupe"] + " - " + c["mode"])}</name>
		<url><![CDATA[{variables(c["url"])}]]></url>
		<website><![CDATA[{c["attribution"]}]]></website>
		<minzoom>{c["zmin"]}</minzoom>
		<maxzoom>{c["zmax"]}</maxzoom>
		<projection>{proj}</projection>
		<servers>{",".join(c["serveurs"])}</servers>
		<httpparam name="User-Agent">{ua}</httpparam>
		<cacheable>1</cacheable>
		<downloadable>{0 if c["id"] in SANS_TELECHARGEMENT else 1}</downloadable>
		<maxtilesday>0</maxtilesday>
		<maxthreads>0</maxthreads>
		<xop></xop>
		<yop></yop>
		<zop></zop>
		<qop></qop>
		<sop></sop>
	</onlinemapsource>
'''
    ecrire(sortie, s + "</onlinemapsources>\n")


def alpinequest(cartes, titre, sortie):
    par_id = {c["id"]: c for c in cartes}
    simple = {c["url"]: c["id"] for c in cartes if c["fond"] == -1}
    s = f'<?xml version="1.0" encoding="utf-8" ?>\n<aqx version="11">\n\t<name>{titre}</name>\n\t<description>jpicheral.github.io/smartmap.io</description>\n'

    def couches(c):  # du fond vers le dessus
        return (couches(par_id[c["fond"]]) if c["fond"] != -1 else []) + [simple[c["url"]]]
    for c in cartes:
        if c["fond"] != -1:
            s += f'\n\t<composite-source id="SMARTMAP{c["id"]}" type="topo">\n\t\t<name>{escape(c["groupe"] + " - " + c["mode"])}</name>\n'
            s += "".join(f'\t\t<layer id="SMARTMAP{i}"/>\n' for i in couches(c)) + "\t</composite-source>\n"
    for c in cartes:
        if c["fond"] != -1:
            continue
        u, g = c["usage"], c["groupe"]
        typ = ("hybrid" if c["mode"] == "Hybrid" else "satellite" if "photo" in u else "nautical" if "nautical" in u
               else "hillshade" if "Relief" in c["mode"] else "roads" if "road" in u else "topo")
        couche = ""
        if "overlay" in u:
            couche = ' layer="true" opacity="50" blending="multiply"' if "Pentes" in c["mode"] else ' layer="true"'
        entetes = ""
        if "data.geopf.fr" in c["url"]:
            entetes += "\t\t\t<referer><![CDATA[https://data.geopf.fr/]]></referer>\n"
        if c["bing"]:
            entetes += "\t\t\t<referer><![CDATA[https://www.bing.com/maps/]]></referer>\n"
        if g not in SANS_UA:
            entetes += f"\t\t\t<user-agent>{UA}</user-agent>\n"
        url = variables(c["url"].replace("{c}", "{$q}"))
        serveurs = "".join(f'\t\t\t<server><![CDATA[{url.replace("{$s}", v)}]]></server>\n' for v in (c["serveurs"] or [""]))
        s += f'''
	<source id="SMARTMAP{c["id"]}" type="{typ}"{couche}>
		<name>{escape(g + " - " + c["mode"])}</name>
		<copyright>{escape(c["attribution"])}</copyright>
		<zoom-levels z="{c["zmin"]}-{c["zmax"]}">
{entetes}{serveurs}		</zoom-levels>
	</source>
'''
    ecrire(sortie, s + "\n</aqx>\n")


def ecrire(sortie, texte):
    f = RACINE / sortie
    f.parent.mkdir(exist_ok=True)
    f.write_text(texte, encoding="utf-8", newline="\n")
    print(sortie)


for nom, titre in (("Basic", "SmartMap"), ("Strava", "SmartMap Strava")):
    cartes = lire(f"{nom}LocusMap.xml")
    cartograph(cartes, f"cartograph/{nom}MapCartograph.onlinemap")
    orux(cartes, f"orux/{nom}MapOrux.xml")
    alpinequest(cartes, titre, f"alpinequest/{nom}MapAlpineQuest.AQX")
