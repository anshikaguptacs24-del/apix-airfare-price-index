# APIx — Airfare Price Index (India)

A small, locally runnable dashboard prototype for exploring domestic airfare trends. It includes a Python HTTP server, a SQLite store, route and source filters, daily/weekly/monthly charts, route comparison, lead-time analysis, and a simulated airline-API dataset.

> **Simulation notice:** the 365-day dataset is generated for demonstration. It is not connected to airline or OTA systems and must not be represented as real fare observations. Festival, holiday, seasonal, route, and booking-window effects are programmed assumptions.

## Run locally (Windows)

1. Install Python 3.9 or later. No third-party Python packages are required.
2. Double-click `run.bat`, or run `python app.py` in this folder.
3. Open <http://127.0.0.1:8765>.
4. Keep the terminal window open while using the site. Press `Ctrl+C` there to stop the server.

On first run the app creates `apix.db` and seeds 29,200 observations across 365 days, four routes, four simulated sources, and five booking windows. The database is local and ignored by Git; a fresh clone will create its own dataset when launched.

## Dashboard views

- **Dashboard:** index, average fare, quote count, filters, and interactive trend chart.
- **Route explorer:** compares average fares and quote counts by route.
- **Lead time analysis:** compares fares across T+1, T+7, T+15, T+30, and T+45 booking windows.
- **Collection health:** reports local API/database status.
- **Methodology:** describes the prototype index calculation and data limitations.

## API endpoints

- `GET /api/health` — local service and row count.
- `GET /api/dashboard?route=DEL-BOM&source=airline&days=365&frequency=daily` — dashboard data.
- Supported routes: `DEL-BOM`, `BLR-DEL`, `BOM-GOI`, `HYD-MAA`; source types: `airline`, `ota`; frequencies: `daily`, `weekly`, `monthly`.

## Project layout

- `app.py` — standard-library server, SQLite setup, synthetic dataset, and JSON API.
- `index.html` — dashboard layout.
- `styles.css` — responsive styling.
- `app.js` — filters, navigation, chart rendering, and tooltips.
- `run.bat` — Windows launcher.

## Real data

To turn this into a real airfare index, replace the simulator with a permitted airline, OTA, or licensed data feed. Confirm that the provider allows scheduled collection and storage for index calculations, then record source, route, travel date, observation time, fare components, and booking window. Do not add credentials to source files; use environment variables or a local `.env` file, which Git ignores.
