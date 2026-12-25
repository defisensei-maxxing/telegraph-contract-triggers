"""Writes miner/incident.json: the map, the dated facts and the figures behind the what-if model.

Run: python3 tools/build_incident.py ne_50m_admin_1_states_provinces.geojson
The outlines are Natural Earth (public domain). Every fact below was read on the page it links to on 25 December 2026.
"""
import json, math, os, sys

W = "https://www.woolworthsgroup.com.au/au/en/our-newsroom/media-releases/latest-news/2026/"
A = "https://announcements.asx.com.au/asxpdf/"
S = {
    "w04": ("Woolworths Group, ASX notice", A + "20261204/pdf/077gx3xp5414tp.pdf"),
    "w08": ("Woolworths Group, ASX notice", A + "20261208/pdf/077ly3k78h6261.pdf"),
    "edv": ("Endeavour Group, ASX notice", A + "20261210/pdf/077phyf9nbjsc8.pdf"),
    "w14a": ("Woolworths Group, ASX notice", A + "20261214/pdf/077t1md67r9rgq.pdf"),
    "w14": ("Woolworths Group update", W + "14-december-update-on-woolworths-services-australia.html"),
    "ing": ("Inghams, ASX notice", A + "20261215/pdf/077vcyp89z1rc9.pdf"),
    "w16a": ("Woolworths Group, ASX notice", A + "20261216/pdf/077xnpz4glsbv1.pdf"),
    "w16": ("Woolworths Group update", W + "16-december-update-on-woolworths-services-australia.html"),
    "w17": ("Woolworths Group update", W + "17-December-Update-on-Woolworths-Services-Australia.html"),
    "w18": ("Woolworths Group update", W + "18-December-Update-on-Woolworths-Services-Australia.html"),
    "w20": ("Woolworths Group update", W + "20-december-update-on-woolworths-services-australia.html"),
    "w21": ("Woolworths Group update", W + "21-december-update-on-woolworths-australia.html"),
    "odt": ("Otago Daily Times", "https://www.odt.co.nz/business/woolworths-distribution-system-now-running-still-no-online-shopping-i8dc3e0a"),
    "w23": ("Woolworths Group update", W + "woolworths-offers-5x-everyday-rewards-points.html"),
    "ap": ("Australia Post notice", "https://auspost.com.au/disruptions-and-updates/domestic-service-updates/cyber-security-incident"),
    "nab": ("NAB notice", "https://www.nab.com.au/news/nab-updates/service-disruption-update"),
    "bun": ("Bunnings, ASX release", A + "20261214/pdf/077tgskq4ffnhr.pdf"),
    "bb": ("Baby Bunting notice", "https://investors.babybunting.com.au/cyber-security"),
    "ha": ("ABC News", "https://www.abc.net.au/news/2026-12-20/australias-home-affairs-hit-by-cyber-attack-on-online-services/107521296"),
    "ikea": ("IKEA Australia notice", "https://www.ikea.com/au/en/newsroom/corporate-news/yotpo-data-security-incident-and-ikea-australia-pub7c4d0a10/"),
    "f26": ("Woolworths Group full-year results, 26 August 2026, Appendix Six", A + "20260826/pdf/07373jqxb0dm0p.pdf"),
    "q1": ("Woolworths Group first-quarter sales, 28 October 2026", "https://www.woolworthsgroup.com.au/content/dam/wwg/investors/reports/f27/3142745.pdf"),
}
# What Woolworths said about its shelves, state by state. 2 = named among the largest gaps, 1 = gaps, 0 = supply maintained.
SHELVES = {
    14: ("w14", {"QLD": 2, "SA": 2, "NSW": 1, "VIC": 1}),
    16: ("w16", {"QLD": 2, "SA": 2, "NSW": 2, "VIC": 2, "ACT": 1, "WA": 0, "TAS": 0, "NT": 0}),
    17: ("w17", {"QLD": 2, "SA": 2, "NSW": 2, "VIC": 2, "NT": 1, "WA": 0, "TAS": 0, "ACT": 0}),
    18: ("w18", {"QLD": 2, "SA": 2, "NSW": 2, "VIC": 2, "NT": 1, "WA": 0, "TAS": 0, "ACT": 0}),
    20: ("w20", {"QLD": 1, "SA": 1, "NSW": 1, "VIC": 1, "ACT": 1, "NT": 1, "WA": 0, "TAS": 0}),
}
EVENTS = [  # day in December 2026, part of the Woolworths case, who, what, exact words or None, source
    (4, 1, "Woolworths Group", "Attackers got into a customer database holding about 14 million records. How many people are affected was still being worked out. Stores and online shopping stayed open.", "unauthorised access by cyber criminals", "w04"),
    (8, 1, "Woolworths Group", "It isolated more systems and shut online shopping and Everyday Rewards in Australia and New Zealand. Stores stayed open.", None, "w08"),
    (8, 0, "Australia Post", "It began telling customers and staff that some of their data had been accessed. Deliveries were not affected.", "there is no impact to Australia Post's operations, products or services", "ap"),
    (9, 0, "NAB", "Internet and app banking were disrupted from about 4:45 pm by a flood of traffic, then restored.", "This is not a cyber hack to steal data or information.", "nab"),
    (10, 1, "Endeavour Group", "The owner of BWS and Dan Murphy's said some of its systems were hit through Woolworths. Its stores kept trading.", "some of its systems are impacted as a result of the Woolworths Group Limited (ASX: WOW) cyber security incident", "edv"),
    (14, 1, "Woolworths Group", "It put the sales impact from 8 to 13 December at about AUD 180 million, of which about AUD 140 million was Australian food.", "Group sales to 13 December have been negatively impacted by approximately $180 million", "w14a"),
    (14, 1, "Shoppers", "The largest gaps on shelves were in South East Queensland and Adelaide. Some fresh food was short in Sydney and Melbourne.", None, "w14"),
    (14, 0, "Bunnings", "It reported more access to customer details, linked to an incident it reported on 10 December. Shops and website kept running.", "There has been no disruption to Bunnings services", "bun"),
    (15, 1, "Inghams", "The poultry supplier estimated a hit of AUD 10 million to 20 million to half-year earnings (EBIT) and withdrew its full-year guidance.", "between $10 million and $20 million for the 1H27 period ending 26 December 2026.", "ing"),
    (16, 1, "Online shoppers", "Woolworths said online shopping would stay shut until the new year, then return in stages.", "our online services will not be restored until the new year", "w16a"),
    (16, 0, "Baby Bunting", "It said some customers' order details were taken from Bazaarvoice, a firm that handles its product reviews. Its shops were not affected.", "Our stores and website are operating as normal", "bb"),
    (17, 1, "Milk, egg and poultry producers", "Some began sending stock straight to shops. Woolworths had called over 1,500 suppliers in two days.", "truck their stock direct to our stores and bypass our distribution centres", "w17"),
    (18, 1, "Cheese producers", "Woolworths added cheese to the foods going straight to shops. WA, Tasmania and the ACT kept their supply.", None, "w18"),
    (20, 1, "Shoppers", "Six states and territories still had gaps. WA and Tasmania kept their supply.", "We are continuing to see stability in supply.", "w20"),
    (20, 0, "Home Affairs", "The department took some online forms and portals offline after a cyber incident.", None, "ha"),
    (21, 1, "Distribution centres", "Core systems began to come back at several centres over the weekend. Daily deliveries rose.", None, "w21"),
    (21, 0, "IKEA Australia", "It said data from people who reviewed a product in 2024 or earlier was taken from Yotpo, its reviews firm.", "IKEA systems were not affected.", "ikea"),
    (22, 1, "New Zealand stores", "The New Zealand distribution system was reported to be running again. Online shopping was still shut.", None, "odt"),
    (23, 1, "Woolworths Group", "Stock was improving and all stores were open. Online shopping stayed shut until the new year.", "stock flow across the network is continuing to improve", "w23"),
]
# shown at the city of the head office: (name, city, first day, part of the Woolworths case)
PLACES = [("Woolworths Group", "Sydney", 4, 1), ("Endeavour Group", "Sydney", 10, 1), ("Inghams", "Sydney", 15, 1), ("IKEA Australia", "Sydney", 21, 0), ("Home Affairs", "Canberra", 20, 0),
          ("Australia Post", "Melbourne", 8, 0), ("NAB", "Melbourne", 9, 0), ("Bunnings", "Melbourne", 14, 0), ("Baby Bunting", "Melbourne", 16, 0)]
CITY = {"Sydney": (151.21, -33.87), "Melbourne": (144.96, -37.81), "Canberra": (149.13, -35.28), "Brisbane": (153.03, -27.47), "Adelaide": (138.60, -34.93), "Perth": (115.86, -31.95), "Darwin": (130.84, -12.46), "Hobart": (147.33, -42.88)}
STATES = {"Western Australia": "WA", "Northern Territory": "NT", "South Australia": "SA", "Queensland": "QLD", "Tasmania": "TAS", "Victoria": "VIC", "New South Wales": "NSW", "Australian Capital Territory": "ACT"}
LABEL = {"WA": (121.5, -26), "NT": (133.5, -19.5), "SA": (135, -29.3), "QLD": (144.3, -23), "TAS": (146.6, -42.1), "VIC": (143.6, -36.9), "NSW": (146.5, -32.3), "ACT": (149.05, -35.5)}
MODEL = {
    "regions": [{"id": "NSW", "name": "NSW and ACT", "states": ["NSW", "ACT"], "stores": 360}, {"id": "VIC", "name": "Victoria", "states": ["VIC"], "stores": 279}, {"id": "QLD", "name": "Queensland", "states": ["QLD"], "stores": 265},
                {"id": "WA", "name": "Western Australia", "states": ["WA"], "stores": 115}, {"id": "SA", "name": "SA and NT", "states": ["SA", "NT"], "stores": 80}, {"id": "TAS", "name": "Tasmania", "states": ["TAS"], "stores": 31}],
    "stores": 1130, "food_sales_quarter_aud": 14841e6, "quarter_days": 98, "reported_food_loss_aud": 140e6, "reported_days": 6,
    "sources": ["f26", "q1", "w14a"],
}

def lcc(lon, lat, l0=134, p1=-18, p2=-36, p0=-27):
    r = math.radians; t = lambda p: math.tan(math.pi / 4 + r(p) / 2)
    n = math.log(math.cos(r(p1)) / math.cos(r(p2))) / math.log(t(p2) / t(p1)); f = math.cos(r(p1)) * t(p1) ** n / n
    rho = lambda p: f / t(p) ** n; th = n * r(lon - l0)
    return rho(lat) * math.sin(th), -(rho(p0) - rho(lat) * math.cos(th))

def main(src):
    raw = {}
    for f in json.load(open(src))["features"]:
        c = STATES.get(f["properties"]["name"])
        if f["properties"].get("admin") != "Australia" or not c: continue
        g = f["geometry"]; polys = [g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]
        raw[c] = [[lcc(*p[:2]) for p in poly[0]] for poly in polys if len(poly[0]) > 7 and min(p[1] for p in poly[0]) > -45 and max(p[0] for p in poly[0]) < 155]
    pts = [p for rings in raw.values() for ring in rings for p in ring]
    x0, x1, y0, y1 = min(p[0] for p in pts), max(p[0] for p in pts), min(p[1] for p in pts), max(p[1] for p in pts); k = 760 / (x1 - x0)
    at = lambda p: [round((p[0] - x0) * k + 10, 1), round((p[1] - y0) * k + 10, 1)]
    path = lambda rings: "".join("M" + "L".join(f"{x:g} {y:g}" for x, y in map(at, ring[:-1])) + "Z" for ring in rings)
    out = {
        "about": "The December 2026 Woolworths Group cyber incident, day by day, from public statements. Read on 2026-12-25.",
        "view": [780, round((y1 - y0) * k + 20)], "states": {c: {"name": n, "path": path(raw[c]), "label": at(lcc(*LABEL[c]))} for n, c in STATES.items()},
        "cities": {c: at(lcc(*p)) for c, p in CITY.items()}, "places": [dict(zip(("name", "city", "day", "case"), p)) for p in PLACES],
        "shelves": [{"day": d, "source": s, "states": v} for d, (s, v) in sorted(SHELVES.items())],
        "events": [dict(zip(("day", "case", "who", "what", "quote", "source"), e)) for e in EVENTS],
        "sources": {k: {"name": n, "url": u} for k, (n, u) in S.items()}, "model": MODEL,
        "map_credit": "Outlines: Natural Earth, public domain.",
    }
    assert sum(r["stores"] for r in MODEL["regions"]) == MODEL["stores"] and all(e[5] in S for e in EVENTS)
    p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "miner", "incident.json")
    with open(p, "w") as f: json.dump(out, f, ensure_ascii=False, separators=(",", ":"))
    print(os.path.getsize(p), out["view"], out["cities"])

if __name__ == "__main__": main(sys.argv[1])
