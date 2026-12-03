# Deployment preparation — private local runtime first

Do not publish model weights, source documents, secrets, or the local asset archive
without authorization. The Git repository alone is insufficient for full inference.

1. On the existing working machine: run
   `py -3.12 agent1_release/scripts/preflight.py --strict`
   and `py -3.12 -m pip check`.
2. Record the local environment versions with `py -3.12 -m pip freeze`.
   Inspect the output before sharing; do not commit secrets or local paths.
3. For an authorized private transfer, use the existing
   `scripts/runtime_assets.py pack` and `restore --bundle PATH`.
   These scripts refuse to overwrite differing files. This bundle does not
   necessarily contain all M4/M5 stores or the operational SQLite databases.
   Inventory these separately, including rights and SHA-256, before any transfer.
4. On the target, install the compatible requirements in a fresh Python 3.12
   environment, restore authorized assets, run strict preflight, then start
   `python -m uvicorn sillage_api:app --host 127.0.0.1 --port 8765`.
   Test health, discovery, latest and analyze on a known real concept.
5. For frontend integration, use a server-side HTTPS proxy to the single backend.
   Do not embed API keys in browser code. Public exposure needs explicit access
   control, CORS/proxy design, resource limits and a persistent storage plan.
   The existing Agent 1 Dockerfile is not a full three-agent deployment image.
6. Qwen qualification is optional; use the existing local Ollama provider.
   Set SILLAGE_QWEN_PROVIDER=ollama and SILLAGE_QWEN_MODEL to an installed model.
   POST /v1/sillage/discovery/qualify?market=FR&title=... accepts an existing
   collected title. Its output is a hypothesis, never a validated prediction.
   Keep the service private; the route is disabled unless explicitly enabled.
7. Do not enable historical browser fetching after HTTP 429 until authorized
   access is available. The latest validated historical release remains the
   reference. No new training is required.

No cloud deployment or free-host capacity has been demonstrated.
