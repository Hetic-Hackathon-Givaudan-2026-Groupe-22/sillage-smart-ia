"""Une seule FastAPI. M4 est charge des qu'il est disponible et conforme au contrat APIRouter.

Ce fichier sert a la recette de developpement. L'API globale doit ensuite respecter
le contrat NestJS / OpenAPI de l'equipe, sans changer les endpoints existants.
"""
from __future__ import annotations
import importlib
import os
from fastapi import FastAPI
from agent1_release.router import router as agent1_router
from agent3_m5.router import router as agent3_router

app = FastAPI(title='SILLAGE - API IA unifiee', version='0.3.0-hackathon')
app.include_router(agent1_router)
app.include_router(agent3_router)

_AGENT2_ERROR = None
_AGENT2_OK = False
try:
    module_name, router_name = os.getenv('SILLAGE_AGENT2_ROUTER','agent2_m4.router:router').rsplit(':',1)
    m4module=importlib.import_module(module_name)
    agent2_router=getattr(m4module,router_name)
    app.include_router(agent2_router)
    _AGENT2_OK = True
except (ModuleNotFoundError,AttributeError) as e:
    _AGENT2_ERROR = type(e).__name__
    if os.getenv('SILLAGE_REQUIRE_AGENT2','false').lower()=='true':
        raise RuntimeError('Agent2 M4 manquant ou routeur incorrect; livraison 3 agents impossible') from e

@app.get('/health')
def global_health():
    return {'service':'SILLAGE_SINGLE_FASTAPI','agent1_mounted':True,
        'agent2_mounted':_AGENT2_OK,'agent3_mounted':True,
        'agent2_missing_reason':_AGENT2_ERROR,
        'all_three_agents_mounted':_AGENT2_OK,
        'is_full_orchestration_tested':False,
        'note':'Routeurs montes seulement; orchestration NestJS/Tech a valider separement.'}
