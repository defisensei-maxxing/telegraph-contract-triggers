"""Rough positions of the cities people most often name, and the fixed-sum compensation UK and EU law give for a late flight."""
import math, re

UK, EU, OTHER = "UK", "EU", ""
# city: (law of the place, latitude, longitude, other names). EU rules also cover Iceland, Norway and Switzerland.
CITY = {
 "London": (UK, 51.5, -0.3, "heathrow|gatwick|stansted|luton|LHR|LGW|STN"), "Manchester": (UK, 53.4, -2.3, "MAN"), "Birmingham": (UK, 52.5, -1.7, "BHX"), "Edinburgh": (UK, 56.0, -3.4, "EDI"),
 "Glasgow": (UK, 55.9, -4.4, "GLA"), "Bristol": (UK, 51.4, -2.7, "BRS"), "Belfast": (UK, 54.7, -6.2, "BFS"), "Leeds": (UK, 53.9, -1.7, "LBA"), "Liverpool": (UK, 53.3, -2.8, "LPL"), "Newcastle": (UK, 55.0, -1.7, "NCL"),
 "Paris": (EU, 49.0, 2.5, "CDG|orly"), "Nice": (EU, 43.7, 7.2, "NCE"), "Lyon": (EU, 45.7, 5.1, "LYS"), "Amsterdam": (EU, 52.3, 4.8, "AMS|schiphol"), "Brussels": (EU, 50.9, 4.5, "BRU"),
 "Frankfurt": (EU, 50.0, 8.6, "FRA"), "Munich": (EU, 48.4, 11.8, "MUC"), "Berlin": (EU, 52.4, 13.5, "BER"), "Hamburg": (EU, 53.6, 10.0, "HAM"), "Vienna": (EU, 48.1, 16.6, "VIE"), "Zurich": (EU, 47.5, 8.5, "ZRH"), "Geneva": (EU, 46.2, 6.1, "GVA"),
 "Madrid": (EU, 40.5, -3.6, "MAD"), "Barcelona": (EU, 41.3, 2.1, "BCN"), "Malaga": (EU, 36.7, -4.5, "AGP|málaga"), "Alicante": (EU, 38.3, -0.6, "ALC"), "Palma": (EU, 39.6, 2.7, "PMI|mallorca|majorca"), "Tenerife": (EU, 28.0, -16.6, "TFS"),
 "Lisbon": (EU, 38.8, -9.1, "LIS"), "Porto": (EU, 41.2, -8.7, "OPO"), "Faro": (EU, 37.0, -8.0, "FAO"), "Rome": (EU, 41.8, 12.3, "FCO"), "Milan": (EU, 45.6, 8.7, "MXP"), "Venice": (EU, 45.5, 12.4, "VCE"), "Athens": (EU, 37.9, 23.9, "ATH"),
 "Dublin": (EU, 53.4, -6.3, "DUB"), "Copenhagen": (EU, 55.6, 12.7, "CPH"), "Stockholm": (EU, 59.7, 17.9, "ARN"), "Oslo": (EU, 60.2, 11.1, "OSL"), "Helsinki": (EU, 60.3, 25.0, "HEL"), "Reykjavik": (EU, 64.0, -22.6, "KEF"),
 "Warsaw": (EU, 52.2, 21.0, "WAW"), "Krakow": (EU, 50.1, 19.8, "KRK"), "Prague": (EU, 50.1, 14.3, "PRG"), "Budapest": (EU, 47.4, 19.3, "BUD"), "Bucharest": (EU, 44.6, 26.1, "OTP"), "Sofia": (EU, 42.7, 23.4, "SOF"), "Malta": (EU, 35.9, 14.5, "MLA"),
 "Istanbul": (OTHER, 41.3, 28.7, "IST"), "Dubai": (OTHER, 25.3, 55.4, "DXB"), "Doha": (OTHER, 25.3, 51.6, "DOH"), "Delhi": (OTHER, 28.6, 77.1, "DEL"), "Mumbai": (OTHER, 19.1, 72.9, "BOM"), "Lagos": (OTHER, 6.6, 3.3, "LOS"), "Marrakech": (OTHER, 31.6, -8.0, "RAK"),
 "Cairo": (OTHER, 30.1, 31.4, "CAI"), "Johannesburg": (OTHER, -26.1, 28.2, "JNB"), "Singapore": (OTHER, 1.4, 104.0, "SIN"), "Bangkok": (OTHER, 13.7, 100.7, "BKK"), "Hong Kong": (OTHER, 22.3, 113.9, "HKG"), "Tokyo": (OTHER, 35.6, 140.0, "NRT|HND"),
 "Sydney": (OTHER, -33.9, 151.2, "SYD"), "Melbourne": (OTHER, -37.7, 144.8, "MEL"), "New York": (OTHER, 40.6, -73.8, "JFK|EWR"), "Boston": (OTHER, 42.4, -71.0, "BOS"), "Chicago": (OTHER, 42.0, -87.9, "ORD"), "Miami": (OTHER, 25.8, -80.3, "MIA"),
 "Bogota": (OTHER, 4.7, -74.1, "BOG|bogotá"), "Mexico City": (OTHER, 19.4, -99.1, "MEX"), "Sao Paulo": (OTHER, -23.4, -46.5, "GRU|são paulo"), "Buenos Aires": (OTHER, -34.8, -58.5, "EZE"), "Lima": (OTHER, -12.0, -77.1, "LIM"),
 "Washington": (OTHER, 38.9, -77.5, "IAD"), "Atlanta": (OTHER, 33.6, -84.4, "ATL"), "Montreal": (OTHER, 45.5, -73.7, "YUL|montréal"), "Vancouver": (OTHER, 49.2, -123.2, "YVR"), "Nairobi": (OTHER, -1.3, 36.9, "NBO"), "Accra": (OTHER, 5.6, -0.2, "ACC"), "Cape Town": (OTHER, -34.0, 18.6, "CPT"),
 "Tel Aviv": (OTHER, 32.0, 34.9, "TLV"), "Abu Dhabi": (OTHER, 24.4, 54.7, "AUH"), "Beijing": (OTHER, 40.1, 116.6, "PEK"), "Shanghai": (OTHER, 31.1, 121.8, "PVG"), "Seoul": (OTHER, 37.5, 126.5, "ICN"), "Kuala Lumpur": (OTHER, 2.7, 101.7, "KUL"), "Tunis": (OTHER, 36.9, 10.2, "TUN"), "Belgrade": (OTHER, 44.8, 20.3, "BEG"),
 "Seville": (EU, 37.4, -5.9, "SVQ"), "Valencia": (EU, 39.5, -0.5, "VLC"), "Ibiza": (EU, 38.9, 1.4, "IBZ"), "Naples": (EU, 40.9, 14.3, "NAP"), "Marseille": (EU, 43.4, 5.2, "MRS"), "Toulouse": (EU, 43.6, 1.4, "TLS"), "Cologne": (EU, 50.9, 7.1, "CGN"), "Dusseldorf": (EU, 51.3, 6.8, "DUS|düsseldorf"), "Stuttgart": (EU, 48.7, 9.2, "STR"),
 "Riga": (EU, 56.9, 24.0, "RIX"), "Vilnius": (EU, 54.6, 25.3, "VNO"), "Tallinn": (EU, 59.4, 24.8, "TLL"), "Zagreb": (EU, 45.7, 16.1, "ZAG"), "Split": (EU, 43.5, 16.3, "SPU"), "Heraklion": (EU, 35.3, 25.2, "HER|crete"), "Rhodes": (EU, 36.4, 28.1, "RHO"), "Larnaca": (EU, 34.9, 33.6, "LCA|cyprus"), "Gothenburg": (EU, 57.7, 12.3, "GOT"), "Cork": (EU, 51.8, -8.5, "ORK"),
 "Los Angeles": (OTHER, 33.9, -118.4, "LAX"), "San Francisco": (OTHER, 37.6, -122.4, "SFO"), "Toronto": (OTHER, 43.7, -79.6, "YYZ"), "Orlando": (OTHER, 28.4, -81.3, "MCO"),
}
CAA = "https://www.caa.co.uk/passengers-and-public/resolving-travel-problems/delays-and-cancellations/delays/"
EUR = "https://europa.eu/youreurope/citizens/travel/passenger-rights/air/index_en.htm"

def find(s):
    """The city named in a piece of text. A name such as 'Nice' or 'MAN' must be written with its capitals."""
    for c, row in CITY.items():
        codes, words = [w for w in row[3].split("|") if w.isupper()], [w for w in row[3].split("|") if not w.isupper()]
        if re.search(rf"\b(?:{'|'.join([c] + codes)})\b", s) or words and re.search(rf"(?i)\b(?:{'|'.join(words)})\b", s): return c
    return None

def km(a, b):
    (_, p, q, _), (_, r, s, _) = CITY[a], CITY[b]; p, q, r, s = map(math.radians, (p, q, r, s))
    return 12742 * math.asin(math.sqrt(math.sin((r - p) / 2) ** 2 + math.cos(p) * math.cos(r) * math.sin((s - q) / 2) ** 2))

def route(t):
    for m in re.finditer(r"([A-Z]\w+(?: [A-Z]\w+)?)(?: \([A-Z]{3}\))?\s*(?:to|-|–|→)\s*([A-Z]\w+(?: [A-Z]\w+)?)", t):
        a, b = find(m.group(1)), find(m.group(2))
        if a and b and a != b: return a, b
    return None

def late_flight(t, hours, cancelled=False):
    """(answer, sources, missing, amount) for a flight that arrived so many hours late, or None when neither UK nor EU rules can apply."""
    r = route(t)
    if not r: return None
    a, b = r; la, lb = CITY[a][0], CITY[b][0]; d = km(a, b); law = la or lb
    if not law: return None
    miss = [] if la else [f"the airline: a flight into the {'UK' if lb == UK else 'EU'} is covered only on a UK or EU airline"]
    name, src = ("UK", [CAA]) if law == UK else ("EU", [EUR])
    if not la and re.search(r"(?i)\b(?:delta|united|american(?: airlines)?|jetblue|emirates|qatar|etihad|qantas|singapore airlines|air canada|air india|turkish|cathay)\b", t): return f"No fixed compensation is due. A flight into the {'UK' if lb == UK else 'EU'} is covered only when a UK or EU airline operates it, and the airline named here is neither. If a UK or EU partner operated the flight, it is covered.", src, ["which airline operated the flight"], None
    if not cancelled and hours < 3: return f"No fixed compensation is due. {name} rules start at 3 hours late on arrival, and this was {hours:g}.", src, [], None
    if abs(d - 1500) < 60 or abs(d - 3500) < 90: return None  # too close to a limit for city positions this rough
    long = d > 3500 and not (la == lb == EU)
    if d < 1500: gbp, eur = 220, 250
    elif not long: gbp, eur = 350, 400
    elif hours > 4 or hours == 4 and law == EU: gbp, eur = 520, 600
    else: gbp, eur = 260, 300
    cash = f"GBP {gbp}" if law == UK else f"EUR {eur}"
    if cancelled:
        a1 = "" if la else "If the airline is a UK or EU one: "
        return a1 + f"{'you' if a1 else 'You'} choose between a full refund and another flight, and the airline must provide meals, and a hotel if you wait overnight. With less than 14 days' notice it also owes {cash} per passenger, unless it proves extraordinary circumstances or got you there close to the original times. {a} to {b} is about {round(d, -1):,.0f} km, under {name} rules.", src, miss + ["the reason for the cancellation", "how late the replacement flight was, if you took one"], cash
    ans = f"{'Yes' if la else 'Yes, if the airline is a UK or EU one'}: {cash} per passenger, unless the airline proves extraordinary circumstances such as severe weather or air traffic control limits. {a} to {b} is about {round(d, -1):,.0f} km and {hours:g} hours late on arrival is past the 3-hour limit in {name} rules. The ticket price and fare type do not matter. Claim from the airline first."
    return ans, src, miss + ["the reason for the delay"], cash
