# Demo real archived outputs; no LLM, no undocumented sources
curl -s -X POST http://127.0.0.1:8000/v1/agent1/demo/analyze \
  -H 'Content-Type: application/json' \
  -d '{"topic_id":"matcha","country_iso2":"FR","as_of_month":"2026-10"}'

# Authenticated dynamic run with existing M1 detector export on the host:
# curl -s -X POST http://127.0.0.1:8000/v1/agent1/run \
#   -H 'Content-Type: application/json' -H "X-Sillage-Api-Key: $SILLAGE_AGENT1_API_KEY" \
#   -d '{"as_of_month":"2026-10","use_llm":false}'
