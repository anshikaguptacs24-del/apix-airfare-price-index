# APIx — Airfare Price Index (India)

A small, locally runnable APIx prototype for exploring domestic airfare trends. It includes a Python HTTP server, a SQLite store, route and source filters, daily/weekly/monthly charts, a route-by-booking-window heatmap, a lead-time fare curve, configurable route weights, a DGCA CSV back-test workflow, and a simulated airline-API dataset.

> **Simulation notice:** the 365-day dataset is generated for demonstration. It is not connected to airline or OTA systems and must not be represented as real fare observations. Festival, holiday, seasonal, route, and booking-window effects are programmed assumptions.

## Run locally (Windows)

1. Install Python 3.9 or later. No third-party Python packages are required.
2. Double-click `run.bat`, or run `python app.py` in this folder.
3. Open <http://127.0.0.1:8765>.
4. Keep the terminal window open while using the site. Press `Ctrl+C` there to stop the server.

On first run the app creates `apix.db` and seeds 29,200 observations across 365 days, four routes, four simulated sources, and five booking windows. The database is local and ignored by Git; a fresh clone will create its own dataset when launched.

## Dashboard views

- **Dashboard:** index, average fare, quote count, filters, and interactive trend chart.
- **Route explorer:** compares average fares and quote counts, plus a route-by-booking-window heatmap.
- **Lead time analysis:** an interactive average-fare curve for T−45, T−30, T−15, T−7 and T−1. This is a fare pattern, not a formal elasticity estimate because demand/booking-volume data is unavailable.
- **DGCA back-test:** imports a user-supplied monthly reference CSV (`month,route_id,average_fare`) and compares overlapping months. No DGCA file is bundled; comparisons against the simulated APIx series are for workflow demonstration only.
- **Routes & weights:** saves route shares to SQLite and uses them for the all-routes weighted index. Default shares are illustrative, not official DGCA traffic weights.
- **Collection health:** reports local API/database status and clearly indicates that live sources and scheduled scrape jobs are not configured.
- **Methodology:** explains the weighted prototype index calculation and data limitations.

## API endpoints

- `GET /api/health` — local service and row count.
- `GET /api/dashboard?route=DEL-BOM&source=airline&days=365&frequency=daily` — dashboard data.
- `GET /api/config/weights` and `POST /api/config/weights` — read or save the route basket weights (must total 100%).
- `GET /api/backtest?route=DEL-BOM` — compare overlapping months with imported DGCA reference rows.
- `POST /api/dgca/import` — import CSV columns `month,route_id,average_fare`.
- `GET /api/template.csv` and `POST /api/import` — fare observation CSV template and local import endpoint.
- Supported routes: `DEL-BOM`, `BLR-DEL`, `BOM-GOI`, `HYD-MAA`; source types: `airline`, `ota`; frequencies: `daily`, `weekly`, `monthly`.

## Project layout

- `app.py` — standard-library server, SQLite setup, synthetic dataset, and JSON API.
- `index.html` — dashboard layout.
- `styles.css` — responsive styling.
- `app.js` — filters, navigation, chart rendering, and tooltips.
- `run.bat` — Windows launcher.

## Real data

This prototype has no airline/OTA scraper, scheduler, proxy manager, or live source connection. To turn it into a real airfare index, first obtain an API or licensed feed that permits scheduled collection and storage; then implement source-specific adapters, compliance/rate-limit handling, retries, and collection monitoring. Import official DGCA reference data before treating back-test values as meaningful. Do not add credentials to source files; use environment variables or a local `.env` file, which Git ignores.
