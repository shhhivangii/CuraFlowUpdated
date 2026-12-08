# CuraFlow — Last-Mile Pharmacy Supply Intelligence

**Hackathon Track:** *The Last-Mile Healthcare Crisis: Preventing Essential Medicine Stockouts Before They Happen* (PromptWars x Technical Community University)

CuraFlow is an enterprise pharmacy supply-chain intelligence platform built with Python and Streamlit. It predicts essential medicine stockouts from historical consumption, prevents expiry wastage through FEFO (First-Expired, First-Out) tracking, optimizes inter-facility redistribution under expiry and transport constraints, plans safety-buffered procurement, and provides explainable decision briefings.

---

## 1. Chosen Vertical
**Healthcare & Last-Mile Pharmacy Supply Chain** — specifically multi-facility public/community hospital networks where urban/tertiary hubs often hold surplus or soon-to-expire stock while peripheral clinics face imminent shortages.

## 2. Approach & Core Intelligence Logic

| Core Module | File | Logic & Methodology |
| :--- | :--- | :--- |
| **Synthetic Network & History** | `medisync/data_generator.py` | Generates a 5-facility network with geospatial coordinates, cold-chain capabilities, multi-batch stock splits, and 90-day daily consumption histories (weekly seasonality + demand trends). |
| **Predictive Stockout Intelligence** | `medisync/forecasting.py` | Blends 14-day EWMA and 7-day rolling averages, computes 14d-vs-30d demand trend %, estimates 95% upper demand bounds, flags lead-time breaches, and projects 30-day stock depletion trajectories. |
| **Medicine Expiry Intelligence** | `medisync/expiry.py` | Ranks batches per facility-medicine by FEFO order, simulates cumulative consumption before expiry, calculates potential excess units and ₹ value at risk, and classifies risk tiers. |
| **Smart Resource Redistribution** | `medisync/redistribution.py` | Matches donor surplus batches (retaining `Minimum Stock + 3d demand` buffer) to deficit clinics while enforcing: (1) Haversine-scaled road distance & max transit hours, (2) remaining usable shelf life after transit, (3) cold-chain compatibility, and (4) FEFO donor priority. |
| **Intelligent Procurement Planning** | `medisync/procurement.py` | Computes 95% service-level safety stock ($1.645 \cdot \sigma \cdot \sqrt{\text{lead time}}$), reorder points, transfer-offset effective stock, target coverage order quantities, and urgency tiers. |
| **Explainable AI Decision Intelligence** | `medisync/insights.py` | Generates **Why / Affected / Recommended Action** cards directly from verified metrics plus an interactive Supply Copilot (deterministic engine with optional `GEMINI_API_KEY` synthesis). |
| **What-If Resilience Simulator** | `medisync/simulator.py` | Stress-tests demand surges (`-30%` to `+150%`), supplier delays (`0–30 days`), and emergency transit limits to quantify new lead-time breaches. |
| **Input Security & Sanitization** | `medisync/security.py` | Enforces 2 MB CSV upload cap, strict schema/type/non-negative bounds, HTML escaping (`html.escape`), and spreadsheet formula-injection sanitization on CSV exports. |

## 3. How the Solution Works
1. **Load Network State**: Uses reproducible simulated supply data by default (`seed=42`) or validates a user-uploaded CSV in `Medicine Inventory`.
2. **Analyze & Forecast**: Runs `compute_stockout_forecasts` over 90-day consumption history and feeds trend-adjusted demand into `analyze_expiry_risk`, `generate_redistribution_plan`, and `compute_procurement_plan`.
3. **Act & Simulate**:
   - **Overview**: KPI snapshot, facility health bar chart, geospatial network map, and priority queue.
   - **Medicine Inventory**: Search, Category/Stock/Facility/Expiry filters, Add Stock drawer, large white inventory ledger with pill badges, CSV upload, and report export.
   - **Stockout Forecasting**: Interactive 90-day consumption history + 30-day uncertainty fan chart.
   - **Expiry Intelligence**: Adjustable horizon slider, FEFO ranking, and wastage value-at-risk breakdown.
   - **Redistribution Centre**: Transit & shelf-life constraint sliders with simulated authorization tracking.
   - **Procurement Planning**: Transfer-aware order quantities and exportable Purchase Order CSV.
   - **AI Insights**: Transparent root-cause cards + interactive Supply Copilot.
   - **What-if Simulator**: Interactive shock testing for outbreaks and supply-chain delays.
   - **Settings**: Configurable facility scope, risk/expiry/transit thresholds, and session reset controls.
   - **Challenge Alignment**: In-app explanation of how each published challenge requirement is addressed and where to see it.

## 4. Challenge Requirement Coverage

| Hackathon requirement | CuraFlow implementation | Where to review it |
| :--- | :--- | :--- |
| Predict medicine stockouts before they happen | Historical-demand forecast, trend signal, conservative demand bound, lead-time breach, and projected stock trajectory | `medisync/forecasting.py`; **Stockout Forecasting** |
| Identify expiry risk and reduce wastage | FEFO batch ranking, forecast-based expected consumption, excess units and value at risk | `medisync/expiry.py`; **Expiry Intelligence** |
| Recommend transfers between facilities | Matches facility deficits to donor batches with surplus, expiry, cold-chain, shelf-life, and transport checks | `medisync/redistribution.py`; **Redistribution Centre** |
| Plan procurement using demand, stock and lead time | Service-level safety stock, reorder point, transfer offsets, target coverage and order quantity | `medisync/procurement.py`; **Procurement Planning** |
| Explain risks and recommended actions | Rule-based Why / Affected / Recommended Action cards; optional Gemini wording with deterministic fallback | `medisync/insights.py`; **AI Insights** |
| Demonstrate with digital, historical and simulated supply data | Reproducible five-facility network and 90-day consumption history; optional validated inventory CSV | `medisync/data_generator.py`; **Overview** and **Medicine Inventory** |

### Suggested live demo

1. Open **Overview** and explain the simulated network and highest-priority risks.
2. Open **Stockout Forecasting** to show consumption history, projected stock depletion and lead-time breaches.
3. Open **Expiry Intelligence** to show FEFO ranking and potential wastage.
4. Open **Redistribution Centre** to show how transfer proposals respect donor buffers, expiry, cold-chain and transit limits. Approvals are simulated only.
5. Open **Procurement Planning** and **AI Insights** to connect transfer-aware orders with explainable actions.
6. Open **What-if Simulator** to demonstrate how a demand or supplier shock changes the risk picture.

All sample network data is synthetic. Recommendations are decision support and require authorized pharmacist/logistics review before real-world use.

## 5. Accessibility

- Main navigation and inventory filters have visible labels for clearer keyboard and screen-reader use.
- Keyboard focus has a visible outline, and status indicators use text labels in addition to color.
- Charts include descriptions; the facility map also has a companion data table for non-visual access to facility counts and stock totals.
- UI text uses a darker muted color to improve contrast on light backgrounds.

## 6. Assumptions & Limitations
- **Simulated Data**: Facility locations, stock quantities, demand series, unit costs (₹), and supplier lead times are synthetic and reproducible; no patient records or PII are used.
- **Transport Model**: Road distances apply a `1.25×` multiplier to Haversine coordinates with `32 km/h` average speed and `2h` dispatch handling overhead.
- **Clinical Governance**: Redistribution approvals and procurement quantities are decision-support estimates only and require authorized pharmacist/logistics verification before real-world execution.

## 7. Run Locally & Run Tests

```bash
# 1. Install dependencies (Python 3.10+)
pip install -r requirements.txt

# 2. Run automated unit & Streamlit AppTest smoke suite
python -m unittest discover -s tests -v
# (or with pytest)
pytest -v

# 3. Launch dashboard
streamlit run app.py
```

Optional: set `GEMINI_API_KEY` in your environment to enable Gemini-backed natural-language synthesis inside the Supply Copilot (never commit API keys; falls back automatically to the deterministic rule engine).

## 8. Deploy to Google Cloud Run

```bash
# Build and deploy directly from source using the included Dockerfile
gcloud run deploy curaflow \
  --source . \
  --platform managed \
  --region asia-south1 \
  --allow-unauthenticated
```

The included `Dockerfile` runs as a non-root user (`appuser`), listens on `${PORT:-8080}`, and exposes Streamlit's `/_stcore/health` check.

## 9. Repository Compliance Checklist
- Public GitHub repository with a single branch (`main`).
- Repository size well under 10 MB (no virtual environments, datasets, or binary artifacts committed).
- Complete source code, unit/UI tests, `Dockerfile`, and documentation included.

### Hackathon submission checklist
- Confirm the GitHub repository is public and contains only one branch, as required by the event resources.
- Keep the repository under the event's 10 MB limit; this project is designed to use generated sample data instead of committed datasets.
- Review the event's maximum of two submission attempts before changing or resubmitting the entry.
