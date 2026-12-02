"""Configuration de l'Agent 2 (M4 inter-marchés). Aucun entraînement ; aucun secret dans Git."""
from __future__ import annotations
from dataclasses import dataclass
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GT_DEFAULT = ROOT/'M2/data/collecte_gt150/GT150_TECH_20261201T115640Z/csv/02_M3_M4_SERIES_94MOIS_TECH_PASS.csv'
GT_SHA = 'c52ad6010a4854543a217005af00c1e66829b7e5e776245da76e1fa97d751c13'
AS_OF_MAX = '2026-10'


@dataclass(frozen=True)
class Settings:
    gt: Path
    qwen_provider: str      # ollama | modelstudio | disabled
    qwen_model: str
    qwen_base_url: str
    qwen_api_key: str
    allow_external: bool
    llm_timeout_s: float
    env: str
    api_key: str

    @classmethod
    def from_env(cls):
        e = os.environ.get
        return cls(gt=Path(e('SILLAGE_GT_CSV', str(GT_DEFAULT))).expanduser().resolve(),
                   qwen_provider=e('SILLAGE_QWEN_PROVIDER', 'ollama').lower(),
                   qwen_model=e('SILLAGE_QWEN_MODEL', 'qwen3.5:4b'),
                   qwen_base_url=e('SILLAGE_QWEN_BASE_URL', 'http://127.0.0.1:11434/v1').rstrip('/'),
                   qwen_api_key=e('SILLAGE_QWEN_API_KEY', 'ollama'),
                   allow_external=e('SILLAGE_ALLOW_EXTERNAL_DOCUMENTS', 'false').lower() == 'true',
                   llm_timeout_s=float(e('SILLAGE_AGENT2_LLM_TIMEOUT', '240')),
                   env=e('SILLAGE_ENV', 'development').lower(),
                   api_key=e('SILLAGE_AGENT2_API_KEY', ''))
