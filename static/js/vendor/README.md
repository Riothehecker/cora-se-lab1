# Chart.js local fallback

- **Library:** Chart.js 4.4.7 (UMD build, minified)
- **Source:** https://cdn.jsdelivr.net/npm/chart.js@4.4.7/dist/chart.umd.min.js
- **SHA-256:** `206b6e8bb00fc7bba2c7ee80ca41db3e9e05ba7be0aa35abeba9cfd5357f5d0e`
- **License:** MIT (https://github.com/chartjs/Chart.js/blob/master/LICENSE.md)
- **Why it is here:** `static/js/dashboard.js` loads the pinned jsDelivr CDN URL first and loads this copy only if the CDN fails or times out, so charts still render with no internet after setup.
- **Updating:** replace this file and the CDN version + `data-chart-cdn` URL in `templates/index.html` together; never use `@latest`.
