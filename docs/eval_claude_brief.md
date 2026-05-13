# Landed — eval results for reviewer (Claude / human)
Paste this whole file into chat and ask for: error patterns, prompt/RAG changes, and whether a second verification node would help.
---
## Run metadata
- Generated: `2026-03-27T06:31:20.230837+00:00`
- API base: `http://127.0.0.1:8000`
- Products: 50

## Summary
- **Overall:** 32/50 = **64.0%**
- **North Star (≥80%):** not met

- **Easy:** 5/9 (55.6%)
- **Medium:** 13/23 (56.5%)
- **Hard:** 14/18 (77.8%)

## Misclassified (18)
### #10 — Marble Chess Set with Inlay
- **Expected HS4:** `9504`
- **Got HS4:** `6802` (full code: `6802.23`)
- **Confidence:** 88%
- **Difficulty:** hard
- **Fixture note:** AMBIGUOUS — 9504 game or 6802 marble article
- **Model reasoning (trim):** Step-by-step classification logic
- **Pipeline flag:** Our AI engine is temporarily unavailable. We've used backup rules so you still get an estimate—it may be less precise.

### #12 — Cotton Chikankari Kurti for Women
- **Expected HS4:** `6206`
- **Got HS4:** `6205` (full code: `6205.20`)
- **Confidence:** 95%
- **Difficulty:** medium
- **Fixture note:** Women's woven cotton blouse/top = Ch.62
- **Model reasoning (trim):** Step-by-step classification logic

### #13 — Darjeeling First Flush Green Tea
- **Expected HS4:** `0902`
- **Got HS4:** `0910` (full code: `0910.90`)
- **Confidence:** 95%
- **Difficulty:** easy
- **Fixture note:** Green tea = 0902
- **Model reasoning (trim):** Step-by-step classification logic

### #17 — Kerala Organic Coconut Oil
- **Expected HS4:** `1513`
- **Got HS4:** `3301` (full code: `3301.90`)
- **Confidence:** 95%
- **Difficulty:** medium
- **Fixture note:** Coconut oil for food = 1513, not essential oil
- **Model reasoning (trim):** Step-by-step classification logic

### #20 — Assam CTC Black Tea
- **Expected HS4:** `0902`
- **Got HS4:** `0904` (full code: `0904.11`)
- **Confidence:** 95%
- **Difficulty:** easy
- **Fixture note:** Black tea = 0902
- **Model reasoning (trim):** The primary material of the product is Black tea leaves, which falls under Chapter 09 Coffee, tea, maté and spices. Since the product is not crushed or ground, it falls under Subheading 0904.11: Neither crushed nor ground. Black/white pepper.

### #23 — Rajasthani Lac Bangles Set
- **Expected HS4:** `7117`
- **Got HS4:** `7113` (full code: `7113.11`)
- **Confidence:** 88%
- **Difficulty:** medium
- **Fixture note:** Imitation jewelry — lac is not precious
- **Model reasoning (trim):** Step-by-step classification logic
- **Pipeline flag:** Our AI engine is temporarily unavailable. We've used backup rules so you still get an estimate—it may be less precise.

### #24 — Agarwood Incense Sticks
- **Expected HS4:** `3307`
- **Got HS4:** `3301` (full code: `3301.90`)
- **Confidence:** 92%
- **Difficulty:** medium
- **Fixture note:** Incense = 3307
- **Model reasoning (trim):** The primary material of the product is Agarwood powder, which falls under the category of essential oils. Although the product is incense sticks, the primary material gives the essential character of the product. Therefore, it is classified under HS 3301.90.
- **Pipeline flag:** Our AI engine is temporarily unavailable. We've used backup rules so you still get an estimate—it may be less precise.

### #26 — Coir Doormat
- **Expected HS4:** `5702`
- **Got HS4:** `4602` (full code: `4602.11`)
- **Confidence:** 95%
- **Difficulty:** medium
- **Fixture note:** Coir floor covering = carpet chapter 57
- **Model reasoning (trim):** The primary material of the product is coconut coir fiber, but it is woven into a doormat, which is a type of basketwork. Although coir is not bamboo, the product's function and construction are more closely related to basketwork than to other options. This classification is based on the material giving essential character, as per rule 2.

### #27 — Mango Pickle (Aam ka Achaar)
- **Expected HS4:** `2001`
- **Got HS4:** `2103` (full code: `2103.90`)
- **Confidence:** 95%
- **Difficulty:** medium
- **Fixture note:** Preserved vegetable preparation
- **Model reasoning (trim):** Step-by-step classification logic
- **Pipeline flag:** Our AI engine is temporarily unavailable. We've used backup rules so you still get an estimate—it may be less precise.

### #28 — Kolhapuri Leather Chappal
- **Expected HS4:** `6403`
- **Got HS4:** `4202` (full code: `4202.12`)
- **Confidence:** 95%
- **Difficulty:** medium
- **Fixture note:** Leather footwear = 6403
- **Model reasoning (trim):** Step-by-step classification logic

### #31 — Khadi Cotton Scarf
- **Expected HS4:** `6214`
- **Got HS4:** `5208` (full code: `5208.52`)
- **Confidence:** 95%
- **Difficulty:** medium
- **Fixture note:** Scarf of cotton = 6214
- **Model reasoning (trim):** Step-by-step classification logic

### #32 — Neem Wood Comb
- **Expected HS4:** `9615`
- **Got HS4:** `4407` (full code: `4407.21`)
- **Confidence:** 88%
- **Difficulty:** easy
- **Fixture note:** Comb = 9615
- **Model reasoning (trim):** Based on the primary material 'Neem wood', we can consider classification under Chapter 44 Wood and articles of wood. However, the product is a finished comb, which might suggest a more specific functional heading. Since there is no clear indication of a more specific functional heading, we will classify based on the primary material.

### #37 — Phulkari Dupatta from Punjab
- **Expected HS4:** `5810`
- **Got HS4:** `6214` (full code: `6214.10`)
- **Confidence:** 92%
- **Difficulty:** hard
- **Fixture note:** Embroidered textile in the piece — tricky
- **Model reasoning (trim):** Step-by-step classification logic
- **Pipeline flag:** Our AI engine is temporarily unavailable. We've used backup rules so you still get an estimate—it may be less precise.

### #38 — Bamboo Yoga Mat
- **Expected HS4:** `4601`
- **Got HS4:** `4602` (full code: `4602.11`)
- **Confidence:** 88%
- **Difficulty:** medium
- **Fixture note:** Bamboo plaited product
- **Model reasoning (trim):** The product is primarily made of bamboo fiber and natural rubber, which is woven into a mat. This aligns with the description of basketwork in HS 4602.11. Although the product has a functional household purpose, its primary material and construction method (woven) make HS 4602.11 a more specific and accurate classification.
- **Pipeline flag:** Our AI engine is temporarily unavailable. We've used backup rules so you still get an estimate—it may be less precise.

### #42 — Brass Telescope Vintage Replica
- **Expected HS4:** `9005`
- **Got HS4:** `8306` (full code: `8306.29`)
- **Confidence:** 95%
- **Difficulty:** hard
- **Fixture note:** Functional optical instrument, not ornamental
- **Model reasoning (trim):** The product is a brass telescope, primarily ornamental, and does not have a more specific functional heading. It is made of brass with leather wrap and glass lens, which gives it essential character of base metal.
- **Pipeline flag:** Our AI engine is temporarily unavailable. We've used backup rules so you still get an estimate—it may be less precise.

### #43 — Ikat Cotton Tote Bag
- **Expected HS4:** `4202`
- **Got HS4:** `6304` (full code: `6304.19`)
- **Confidence:** 88%
- **Difficulty:** easy
- **Fixture note:** Bag = 4202
- **Model reasoning (trim):** The product is a tote bag made of cotton fabric with leather handles. Although it has a functional heading as a bag, the primary material is cotton fabric. The closest relevant HS code section is 6304.19, which classifies printed bed linen. The product's description as a tote bag with leather handles does not provide sufficient information to classify it under a more specific heading.
- **Pipeline flag:** Our AI engine is temporarily unavailable. We've used backup rules so you still get an estimate—it may be less precise.

### #44 — Rose Water from Kannauj
- **Expected HS4:** `3301`
- **Got HS4:** `3303` (full code: `3303.00`)
- **Confidence:** 92%
- **Difficulty:** hard
- **Fixture note:** Dual-use product — could be cosmetic or essential oil
- **Model reasoning (trim):** Step-by-step classification logic

### #45 — Ajrakh Block Print Bedsheet
- **Expected HS4:** `6302`
- **Got HS4:** `6304` (full code: `6304.19`)
- **Confidence:** 95%
- **Difficulty:** medium
- **Fixture note:** Bed linen = 6302
- **Model reasoning (trim):** The product is a printed bedsheet, primarily made of cotton, which falls under Chapter 63 (Other made up textile articles). The specific subheading 6304.19 is for printed bed linen, which matches the product description.

## All 50 — one line each
| # | Match | Exp | Got | Conf% | Diff | Title |
|---|------|-----|-----|-------|------|-------|
| 1 | ✓ | 5007 | 5007 | 95 | hard | Pure Silk Banarasi Saree |
| 2 | ✓ | 7113 | 7113 | 88 | medium | Sterling Silver Kundan Earrings |
| 3 | ✓ | 0910 | 0910 | 95 | easy | Organic Turmeric Powder |
| 4 | ✓ | 8306 | 8306 | 95 | medium | Handmade Brass Ganesha Statue |
| 5 | ✓ | 6205 | 6205 | 95 | easy | Block-Printed Cotton Kurta for Men |
| 6 | ✓ | 6214 | 6214 | 95 | medium | Pashmina Shawl from Kashmir |
| 7 | ✓ | 3304 | 3304 | 95 | hard | Kumkumadi Ayurvedic Face Cream |
| 8 | ✓ | 4202 | 4202 | 95 | easy | Leather Messenger Bag |
| 9 | ✓ | 3301 | 3301 | 95 | hard | Pure Mysore Sandalwood Essential Oil |
| 10 | ✗ | 9504 | 6802 | 88 | hard | Marble Chess Set with Inlay |
| 11 | ✓ | 8306 | 8306 | 95 | hard | Brass Meenakari Diya Set |
| 12 | ✗ | 6206 | 6205 | 95 | medium | Cotton Chikankari Kurti for Women |
| 13 | ✗ | 0902 | 0910 | 95 | easy | Darjeeling First Flush Green Tea |
| 14 | ✓ | 8306 | 8306 | 92 | hard | Bidri Silver Inlay Vase |
| 15 | ✓ | 5007 | 5007 | 95 | hard | Kanchipuram Silk Dupatta |
| 16 | ✓ | 4420 | 4420 | 95 | medium | Wooden Elephant Figurine |
| 17 | ✗ | 1513 | 3301 | 95 | medium | Kerala Organic Coconut Oil |
| 18 | ✓ | 8306 | 8306 | 95 | medium | Dhokra Brass Horse Figurine |
| 19 | ✓ | 6913 | 6913 | 95 | medium | Jaipur Blue Pottery Vase |
| 20 | ✗ | 0902 | 0904 | 95 | easy | Assam CTC Black Tea |
| 21 | ✓ | 7117 | 7117 | 92 | hard | Brass Kundan Jhumka Earrings |
| 22 | ✓ | 5007 | 5007 | 95 | hard | Chanderi Silk Cotton Saree |
| 23 | ✗ | 7117 | 7113 | 88 | medium | Rajasthani Lac Bangles Set |
| 24 | ✗ | 3307 | 3301 | 92 | medium | Agarwood Incense Sticks |
| 25 | ✓ | 9701 | 9701 | 95 | hard | Madhubani Painting on Handmade Paper |
| 26 | ✗ | 5702 | 4602 | 95 | medium | Coir Doormat |
| 27 | ✗ | 2001 | 2103 | 95 | medium | Mango Pickle (Aam ka Achaar) |
| 28 | ✗ | 6403 | 4202 | 95 | medium | Kolhapuri Leather Chappal |
| 29 | ✓ | 4911 | 4911 | 95 | hard | Warli Art Print on Canvas |
| 30 | ✓ | 4420 | 4420 | 95 | medium | Kashmiri Walnut Wood Jewelry Box |
| 31 | ✗ | 6214 | 5208 | 95 | medium | Khadi Cotton Scarf |
| 32 | ✗ | 9615 | 4407 | 88 | easy | Neem Wood Comb |
| 33 | ✓ | 6913 | 6913 | 88 | medium | Terracotta Wall Hanging Mask |
| 34 | ✓ | 4202 | 4202 | 95 | medium | Rogan Art Painted Clutch Bag |
| 35 | ✓ | 8306 | 8306 | 92 | medium | Bastar Iron Craft Owl |
| 36 | ✓ | 0910 | 0910 | 95 | easy | Saffron (Kesar) from Kashmir |
| 37 | ✗ | 5810 | 6214 | 92 | hard | Phulkari Dupatta from Punjab |
| 38 | ✗ | 4601 | 4602 | 88 | medium | Bamboo Yoga Mat |
| 39 | ✓ | 9701 | 9701 | 95 | hard | Tanjore Painting |
| 40 | ✓ | 0910 | 0910 | 95 | easy | Spiced Chai Masala Powder |
| 41 | ✓ | 6214 | 6214 | 95 | hard | Kalamkari Hand-Painted Silk Stole |
| 42 | ✗ | 9005 | 8306 | 95 | hard | Brass Telescope Vintage Replica |
| 43 | ✗ | 4202 | 6304 | 88 | easy | Ikat Cotton Tote Bag |
| 44 | ✗ | 3301 | 3303 | 92 | hard | Rose Water from Kannauj |
| 45 | ✗ | 6302 | 6304 | 95 | medium | Ajrakh Block Print Bedsheet |
| 46 | ✓ | 7117 | 7117 | 92 | hard | Dokra Brass Necklace |
| 47 | ✓ | 3304 | 3304 | 92 | medium | Multani Mitti Face Pack |
| 48 | ✓ | 5701 | 5701 | 92 | medium | Hand-Knotted Silk Carpet |
| 49 | ✓ | 9701 | 9701 | 95 | hard | Pattachitra Painting on Palm Leaf |
| 50 | ✓ | 7113 | 7113 | 95 | medium | Silver Filigree Earrings from Cuttack |

## Suggested questions for the reviewer
1. Which failure modes repeat (e.g. 7113 vs 7117, fabric vs Ch.62, game vs stone)?
2. Should classification be **constrained** to retrieved candidates only?
3. What **few-shot** examples should we add to the classifier prompt?
4. Would a **second LLM pass** (adjudicator) comparing top-2 headings help vs cost?
5. Is **RAG** missing chapters — what should we ingest or re-chunk?
