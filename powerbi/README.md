# Power BI report (Milestone 11)

The Power BI report is stored as a **Power BI Project (PBIP)**, which is plain text files instead of one binary
`.pbix`. That is how it can be built and checked on Linux, then opened on any Windows PC with Power BI Desktop.

```
powerbi/
├── CBI.pbip                 <- double-click this on Windows
├── CBI.SemanticModel/       22 tables, 15 relationships, 50 DAX measures (TMDL text)
├── CBI.Report/              10 report pages, ~100 visuals (PBIR JSON)
├── data/                    22 CSV files exported from PostgreSQL (~29 MB)
├── measures.md              every table and DAX measure explained (generated)
├── model_spec.py            ← edit tables / measures here
├── report_spec.py           ← edit pages / visuals here
├── build_powerbi.py         export + generate + check + zip
├── check_powerbi.py         the "test on Linux" checks
└── dist/CBI-PowerBI.zip     everything to copy to Windows
```

## Report pages
| Page | What it answers |
|---|---|
| Executive Summary | Revenue, orders, customers, AOV, rating, late %, trend, regions, top categories |
| Sales Trends | Growth vs last year, monthly KPI table, weekday / hour seasonality, payment types |
| Products & Returns | Category and product revenue, margin *(synthetic cost)*, return reasons *(synthetic)* |
| Regions & Delivery | State scorecard, delivery days, late deliveries and ratings over time |
| Customers & Segments | RFM segments, K-Means clusters, CLV tiers, segment actions |
| Churn Risk | Risk bands, SHAP drivers, model test by decile, customers to contact first |
| Forecasts | Daily revenue forecast with 80% interval, monthly table, weekly demand by category, high-demand products |
| Reviews & Sentiment | Sentiment, complaint / praise themes, AI category summaries |
| Web Funnel *(synthetic)* | Sessions, add-to-cart and conversion by channel and device |
| Model Quality | Latest metrics of every model, trending products |

## Step 1 — build on Linux (already done; repeat after the data or models change)
```bash
cd /var/www/html/Devansh/customer-business-intelligence
source .venv/bin/activate
python -m powerbi.build_powerbi
```
It must end with `OK - powerbi/dist/CBI-PowerBI.zip`. The checks confirm that:
- the CSV headers match the model;
- every DAX measure and visual points at a real table, column or measure;
- the relationships are valid (unique keys, no ambiguous paths);
- all 118 report JSON files pass Microsoft's official PBIR schemas;
- the headline KPIs from the CSVs equal the web app's numbers exactly.

## Step 2 — copy to the Windows PC
Copy `powerbi/dist/CBI-PowerBI.zip` (≈29 MB) to the Windows PC by USB stick, Google Drive or e-mail.

## Step 3 — on Windows
1. Install **Power BI Desktop** (free) from the **Microsoft Store**. The Store version updates itself.
2. Create the folder `C:\CBI`, right-click the zip, choose **Extract All…**, and enter `C:\CBI` as the destination.
   You should now have `C:\CBI\powerbi\CBI.pbip` and `C:\CBI\powerbi\data\orders.csv`.
3. Double-click `C:\CBI\powerbi\CBI.pbip`. Power BI Desktop opens the report, with empty visuals because no data is loaded yet.
4. Click **Home → Refresh**. Loading the 22 CSV files takes about 30–60 seconds.
5. Check the **Executive Summary** cards. They must match the web app's Overview page:

   | Card | Expected |
   |---|---|
   | Revenue | R$ 15,683,707 |
   | Order Count | 97,910 |
   | Buying Customers | 94,707 |
   | Avg Order Value | R$ 160.18 |
   | Avg Review Score | 4.12 |
   | Late Delivery % | 8.1% |

6. Click through all 10 pages using the tabs at the bottom.
7. Optionally, tidy the layout (colours, sizes) and press **Ctrl + S**. The project is saved back as text files.
   To keep your changes, copy `CBI.Report` and `CBI.SemanticModel` back to the Linux project. Running
   `build_powerbi.py` again regenerates and **overwrites** them.
8. Optionally, use **File → Save as → .pbix** to get a single file you can share or publish with **Home → Publish**.

## Troubleshooting
| Problem | Fix |
|---|---|
| "Could not find file C:\CBI\powerbi\data\…" | You extracted to another folder. Go to **Home → Transform data → Edit parameters**, set **DataFolder** to the `data` folder, click OK, then **Apply changes**. |
| Power BI says it can't open `.pbip`, or the format is unsupported | Update Power BI Desktop. In older versions, go to **File → Options and settings → Options → Preview features**, tick **Power BI Project (.pbip) save option**, **Store semantic model using TMDL format** and **Store reports using enhanced metadata format (PBIR)**, then restart. |
| A yellow banner says "pending changes in your queries" | Click **Apply changes**. |
| One visual shows an error | Click it and read the message. Everything else still works. Tell me the message and I'll fix it in `report_spec.py`. |
| Numbers look ×100 too big or small | The decimal separator setting of a non-English Windows. The queries already force `en-US`; if it still happens, set **File → Options → Regional settings → Locale for import** to *English (United States)*. |

## Data notes
- The sales tables hold **completed orders, Jan 2017 – Aug 2018**, the same rows the web app uses, so the numbers match.
  **August 2018 is incomplete** because the data ends on 21 Aug. Use `Date[Is Complete Month]` as a filter when comparing months.
- *(synthetic)* marks generated data: product cost, gross profit, returns and web sessions. Olist does not contain these.
- Customer IDs are Olist's anonymised hashes. The CSVs contain no names, e-mails or addresses; city and state only.
- The CSVs are a **snapshot**. After re-running the pipeline or the ML jobs, run `python -m powerbi.build_powerbi`
  again and copy the new zip over.
- Why CSV and not a live PostgreSQL connection? The database runs on this Linux machine and isn't exposed to the
  network, so CSV snapshots are simpler and safer. To switch later, replace the `Csv.Document(...)` step in each table's
  partition with `PostgreSQL.Database("host", "cbi")` and the matching table.
