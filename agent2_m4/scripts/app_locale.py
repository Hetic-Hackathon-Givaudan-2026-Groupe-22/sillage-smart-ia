"""Recette LOCALE uniquement : une FastAPI de test avec le seul routeur Agent 2.
En production, la Tech ajoute `agent2_m4.router` dans l'UNIQUE application de l'équipe.

    py -3.12 -m uvicorn agent2_m4.scripts.app_locale:app --port 8000   →  http://127.0.0.1:8000/docs
"""
from fastapi import FastAPI

from agent2_m4.router import router

app = FastAPI(title='SILLAGE — recette locale Agent 2 (M4)', version='0.1.0')
app.include_router(router)
