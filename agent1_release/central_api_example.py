"""One FastAPI, multiple agent routers. Team should use its existing central app."""
from fastapi import FastAPI
from .settings import Settings
from .router import router as agent1_router

prod=Settings.from_env().env=='production'
app=FastAPI(title='SILLAGE - API IA unifiée',version='0.1.0',
 docs_url=None if prod else '/docs',openapi_url=None if prod else '/openapi.json',
 description='Example app running Agent 1; Agents 2 and 3 will be mounted by the technical team.')
app.include_router(agent1_router)

@app.get('/health')
def health():
    return {'status':'ok','api_instances':1,'available_agents':['agent1'],
            'note':'Agent 2 and Agent 3 routers are separate team deliverables'}
