"""Delivery times the carriers publish, each read from the page on the date given. Days are the carrier's own words.

(names, route words or "", least, most, unit, promise, page, read). The first row whose route fits is used.
"""
USPS, RM, CP = "https://www.usps.com/ship/mail-shipping-services.htm", "https://www.royalmail.com/sending/uk", "https://www.canadapost-postescanada.ca/cpc/en/support/articles/parcel-services-us-international/delivery-standards.page"
RMI, UPS, AP = "https://www.royalmail.com/sending/international", "https://www.ups.com/us/en/support/shipping-support/shipping-services/domestic", "https://auspost.com.au/personal/sending/delivery-speeds-and-coverage"
DHL, INS = "https://www.dhl.com/us-en/home/ecommerce/shipping-services/international-shipping-services.html", "https://insight.com/en_US/content-and-resources/knowledge-base/myinsight-faqs/shipping-information/what-are-the-standard-delivery-times-for-fedex-and-ups-expanded-help-topic.html"
EUROPE10 = r"ireland|dublin|france|paris|germany|berlin|munich|frankfurt|spain|madrid|barcelona|netherlands|amsterdam|switzerland|zurich|geneva|belgium|brussels|sweden|stockholm|austria|vienna|luxembourg"
EUROPE = EUROPE10 + r"|europe|eu\b|italy|rome|milan|portugal|lisbon|poland|warsaw|denmark|copenhagen|norway|oslo|finland|helsinki|greece|athens|czech\w*|prague|hungary|budapest|romania"
E, G, A = "estimate", "guarantee", "aim"
SERVICES = [
 ("USPS Priority Mail Express", r"priority mail express|usps express", "", 1, 3, "day", G, USPS, "2026-12-23"),
 ("USPS Priority Mail", r"priority mail(?! express)", "", 2, 3, "day", E, USPS, "2026-12-23"),
 ("USPS Ground Advantage", r"ground advantage|usps ground", "", 2, 5, "day", E, USPS, "2026-12-23"),
 ("USPS First-Class Mail", r"first[- ]class mail|usps first[- ]class", "", 1, 5, "day", E, USPS, "2026-12-23"),
 ("USPS Media Mail", r"media mail", "", 2, 8, "day", E, USPS, "2026-12-23"),
 ("UPS Next Day Air", r"ups (?:next|overnight|1)[- ]?day(?: air)?\w*|next day air", "", 1, 1, "business day", G, UPS, "2026-12-23"),
 ("UPS 2nd Day Air", r"(?:ups )?(?:2nd|second) day air|ups 2[- ]?day", "", 2, 2, "business day", E, UPS, "2026-12-23"),
 ("UPS 3 Day Select", r"(?:ups )?3[- ]day select|ups 3[- ]?day", "", 3, 3, "business day", E, UPS, "2026-12-23"),
 ("UPS Ground", r"ups ground|ups standard ground|ups\b(?=[^.]{0,20}\bground)", "", 1, 5, "business day", E, UPS, "2026-12-23"),
 ("FedEx Ground", r"fedex ground|fedex\b(?=[^.]{0,20}\bground)", "", 1, 5, "business day", E, INS, "2026-12-23"),
 ("FedEx 2Day", r"fedex 2[- ]?day", "", 2, 2, "business day", E, INS, "2026-12-23"),
 ("Royal Mail Special Delivery Guaranteed", r"special delivery(?: guaranteed)?", "", 1, 1, "working day", G, RM, "2026-12-23"),
 ("Royal Mail Tracked 24", r"tracked 24", "", 1, 1, "working day", A, RM, "2026-12-23"),
 ("Royal Mail Tracked 48", r"tracked 48", "", 2, 3, "working day", A, RM, "2026-12-23"),
 ("Royal Mail 1st Class", r"(?:royal mail|uk|signed for)\W+(?:signed for )?(?:1st|first)[- ]class|1st class", "", 1, 1, "working day", A, RM, "2026-12-23"),
 ("Royal Mail 2nd Class", r"(?:royal mail|uk|signed for)\W+(?:signed for )?(?:2nd|second)[- ]class|2nd class", "", 3, 3, "working day", A, RM, "2026-12-23"),
 ("Royal Mail International Tracked", r"(?:royal mail )?international tracked(?: (?:&|and) signed)?", EUROPE10, 3, 4, "working day", A, RMI, "2026-12-22"),
 ("Royal Mail International Tracked", r"(?:royal mail )?international tracked(?: (?:&|and) signed)?", EUROPE, 3, 5, "working day", A, RMI, "2026-12-22"),
 ("Royal Mail International Tracked", r"(?:royal mail )?international tracked(?: (?:&|and) signed)?", "", 5, 7, "working day", A, RMI, "2026-12-22"),
 ("Royal Mail International Standard", r"(?:royal mail )?(?<!parcel )international standard", EUROPE, 3, 5, "working day", A, RMI, "2026-12-22"),
 ("Royal Mail International Standard", r"(?:royal mail )?(?<!parcel )international standard", "", 6, 7, "working day", A, RMI, "2026-12-22"),
 ("Australia Post Express Post", r"express post", "SAME", 1, 2, "business day", E, AP, "2026-12-23"),
 ("Australia Post Express Post", r"express post", "", 1, 3, "business day", E, AP, "2026-12-23"),
 ("Australia Post Parcel Post", r"parcel post|(?:auspost|australia post)(?: standard| regular)?", "SAME", 2, 4, "business day", E, AP, "2026-12-23"),
 ("Australia Post Parcel Post", r"parcel post|(?:auspost|australia post)(?: standard| regular)?", "", 3, 6, "business day", E, AP, "2026-12-23"),
 ("Canada Post Xpresspost to the US", r"xpresspost", r"united states|u\.?s\.?a?\b|new york|chicago|los angeles|seattle|boston|miami", 2, 3, "business day", E, CP, "2026-12-23"),
 ("Canada Post Xpresspost International", r"xpresspost", EUROPE + r"|london|united kingdom|uk\b|australia|sydney|melbourne|japan|tokyo", 4, 7, "business day", E, CP, "2026-12-23"),
 ("Canada Post Xpresspost International", r"xpresspost(?: international)", "", 4, 7, "business day", E, CP, "2026-12-23"),
 ("Canada Post Expedited Parcel to the US", r"expedited parcel", r"united states|u\.?s\.?a?\b|new york|chicago|los angeles|seattle|boston|miami", 4, 7, "business day", E, CP, "2026-12-23"),
 ("Canada Post Tracked Packet to the US", r"tracked packet", r"united states|u\.?s\.?a?\b|new york|chicago|los angeles|seattle|boston|miami", 4, 7, "business day", E, CP, "2026-12-23"),
 ("Canada Post Tracked Packet International", r"tracked packet", "", 6, 10, "business day", E, CP, "2026-12-23"),
 ("DHL Parcel International Direct", r"dhl (?:ecommerce )?parcel international direct|parcel international direct", "", 3, 10, "business day", E, DHL, "2026-12-23"),
 ("DHL Parcel International Expedited", r"parcel international expedited", "", 1, 7, "day", E, DHL, "2026-12-23"),
 ("DHL Parcel International Standard", r"parcel international standard", EUROPE + r"|canada|toronto|vancouver|montreal", 4, 8, "business day", E, DHL, "2026-12-23"),
 ("DHL Parcel International Standard", r"parcel international standard", "", 8, 14, "business day", E, DHL, "2026-12-23"),
 ("DHL Packet International", r"dhl packet international", "", 4, 8, "business day", E, DHL, "2026-12-23"),
]
STATE = {"NSW": r"nsw|new south wales|sydney|newcastle|wollongong|2\d{3}", "VIC": r"vic|victoria|melbourne|geelong|ballarat|bendigo|3\d{3}", "QLD": r"qld|queensland|brisbane|gold coast|cairns|townsville|4\d{3}",
         "SA": r"south australia|adelaide|5\d{3}", "WA": r"western australia|perth|6\d{3}", "TAS": r"tas|tasmania|hobart|launceston|7\d{3}", "ACT": r"act|canberra", "NT": r"northern territory|darwin"}
