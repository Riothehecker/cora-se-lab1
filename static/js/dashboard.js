/* CORA dashboard script. The full intake, analysis and results flow is added in step 5. */

(async function checkService() {
  const status = document.getElementById("service-status");
  if (!status) return;

  try {
    const response = await fetch("/api/health", { headers: { Accept: "application/json" } });
    const payload = await response.json();
    if (!response.ok || !payload.ok) throw new Error("Unhealthy response");

    status.textContent = "Server connected";
    status.dataset.state = "ok";
  } catch (error) {
    status.textContent = "Server unreachable";
    status.dataset.state = "error";
  }
})();
