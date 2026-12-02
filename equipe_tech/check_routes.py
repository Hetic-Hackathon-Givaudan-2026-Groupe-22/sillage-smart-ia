"""Smoke check local : routes disponibles dans l'exemple API unique."""
from equipe_tech.api_unique_example import app
expected={'/v1/agent1/run','/v1/agent3/report'}
actual={r.path for r in app.routes}
assert expected <= actual, f'Missing routes: {expected-actual}'
assert '/v1/agent2/analyze' not in actual, 'M4 declared without actual implementation'
print('SILLAGE_ONE_FASTAPI_ROUTES_OK',sorted(x for x in actual if x.startswith('/v1/')))
