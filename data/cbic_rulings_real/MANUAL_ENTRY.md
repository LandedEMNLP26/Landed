# Manual CBIC / GST AAR data entry

1. Open each URL in `manual_priority_urls.txt`.
2. Copy the applicant's product description verbatim into `product_description`.
3. Record the ruled HSN heading (4-digit minimum; full tariff line if visible).
4. Paste a short reasoning paragraph.
5. Save as `data/cbic_rulings_real/<ruling_id_sanitised>.json` following `manual_template.json`,
   then run `python3 scripts/scrape_cbic_rulings.py --split-only`.
