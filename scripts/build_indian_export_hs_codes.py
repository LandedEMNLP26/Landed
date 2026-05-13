#!/usr/bin/env python3
"""Merge data/hs_codes chapter JSONs with export-focused HS4 supplement → data/indian_export_hs_codes.json."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
HS_DIR = ROOT / "data" / "hs_codes"
OUT_PATH = ROOT / "data" / "indian_export_hs_codes.json"


def _section_for_chapter(chapter: str) -> tuple[str, str]:
    try:
        n = int(chapter)
    except ValueError:
        return ("XX", "Other")
    if 1 <= n <= 5:
        return ("I", "Live animals; animal products")
    if 6 <= n <= 14:
        return ("II", "Vegetable products")
    if n == 15:
        return ("III", "Animal, vegetable or microbial fats and oils")
    if 16 <= n <= 24:
        return ("IV", "Prepared foodstuffs; beverages; tobacco")
    if 25 <= n <= 27:
        return ("V", "Mineral products")
    if 28 <= n <= 38:
        return ("VI", "Chemical or allied industries")
    if 39 <= n <= 40:
        return ("VII", "Plastics and rubber")
    if 41 <= n <= 43:
        return ("VIII", "Raw hides, skins, leather, furskins")
    if 44 <= n <= 46:
        return ("IX", "Wood, cork, straw, basketware")
    if 47 <= n <= 49:
        return ("X", "Pulp of wood, paper, paperboard")
    if 50 <= n <= 63:
        return ("XI", "Textiles and textile articles")
    if 64 <= n <= 67:
        return ("XII", "Footwear, headgear, umbrellas, feathers")
    if 68 <= n <= 70:
        return ("XIII", "Stone, plaster, cement, ceramics, glass")
    if n == 71:
        return ("XIV", "Natural or cultured pearls; precious metals; jewelry")
    if 72 <= n <= 83:
        return ("XV", "Base metals and articles thereof")
    if 84 <= n <= 85:
        return ("XVI", "Machinery and electrical equipment")
    if 86 <= n <= 89:
        return ("XVII", "Vehicles, aircraft, vessels")
    if 90 <= n <= 92:
        return ("XVIII", "Optical, photographic, medical, clocks, musical instruments")
    if n == 93:
        return ("XIX", "Arms and ammunition")
    if 94 <= n <= 96:
        return ("XX", "Miscellaneous manufactured articles")
    if n == 97:
        return ("XXI", "Works of art, collectors' pieces and antiques")
    return ("XX", "Other")


def _norm_hs4(code: str | None) -> str:
    if not code:
        return ""
    d = "".join(c for c in str(code) if c.isdigit())
    if len(d) < 4:
        return d.zfill(4) if d else ""
    return d[:4]


def _load_chapter_headings() -> dict[str, dict[str, Any]]:
    """hs4 → {description, chapter, indian_examples[]} (deduped)."""
    by_hs4: dict[str, dict[str, Any]] = {}
    if not HS_DIR.exists():
        return by_hs4
    for path in sorted(HS_DIR.glob("*.json")):
        doc = json.loads(path.read_text(encoding="utf-8"))
        chapter = str(doc.get("chapter", "") or "")
        for heading in doc.get("headings", []):
            desc = str(heading.get("description", "") or "").strip()
            examples: list[str] = []
            for sub in heading.get("subheadings", []):
                for ex in sub.get("common_indian_products") or []:
                    s = str(ex).strip()
                    if s:
                        examples.append(s)
            h4 = _norm_hs4(str(heading.get("hs_code", "") or ""))
            if not h4:
                continue
            if h4 not in by_hs4:
                by_hs4[h4] = {
                    "hs4": h4,
                    "description": desc,
                    "chapter": chapter,
                    "indian_examples": [],
                }
            if desc and not by_hs4[h4]["description"]:
                by_hs4[h4]["description"] = desc
            seen = set(by_hs4[h4]["indian_examples"])
            for e in examples:
                if e not in seen:
                    seen.add(e)
                    by_hs4[h4]["indian_examples"].append(e)
            by_hs4[h4]["indian_examples"] = by_hs4[h4]["indian_examples"][:12]
    return by_hs4


def _supplement_rows() -> list[dict[str, Any]]:
    """Export-relevant HS4 rows (not fully covered by bundled chapter JSONs)."""
    rows: list[tuple[str, str, str, list[str]]] = [
        ("0713", "07", "Dried leguminous vegetables, shelled", ["Export pack toor dal", "Organic chana dal bulk", "Urad dal premium"]),
        ("0801", "08", "Coconuts, Brazil nuts and cashew nuts", ["Raw cashew kernels W320", "Konkan dried coconut chips"]),
        ("0803", "08", "Bananas, including plantains", ["Red banana chips retail", "Nendran banana powder"]),
        ("0804", "08", "Dates, figs, pineapples, avocados, guavas, mangoes", ["Alphonso mango pulp tin", "Ratnagiri mango slices dried"]),
        ("0805", "08", "Citrus fruit", ["Nagpur orange gift box", "Kinnow segments IQF"]),
        ("0806", "08", "Grapes", ["Nashik table grapes carton", "Raisins seedless export"]),
        ("0901", "09", "Coffee", ["Coorg arabica roasted beans", "Chikmagalur instant coffee spray dried"]),
        ("1006", "10", "Rice", ["Basmati 1121 long grain", "Sona masoori parboiled bulk"]),
        ("1101", "11", "Wheat or meslin flour", ["Chakki atta 10kg", "Multigrain flour blend D2C"]),
        ("1106", "11", "Flour, meal and powder", ["Ragi flour millet pack", "Bajra flour stone ground"]),
        ("1511", "15", "Palm oil", ["Edible palmolein 15L tin", "Palm stearin industrial drum"]),
        ("1517", "15", "Margarine; edible mixtures of animal or vegetable fats", ["Vegan butter spread tub", "Bakery shortening block"]),
        ("1701", "17", "Cane or beet sugar", ["Khandsari raw sugar jar", "Jaggery cube cluster export"]),
        ("1704", "17", "Sugar confectionery", ["Mumbai chocolate-coated jaggery bites", "Aam papad candy strips"]),
        ("1806", "18", "Chocolate and other food preparations containing cocoa", ["Bean-to-bar dark 70% bar", "Masala chocolate gift box"]),
        ("1901", "19", "Malt extract; food preparations of flour", ["Protein cereal mix pouch", "Instant porridge cup"]),
        ("1902", "19", "Pasta", ["Whole wheat penne retail", "Gluten-free millet fusilli"]),
        ("1904", "19", "Prepared foods obtained by swelling or roasting cereals", ["Roasted makhana mix", "Masala puffed rice chivda"]),
        ("1905", "19", "Bread, pastry, cakes, biscuits", ["Kerala banana chips thin", "Jeera butter cookies tin"]),
        ("2001", "20", "Vegetables, fruit, nuts prepared or preserved by vinegar", ["Mango pickle premium jar", "Lime chutney cold-pressed oil"]),
        ("2002", "20", "Tomatoes prepared or preserved", ["Tomato puree brick pack", "Sundried tomato in oil jar"]),
        ("2005", "20", "Other vegetables prepared or preserved", ["Mixed veg curried boil-in-bag", "Bhindi fry ready meal retort"]),
        ("2006", "20", "Vegetables, fruit, nuts, fruit-peel preserved by sugar", ["Amla murabba jar", "Candied papaya retail"]),
        ("2007", "20", "Jams, fruit jellies, marmalades, puree or pastes", ["Alphonso jam boutique jar", "Fig preserve export tin"]),
        ("2008", "20", "Fruit, nuts, edible parts preserved or prepared", ["Jackfruit chips vacuum", "Dried guava slices"]),
        ("2009", "20", "Fruit juices", ["NFC guava juice glass bottle", "Mixed tropical juice carton"]),
        ("2101", "21", "Extracts of coffee, tea or mate; roasted chicory", ["Instant masala chai premix sachets", "Chicory coffee blend bag"]),
        ("2102", "21", "Yeasts; prepared baking powders", ["Active dry yeast retail", "Baking soda pharma grade"]),
        ("2103", "21", "Sauces and preparations therefor", ["Andhra chili garlic chutney", "Tamarind concentrate bottle"]),
        ("2104", "21", "Soups and broths", ["Rasam mix concentrate pouch", "Tomato soup dehydrated cup"]),
        ("2105", "21", "Ice cream and other edible ice", ["Mango kulfi sticks retail", "Vegan coconut ice cream pint"]),
        ("2106", "21", "Food preparations not elsewhere specified", ["Ayurvedic digestive chewable", "Electrolyte ORS sachets"]),
        ("2202", "22", "Waters, including mineral and aerated; non-alcoholic beverages", ["Nimbu pani concentrate", "Aam panna syrup"]),
        ("2204", "22", "Wine of fresh grapes", ["Nashik chenin 750ml export", "Sparkling wine gift pack"]),
        ("2309", "23", "Preparations of a kind used in animal feeding", ["Grain-free dog food kibble", "Cat tuna treat pouch"]),
        ("2520", "25", "Gypsum; anhydrite; plasters", ["Dental plaster retail pack", "Gypsum casting powder"]),
        ("2811", "28", "Acids; anhydrides; halides; hypo-, per- and peroxy-acids", ["Citric acid monohydrate bag", "Lab-grade acetic acid bottle"]),
        ("2828", "28", "Hypochlorites; chlorites; hypobromites", ["Sodium hypochlorite disinfectant", "Bleach household bottle"]),
        ("2842", "28", "Other salts of inorganic acids or peroxysalts", ["Alum block deodorant grade", "Potassium nitrate tech"]),
        ("3004", "30", "Medicaments", ["Ayurvedic liver capsule bottle", "Paracetamol tablet strip export"]),
        ("3211", "32", "Prepared driers", ["Linseed oil drier 500ml", "Paint drier compound"]),
        ("3214", "32", "Glaziers' putty; cements; mastics; fillers", ["Wall putty 20kg bag", "Silicone sealant tube"]),
        ("3215", "32", "Printing ink, writing or drawing ink", ["Screen printing CMYK set", "Fountain pen ink bottle"]),
        ("3305", "33", "Preparations for use on the hair", ["Coconut hair oil 200ml", "Henna conditioning mask jar"]),
        ("3306", "33", "Preparations for oral or dental hygiene", ["Neem toothpaste tube", "Bamboo toothbrush bundle"]),
        ("3401", "34", "Soap; organic surface-active products for washing", ["Glycerin bath soap bar", "Laundry soap slab"]),
        ("3402", "34", "Organic surface-active agents; washing preparations", ["Dishwash liquid refill", "Floor cleaner concentrate"]),
        ("3405", "34", "Polishes and creams, for footwear, furniture, floors", ["Shoe polish tin black", "Brass polishing cream"]),
        ("3506", "35", "Prepared glues and prepared adhesives", ["Wood glue bottle", "Hot melt glue sticks"]),
        ("3701", "37", "Photographic plates and film in the flat", ["Graphic arts film roll", "Medical X-ray plate"]),
        ("3808", "38", "Insecticides; rodenticides; fungicides; herbicides", ["Neem bio-pesticide concentrate", "Cockroach gel bait"]),
        ("3809", "38", "Finishing agents; dye carriers; products for the textile industry", ["Textile softener flake", "Sizing agent drum"]),
        ("3824", "38", "Prepared binders for foundry moulds or cores", ["Refractory binder export pack", "Core wash coating"]),
        ("3901", "39", "Polymers of ethylene, in primary forms", ["LDPE granules bag", "HDPE pellets bulk"]),
        ("3902", "39", "Polymers of propylene or of other olefins", ["PP homopolymer granules", "Random copolymer coffee lids"]),
        ("3919", "39", "Self-adhesive plates, sheets, film, foil, tape", ["BOPP packing tape roll", "Vinyl decal sheets A4"]),
        ("3923", "39", "Articles for the conveyance or packing of goods", ["PP woven rice bag", "PET bottle preform export"]),
        ("3924", "39", "Tableware, kitchenware, other household articles", ["Plastic tiffin box set", "Microwave container pack"]),
        ("3926", "39", "Other articles of plastics", ["ID card holders bulk", "Plastic diya festive pack"]),
        ("4001", "40", "Natural rubber, balata, gutta-percha, similar gums", ["RSS3 rubber bale", "Latex concentrate drum"]),
        ("4009", "40", "Tubes, pipes and hoses, of vulcanized rubber", ["Flexible radiator hose", "Silicone tubing medical"]),
        ("4015", "40", "Articles of apparel and clothing accessories", ["Rubber gloves examination", "Rain poncho PVC"]),
        ("4016", "40", "Other articles of vulcanized rubber", ["Rubber feet for furniture", "EPDM gasket sheet"]),
        ("4104", "41", "Tanned or crust hides and skins", ["Goat crust leather grade", "Buffalo wet blue side"]),
        ("4113", "41", "Other leather", ["Furniture upholstery leather hide", "Embossed leather small goods"]),
        ("4202", "42", "Trunks, suitcases, bags and similar", ["Leather laptop sleeve", "Canvas weekender bag"]),
        ("4203", "42", "Articles of apparel and clothing accessories, of leather", ["Leather belt reversible", "Leather driving gloves"]),
        ("4205", "42", "Other articles of leather", ["Leather journal cover", "Horse saddle care kit"]),
        ("4302", "43", "Fur skins assembled", ["Fur collar trim strip", "Fur hat export sample"]),
        ("4304", "43", "Artificial fur and articles thereof", ["Faux fur throw blanket", "Synthetic fur keychain"]),
        ("4401", "44", "Fuel wood, wood chips, sawdust", ["Biomass wood chips bag", "Sawdust briquette pallet"]),
        ("4407", "44", "Wood sawn or chipped lengthwise", ["Teak sawn timber plank", "Pinewood shelving board"]),
        ("4408", "44", "Sheets for veneering", ["Decorative veneer bundle", "MDF core veneer export"]),
        ("4409", "44", "Wood continuously shaped", ["Wooden dowels pack", "Moulding rail profile"]),
        ("4412", "44", "Plywood, veneered panels and similar", ["Marine plywood 12mm", "Bamboo ply sheet"]),
        ("4418", "44", "Builders' joinery and carpentry of wood", ["Teak door frame kit", "Wooden window shutter"]),
        ("4504", "45", "Agglomerated cork", ["Cork sheet gaskets", "Cork notice board panel"]),
        ("4602", "46", "Basketwork, wickerwork and similar", ["Bamboo laundry basket", "Cane lampshade frame"]),
        ("4707", "47", "Recovered paper or paperboard", ["OCC waste paper bale", "Sorted white ledger scrap"]),
        ("4802", "48", "Uncoated paper in rolls", ["Maplitho paper reel", "Kraft liner board jumbo"]),
        ("4804", "48", "Uncoated kraft paper and paperboard", ["Virgin kraft paper roll", "Testliner export tonnage"]),
        ("4811", "48", "Paper, paperboard, cellulose wadding, coated", ["PE coated cup stock", "Gloss art paper sheet"]),
        ("4818", "48", "Toilet paper, towels, napkins", ["Bamboo tissue roll pack", "Recycled napkin bulk"]),
        ("4819", "48", "Cartons, boxes, cases, bags", ["Corrugated mailer box", "Pizza box brown kraft"]),
        ("4820", "48", "Registers, notebooks, order books, receipt books", ["Spiral exam notebook", "Eco journal dotted"]),
        ("4901", "49", "Printed books, brochures, leaflets", ["Yoga manual paperback", "Children's board book export"]),
        ("5004", "50", "Silk yarn", ["Mulberry silk yarn cone", "Tussar silk yarn hank"]),
        ("5005", "50", "Yarn spun from silk waste", ["Spun silk yarn cone", "Noil yarn weaving"]),
        ("5106", "51", "Carded wool yarn", ["Handknit wool hank", "Worsted wool cone export"]),
        ("5108", "51", "Yarn of fine animal hair", ["Pashmina yarn cone", "Camel hair yarn skein"]),
        ("5208", "52", "Woven fabrics of cotton", ["Jaipuri cotton yardage", "Poplin shirting roll"]),
        ("5209", "52", "Woven fabrics of cotton, denim", ["Selvedge denim roll", "Khadi denim yardage"]),
        ("5303", "53", "Jute and other textile bast fibres", ["Hessian cloth roll", "Jute yarn export cone"]),
        ("5309", "53", "Woven fabrics of flax", ["Linen fabric yardage", "Ramie blend tablecloth roll"]),
        ("5407", "54", "Woven fabrics of synthetic filament yarn", ["Polyester satin roll", "Chiffon scarf length bolt"]),
        ("5509", "55", "Yarn of synthetic staple fibres", ["Polyester spun yarn", "Viscose blended cone"]),
        ("5603", "56", "Nonwovens", ["Spunbond meltblown layer", "Geotextile roll export"]),
        ("5607", "56", "Twine, cordage, ropes and cables", ["PP braided rope coil", "Jute twine bale"]),
        ("5609", "56", "Articles of yarn, twine, cordage, rope or cables", ["Macramé cord spool", "Dori for kites bulk"]),
        ("5703", "57", "Carpets and other textile floor coverings, tufted", ["Tufted acrylic rug", "Wall-to-wall carpet tile"]),
        ("5801", "58", "Velvet, terry, warp pile fabrics", ["Towel terry cloth roll", "Velveteen yardage"]),
        ("5810", "58", "Embroidery in the piece, strips or motifs", ["Schiffli embroidery yardage", "Zari border patch roll"]),
        ("5903", "59", "Textile fabrics impregnated, coated, covered or laminated", ["PVC tarpaulin roll", "Outdoor awning fabric"]),
        ("5906", "59", "Rubberised textile fabrics", ["Rubberised raincoat fabric", "Diving suit textile"]),
        ("5907", "59", "Other textile articles; textile articles for technical uses", ["Conveyor belt textile ply", "Filter cloth roll"]),
        ("6001", "60", "Pile fabrics, knitted or crocheted", ["Polar fleece fabric bolt", "Velour knit roll"]),
        ("6005", "60", "Warp knit fabrics", ["Tricot lining fabric", "Mesh sport knit"]),
        ("6104", "61", "Women's or girls' suits, ensembles, jackets, dresses, skirts", ["Knitted women blazer export", "Girls skater dress knit"]),
        ("6105", "61", "Shirts, knitted or crocheted", ["Polo shirt pique knit", "Formal shirt knitted blend"]),
        ("6107", "61", "Underpants, briefs, nightshirts, pyjamas, etc.", ["Men's boxer brief knit", "Women's leggings seamless"]),
        ("6109", "61", "T-shirts, singlets and other vests", ["Organic cotton tee retail", "Tank top gym pack"]),
        ("6110", "61", "Jerseys, pullovers, cardigans, waistcoats", ["Cashmere blend sweater", "Hoodie fleece export"]),
        ("6112", "61", "Track suits, ski suits; swimwear", ["Cricket training tracksuit", "Rash guard surf top"]),
        ("6113", "61", "Garments, knitted, coated or impregnated", ["PU coated rain jacket knit", "Oil-resistant work shirt"]),
        ("6114", "61", "Other garments, knitted or crocheted", ["Kids romper onesie", "Knitted shrug bolero"]),
        ("6115", "61", "Panty hose, tights, socks", ["Mercerized cotton socks", "Compression calf sleeves"]),
        ("6117", "61", "Made-up clothing accessories, knitted", ["Knitted scarf export", "Fingerless gloves acrylic"]),
        ("6203", "62", "Men's or boys' suits, ensembles, jackets, trousers", ["Linen suit two-piece", "Boys school shorts woven"]),
        ("6204", "62", "Women's or girls' suits, ensembles, jackets, dresses", ["Indo-western jacket set", "Girls party frock woven"]),
        ("6208", "62", "Women's or girls' singlets, slips, petticoats, etc.", ["Cotton slip dress liner", "Nursing camisole woven"]),
        ("6210", "62", "Garments made up of fabrics of headings 5602, 5603, 5903, etc.", ["Disposable coverall suit", "High-vis safety vest"]),
        ("6211", "62", "Track suits, ski suits; swimwear", ["Woven badminton shorts set", "Board shorts quick dry"]),
        ("6213", "62", "Handkerchiefs", ["Printed cotton hankie set", "Linen pocket square"]),
        ("6215", "62", "Ties, bow ties and cravats", ["Silk tie gift box", "School tie woven"]),
        ("6216", "62", "Gloves, mittens and mitts", ["Driving leather gloves", "Garden glove cotton"]),
        ("6217", "62", "Made-up clothing accessories; garment parts", ["Sew-in garment labels bulk", "Velcro patch strip"]),
        ("6304", "63", "Other furnishing articles", ["Quilted cushion cover", "Door curtain sheer"]),
        ("6305", "63", "Sacks and bags", ["Jute gunny sack new", "FIBC bulk bag export"]),
        ("6307", "63", "Other made up articles", ["Yoga strap cotton", "Fridge cover printed"]),
        ("6309", "63", "Worn clothing and worn textile articles", ["Sorted used jeans bale", "Vintage sari bundle"]),
        ("6402", "64", "Footwear with outer soles of rubber or plastics", ["EVA flip-flops bulk", "PVC monsoon sandal"]),
        ("6403", "64", "Footwear with outer soles of leather, etc.", ["Goodyear welt brogue", "Kolhapuri leather sandal"]),
        ("6404", "64", "Footwear with outer soles of rubber or plastics, textile upper", ["Knitted sneaker export", "Ballet flat textile"]),
        ("6405", "64", "Other footwear", ["Felt house slipper", "Wool boot liner sock"]),
        ("6504", "65", "Hats and other headgear, plaited", ["Straw sun hat export", "Palm leaf hat"]),
        ("6505", "65", "Hats and other headgear, knitted", ["Wool beanie knit", "Sports cap polyester"]),
        ("6601", "66", "Umbrellas and sun umbrellas", ["Compact umbrella auto open", "Golf umbrella windproof"]),
        ("6702", "67", "Artificial flowers, foliage, fruit; articles thereof", ["Marigold garland plastic", "Silk lotus decor stem"]),
        ("6704", "67", "Wigs, false beards, eyebrows", ["Synthetic wig lace front", "Halloween beard set"]),
        ("6802", "68", "Worked monumental or building stone", ["Granite countertop slab", "Marble temple step"]),
        ("6804", "68", "Millstones, grindstones, grinding wheels", ["Stone flour mill chakki", "Bench grinder wheel"]),
        ("6806", "68", "Slag wool, rock wool, mineral wools", ["Rockwool insulation roll", "Loose mineral wool bag"]),
        ("6810", "68", "Articles of cement, of concrete or of artificial stone", ["Concrete garden planter", "GRC decorative panel export"]),
        ("6815", "68", "Articles of stone or of other mineral substances", ["Soapstone cookware kadai", "Slate coaster set"]),
        ("6902", "69", "Refractory bricks, blocks, tiles", ["High alumina brick pallet", "Silica refractory tile"]),
        ("6907", "69", "Ceramic flags and paving", ["Vitrified floor tile box", "Terracotta hex paver"]),
        ("6909", "69", "Ceramic troughs, tubs; ceramic pots, jars", ["Garden ceramic planter", "Pickle ceramic barni"]),
        ("7009", "70", "Glass mirrors", ["Beveled bathroom mirror", "Decor wall mirror frameless"]),
        ("7010", "70", "Carboys, bottles, jars, phials, etc.", ["Amber medicine bottle wholesale", "Glass honey jar twist"]),
        ("7013", "70", "Glassware of a kind used for table, kitchen, toilet", ["Borosilicate casserole dish", "Colored glass tumbler set"]),
        ("7018", "70", "Glass pearls, imitation stones, etc.", ["Glass crystal chatons", "Rhinestone chain trim"]),
        ("7116", "71", "Articles of natural or cultured pearls, precious or semi-precious stones", ["Pearl string necklace", "Polki uncut earrings"]),
        ("7219", "72", "Flat-rolled products of stainless steel, of width <600mm", ["SS strip coil export", "Shim stock sheet"]),
        ("7220", "72", "Flat-rolled products of stainless steel, width ≥600mm", ["SS 304 sheet", "Decorative SS sheet hairline"]),
        ("7308", "73", "Structures and parts of structures, of iron or steel", ["Steel pergola frame kit", "Mezzanine platform section"]),
        ("7310", "73", "Tanks, casks, drums, cans, boxes, similar containers", ["Mild steel water tank", "200L drum new"]),
        ("7317", "73", "Nails, tacks, drawing pins, staples", ["Wire nails 1kg box", "Upholstery staples bulk"]),
        ("7318", "73", "Screws, bolts, nuts, washers, similar articles", ["SS hex bolt kit", "Self-drilling screw collated"]),
        ("7321", "73", "Stoves, ranges, grates, cookers, barbecue, similar", ["Cast iron tawa pre-seasoned", "Charcoal BBQ grill export"]),
        ("7323", "73", "Iron or steel table, kitchen or other household articles", ["Stainless steel dinner set", "Iron kada cookware"]),
        ("7326", "73", "Other articles of iron or steel", ["Steel craft stencil", "Bicycle spoke bulk"]),
        ("7418", "74", "Table, kitchen or other household articles, of copper", ["Copper water bottle hammered", "Copper serving hand"]),
        ("7615", "76", "Table, kitchen or other household articles, of aluminium", ["Hard anodized pressure cooker", "Aluminum foil container pack"]),
        ("7616", "76", "Other articles of aluminium", ["Aluminum extrusion profile", "Heat sink extrusion bar"]),
        ("8205", "82", "Hand tools, pneumatic, hydraulic or self-contained electric", ["Combination plier induction", "Torque wrench 1/2"]),
        ("8207", "82", "Interchangeable tools for hand tools or machine tools", ["HSS drill bit set", "Carbide insert turning"]),
        ("8212", "82", "Razors and razor blades", ["Safety razor brass handle", "DE blade bulk pack"]),
        ("8215", "82", "Spoons, forks, ladles, skimmers, etc.", ["SS cutlery set 24pc", "Wooden salad servers"]),
        ("8301", "83", "Padlocks and locks; clasps and frames with clasps", ["Brass padlock 60mm", "Mortise lock body export"]),
        ("8302", "83", "Hinges, mountings, fittings for doors, windows", ["SS door hinge 4in", "Cabinet soft-close hinge"]),
        ("8307", "83", "Flexible tubing of base metal", ["Corrugated gas connector", "Flexible SS hose braided"]),
        ("8406", "84", "Steam turbines", ["Micro steam turbine educational", "Impulse turbine spare rotor"]),
        ("8409", "84", "Parts suitable for engines or motors", ["Cylinder liner sleeve", "Piston ring set"]),
        ("8413", "84", "Pumps for liquids; liquid elevators", ["Mono block water pump", "Diaphragm dosing pump"]),
        ("8414", "84", "Air or vacuum pumps, compressors, fans", ["Centrifugal exhaust fan", "Portable air compressor oil-free"]),
        ("8418", "84", "Refrigerators, freezers, heat pumps", ["Mini fridge 50L hotel", "Chest freezer export"]),
        ("8423", "84", "Weighing machinery", ["Platform scale 300kg", "Jewellery precision balance"]),
        ("8424", "84", "Mechanical appliances for projecting liquids or powders", ["Garden sprayer 16L", "Fogging machine disinfect"]),
        ("8425", "84", "Pulley tackle and hoists; winches; jacks", ["Chain hoist 1 ton", "Scissor jack automotive"]),
        ("8433", "84", "Harvesting or agricultural machinery", ["Rotary tiller attachment", "Combine cutter blade"]),
        ("8459", "84", "Machine-tools for drilling, boring, milling", ["Bench drill press", "CNC mill small"]),
        ("8471", "84", "Automatic data processing machines and units thereof", ["Raspberry Pi kit", "POS terminal android"]),
        ("8479", "84", "Machines and mechanical appliances having individual functions", ["Packaging banding machine", "Induction cap sealer"]),
        ("8481", "84", "Taps, cocks, valves and similar appliances", ["Brass ball valve 1in", "Solenoid valve 24V"]),
        ("8501", "85", "Electric motors and generators", ["BLDC ceiling fan motor", "Stepper motor NEMA17"]),
        ("8504", "85", "Electrical transformers, static converters", ["Step-down 24V transformer", "SMPS 12V 10A"]),
        ("8507", "85", "Electric accumulators, incl. separators", ["Li-ion pack 18650", "Lead acid UPS battery"]),
        ("8508", "85", "Vacuum cleaners", ["Cordless stick vacuum", "Industrial wet-dry vacuum"]),
        ("8509", "85", "Electro-mechanical domestic appliances", ["Mixer grinder 750W", "Food processor export"]),
        ("8511", "85", "Electrical ignition or starting equipment", ["Spark plug copper", "Ignition coil aftermarket"]),
        ("8512", "85", "Electrical lighting equipment for cycles or motor vehicles", ["LED headlamp bulb H4", "Fog lamp assembly"]),
        ("8513", "85", "Portable electric lamps", ["Rechargeable LED torch", "Camping lantern USB"]),
        ("8516", "85", "Electric instantaneous or storage water heaters, etc.", ["Immersion rod 1500W", "OTG oven tabletop"]),
        ("8517", "85", "Telephone sets, smartphones, machines for transmission", ["GSM module breakout", "VoIP desk phone"]),
        ("8518", "85", "Microphones; loudspeakers; headphones; amplifiers", ["Podcast condenser mic", "Bluetooth speaker 20W"]),
        ("8528", "85", "Monitors, projectors, reception apparatus for television", ["LED monitor 24in", "Portable mini projector"]),
        ("8536", "85", "Electrical apparatus for switching or protecting electrical circuits", ["MCB 32A twin", "Rocker switch panel mount"]),
        ("8537", "85", "Boards, panels, consoles, cabinets for electric control", ["PLC enclosure IP65", "Solar junction box"]),
        ("8539", "85", "Electric filament or discharge lamps", ["LED bulb 9W bulk", "Tube light battens export"]),
        ("8544", "85", "Insulated wire, cable; optical fibre cables", ["House wiring copper roll", "HDMI cable high speed"]),
        ("8547", "85", "Insulating fittings for electrical machines", ["Ceramic standoff insulator", "Bushing transformer"]),
        ("8607", "86", "Parts of railway locomotives or rolling stock", ["Rail coach window rubber", "Bogie spring leaf"]),
        ("8708", "87", "Parts and accessories of motor vehicles", ["Headlamp assembly aftermarket", "Brake pad semi-metallic"]),
        ("8712", "87", "Bicycles and other cycles", ["City commuter bicycle", "Kids cycle 16in export"]),
        ("8714", "87", "Parts and accessories of bicycles", ["Alloy wheel rim 700C", "Disc brake rotor 160mm"]),
        ("9001", "90", "Optical fibres, fibre bundles, cables", ["Patch cord single-mode", "OTDR launch cable"]),
        ("9003", "90", "Frames and mountings for spectacles, goggles", ["Acetate spectacle frame", "Safety goggle anti-fog"]),
        ("9004", "90", "Spectacles, goggles", ["Blue-light computer glasses", "Reading glasses +2"]),
        ("9017", "90", "Drawing, marking-out or mathematical calculating instruments", ["Technical drawing set", "Vernier caliper digital"]),
        ("9025", "90", "Hydrometers, thermometers, pyrometers, barometers", ["Infrared thermometer gun", "Lab mercury-free thermometer"]),
        ("9026", "90", "Instruments for measuring length", ["Digital micrometer 0-25mm", "Laser distance meter"]),
        ("9102", "91", "Wrist-watches, pocket-watches, other watches", ["Quartz dress watch steel", "Sports digital watch"]),
        ("9105", "91", "Other clocks", ["Wall clock silent sweep", "Alarm clock retro twin bell"]),
        ("9208", "92", "Musical instruments, the sound produced electronically", ["MIDI keyboard 61-key", "Electronic tabla module"]),
        ("9209", "92", "Parts and accessories for musical instruments", ["Guitar string set acoustic", "Tabla leather head"]),
        ("9401", "94", "Seats", ["Ergonomic office chair mesh", "Plastic monobloc chair"]),
        ("9404", "94", "Mattress supports; articles of bedding", ["Memory foam mattress roll", "Latex pillow contour"]),
        ("9405", "94", "Luminaires and lighting fittings", ["LED street light housing", "Pendant lamp brass antique"]),
        ("9503", "95", "Tricycles, scooters, pedal cars, dolls, toys, puzzles", ["Wooden channapatna toy", "STEM robotics kit junior"]),
        ("9504", "95", "Video game consoles and machines, articles for funfair, table games", ["Carrom board tournament", "Chess set weighted"]),
        ("9505", "95", "Festive, carnival or other entertainment articles", ["Diwali paper lantern pack", "Wedding confetti cannon refill"]),
        ("9506", "95", "Articles and equipment for general physical exercise, gymnastics", ["Yoga block cork", "Resistance band set"]),
        ("9507", "95", "Fishing rods, hooks, lines, decoy birds, hunting decoys", ["Telescopic fishing rod", "Artificial lure spinner"]),
        ("9602", "96", "Vegetable mineral carving material, articles of wax, etc.", ["Soapstone carving blank", "Aromatic wax tablets"]),
        ("9603", "96", "Brooms, brushes, mops, feather dusters", ["Coconut coir broom", "Paint brush pro set"]),
        ("9605", "96", "Travel sets for personal toilet, sewing or shoe or clothes cleaning", ["Leather manicure kit", "Travel shoe shine set"]),
        ("9606", "96", "Buttons, press-fasteners, snap-fasteners, button moulds", ["Horn coat button set", "Snap fastener brass"]),
        ("9608", "96", "Ball point pens; felt tipped and porous tipped pens", ["Gel pen bulk office", "Brush pen lettering set"]),
        ("9612", "96", "Ribbon, bows and similar articles", ["Satin ribbon roll export", "Organza bow hair clip"]),
        ("9613", "96", "Cigarette lighters and other lighters", ["Refillable jet lighter", "Kitchen gas lighter long"]),
    ]
    out: list[dict[str, Any]] = []
    for hs4, chapter, desc, examples in rows:
        out.append(
            {
                "hs4": _norm_hs4(hs4),
                "description": desc,
                "chapter": chapter,
                "indian_examples": examples[:8],
            }
        )
    return out


def main() -> None:
    merged: dict[str, dict[str, Any]] = _load_chapter_headings()
    for row in _supplement_rows():
        h4 = row["hs4"]
        if h4 not in merged:
            merged[h4] = {
                "hs4": h4,
                "description": row["description"],
                "chapter": row["chapter"],
                "indian_examples": list(row["indian_examples"]),
            }
            continue
        if not merged[h4]["description"] and row.get("description"):
            merged[h4]["description"] = row["description"]
        seen = set(merged[h4]["indian_examples"])
        for ex in row.get("indian_examples") or []:
            if ex not in seen:
                seen.add(ex)
                merged[h4]["indian_examples"].append(ex)
        merged[h4]["indian_examples"] = merged[h4]["indian_examples"][:12]

    by_section: dict[str, dict[str, Any]] = {}
    for h4, row in merged.items():
        chapter = str(row.get("chapter", "") or "")
        sec_id, sec_name = _section_for_chapter(chapter)
        if sec_id not in by_section:
            by_section[sec_id] = {"section_id": sec_id, "name": sec_name, "headings": []}
        by_section[sec_id]["headings"].append(
            {
                "hs4": h4,
                "description": row.get("description", ""),
                "chapter": chapter,
                "indian_examples": row.get("indian_examples", []),
            }
        )

    for sec in by_section.values():
        sec["headings"].sort(key=lambda x: x["hs4"])

    roman_order = {
        "I": 1,
        "II": 2,
        "III": 3,
        "IV": 4,
        "V": 5,
        "VI": 6,
        "VII": 7,
        "VIII": 8,
        "IX": 9,
        "X": 10,
        "XI": 11,
        "XII": 12,
        "XIII": 13,
        "XIV": 14,
        "XV": 15,
        "XVI": 16,
        "XVII": 17,
        "XVIII": 18,
        "XIX": 19,
        "XX": 20,
        "XXI": 21,
    }
    sections = [by_section[k] for k in sorted(by_section.keys(), key=lambda sid: roman_order.get(sid, 99))]

    total = sum(len(s["headings"]) for s in sections)
    doc = {
        "metadata": {
            "version": "1.0",
            "focus": "Indian D2C / e-commerce export HS4 headings for synthetic eval generation",
            "source": "data/hs_codes/*.json merged with export supplement list",
            "heading_count": total,
        },
        "sections": sections,
    }
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Wrote {total} HS4 headings to {OUT_PATH}", file=sys.stderr)


if __name__ == "__main__":
    main()
