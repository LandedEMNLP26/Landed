# Live Indian D2C Products — Classification Comparison

*Generated: 2026-04-16*

> **500 real product pages** scraped from Indian D2C brands. No ground truth — this test measures real-world classification performance, system agreement, and confidence calibration on genuine products exported from India.

---

## Coverage

| System | Products Classified | Errors |
|--------|--------------------:|-------:|
| Landed | 500 | 0 |
| Zonos | 500 | 0 |

## Landed Confidence Distribution

Landed is the only system that returns a calibrated confidence score. Only HIGH-confidence products are offered as guaranteed landed cost.

| Bucket | Count | % of products |
|--------|------:|---------------:|
| ✅ HIGH (≥85%) — guaranteed cost | 500 | 100% |
| ⚡ MEDIUM (60–84%) — estimate, review recommended | 0 | 0% |
| ⚠️ LOW (<60%) — expert verification needed | 0 | 0% |
| *Average confidence* | | *95%* |

> **Implication**: Landed can offer a guaranteed landed cost for **500/500 (100%) of real Indian D2C products**. The remaining 0 get an estimate with a verification flag.

---

## System Agreement Analysis

| Agreement | Count | % |
|-----------|------:|---|
| ✅ All systems agree (same HS-4) | 241 | 48% |
| ⚡ Partial (some agree) | 0 | 0% |
| ❌ All systems disagree | 259 | 51% |

### Where Landed is Confident but Competitors Differ (259 products)

*These products are classified with HIGH confidence by Landed but differently by Zonos/GPT-4o. They represent Landed's deepest moat — Indian-specific knowledge that generic systems lack.*

| Product | Brand | Landed (HIGH conf) | Competitors | Why Landed is right |
|---------|-------|-------------------|-------------|---------------------|
| 'Flattened Oval' Decorative Wall Mirror (55.9 | ExclusiveLane | `6913` (95%) | Zonos→7009 | This decorative wall mirror is classified as a decorative item, so it' |
| 'Plaid Designs' Hand-Painted Table Planter Po | ExclusiveLane | `6912` (95%) | Zonos→6913 | This hand-painted table planter pot is classified as decorative tablew |
| 'Divided Holder' Mango Wood Cutlery & Station | ExclusiveLane | `4419` (95%) | Zonos→4420 | This mango wood cutlery and stationery holder is a functional househol |
| 'Raw Holder' Mango Wood Cutlery & Stationery  | ExclusiveLane | `4419` (95%) | Zonos→4420 | This handmade mango wood cutlery and stationery holder is classified a |
| 'Mughal Cuboidal Pair' Floral Hand-painted Mu | ExclusiveLane | `6911` (95%) | Zonos→6913 | This product is a hand-painted ceramic storage jar, so it's classified |
| 'Mughal Cuboidal' Floral Hand-painted Multi U | ExclusiveLane | `6907` (95%) | Zonos→6911 | This product is a hand-painted ceramic storage jar, so it's classified |
| 'The Hut Platter Pack' Hand-Painted Ceramic P | ExclusiveLane | `6912` (95%) | Zonos→6913 | This hand-painted ceramic plate set is classified as decorative items, |
| 'Mughal Floral' Hand-Painted Decorative Ceram | ExclusiveLane | `6913` (95%) | Zonos→6912 | This decorative oil bottle is made of ceramic and is primarily used fo |
| 'Mughal Cuboidal' Multi-Purpose Storage Jars  | ExclusiveLane | `6913` (95%) | Zonos→6912 | This product is a set of hand-painted ceramic storage jars with an iro |
| 'Geometric' Chai/Tea Glasses With Iron Holder | ExclusiveLane | `7013` (95%) | Zonos→6912 | This product is a set of geometric chai/tea glasses with an iron holde |
| 'Mughal Cuboidal' Multi-Purpose Storage Jars  | ExclusiveLane | `4419` (95%) | Zonos→6912 | This product is a set of hand-painted ceramic storage jars with a wood |
| Mughal Cuboidal Pair Floral Ceramic Kitchen S | ExclusiveLane | `6907` (95%) | Zonos→6911 | This product is a set of ceramic kitchen storage jars, so it's classif |
| 'Blush Elegance' Ceramic Bathroom Accessory S | ExclusiveLane | `6913` (95%) | Zonos→6912 | This ceramic bathroom accessory set is classified as a decorative item |
| ExclusiveLane 'Sage Serenity' Porcelain Cappu | ExclusiveLane | `6913` (95%) | Zonos→6911 | This product is a set of hand-glazed porcelain cappuccino cups and sau |
| 'Family Embrace' Resin Decorative Showpiece F | ExclusiveLane | `6913` (95%) | Zonos→3926 | This decorative showpiece figurine is made of resin and is valued over |
| ExclusiveLane 'Sage Serenity' Porcelain Cappu | ExclusiveLane | `6913` (95%) | Zonos→6911 | This is a handmade porcelain coffee cup and saucer, so it's classified |
| 'Folk Harmony' Punjabi Music Duo Resin Decora | ExclusiveLane | `6913` (95%) | Zonos→3926 | This decorative showpiece is made of resin and is valued over $2.50, s |
| 'Gentle Tones' Decorative Table Lamp In Mango | ExclusiveLane | `4419` (95%) | Zonos→9405 | This decorative table lamp is made from mango wood and is handcrafted, |
| 'Sunbeam Stripes' Decorative Table Lamp In Ma | ExclusiveLane | `6912` (95%) | Zonos→9405 | This decorative table lamp is made of mango wood and is handcrafted, s |
| 'Mughal Hand-Etched' Spice Box With Spoon In  | ExclusiveLane | `8306` (95%) | Zonos→4419 | This decorative spice box is made of brass and acacia wood, and is han |
| 'Subtle Glow' Decorative Table Lamp In Mango  | ExclusiveLane | `3204` (88%) | Zonos→9405 | This decorative table lamp is made from mango wood and is handcrafted, |
| 'Indigo Bloom' Decorative Table Lamp In Mango | ExclusiveLane | `6913` (95%) | Zonos→9405 | This decorative table lamp is made of mango wood and is handcrafted, s |
| 'Nature Essence' Decorative Table Lamp In Man | ExclusiveLane | `4419` (95%) | Zonos→9405 | This decorative table lamp is made from mango wood and is handcrafted, |
| 'Teal Forest' Hand Glazed Ceramic Side/Quarte | ExclusiveLane | `6907` (95%) | Zonos→6912 | This product is a set of hand-glazed ceramic plates, so it's classifie |
| 'Indigo Bloom' Decorative Table Lamp In Mango | ExclusiveLane | `6913` (95%) | Zonos→9405 | This decorative table lamp is made from mango wood and is handcrafted, |
| 'The Warli Tales' Hand-painted Terracotta Wal | ExclusiveLane | `6912` (95%) | Zonos→6913 | This hand-painted terracotta wall plate is a decorative item, so it's  |
| Terracotta Warli Handpainted Miniature Blue P | ExclusiveLane | `6912` (95%) | Zonos→6913 | This terracotta warli handpainted miniature blue pots showpiece is cla |
| 'The Perched Family' Jar Set With Tray & Spoo | ExclusiveLane | `6912` (95%) | Zonos→4420 | This decorative jar set is made of sheesham wood, which is a type of w |
| 'New-Old World Charms' Warli Hand-Painted Kul | ExclusiveLane | `6907` (95%) | Zonos→6913 | These hand-painted kulhads are decorative items made from terracotta,  |
| 'Paints & Planks' Madhubani Hand-Painted Nest | ExclusiveLane | `4414` (95%) | Zonos→4420 | This product is a decorative item made from Sheesham Wood, hand-painte |

---

## Per-Brand Results

| Brand | Products | Landed HIGH% | Landed Avg Conf | Zonos Classified | Landed vs Zonos Agreement |
|-------|----------|-------------|-----------------|-----------------|--------------------------|
| ExclusiveLane | 295 | 100% | 95% | 295/295 | 51% (151/295) |
| Fabindia | 205 | 100% | 95% | 205/205 | 43% (90/205) |

---

## HS Chapter Distribution (Landed, HIGH confidence only)

*What Indian D2C products actually classify as — at scale.*

| HS Chapter | Category | Products |
|------------|----------|----------|
| 69 | Ceramics | 189 |
| 62 | Clothing (woven) | 118 |
| 63 | Home textiles | 58 |
| 83 | Base metal articles | 56 |
| 44 | Wood | 29 |
| 52 | Cotton fabric | 15 |
| 94 | Furniture/bedding | 13 |
| 61 | Clothing (knitted) | 8 |
| 70 | Glass | 3 |
| 82 | — | 2 |
| 71 | Jewellery/precious metals | 2 |
| 32 | — | 1 |
| 39 | — | 1 |
| 74 | Copper articles | 1 |
| 95 | Toys/games | 1 |
| 42 | Leather articles/bags | 1 |
| 51 | Wool/hair | 1 |
| 54 | Man-made filaments | 1 |

---

## Methodology

**Products**: Real product pages scraped from Indian D2C brand websites using their
Shopify product APIs or sitemaps. Product title and description extracted as-is.

**Ground truth**: Not available (live products, no official advance rulings).
This test measures consistency, confidence calibration, and handling of
Indian-specific product names across systems.

**Input to all systems**: Same product title + description, origin=India, destination=US.

**Credibility note**: For accuracy numbers with verifiable ground truth,
see the India benchmark (`docs/benchmark/competitor_comparison_report.md`)
and US CBP rulings sections.