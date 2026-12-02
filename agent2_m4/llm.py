"""Rédaction par Qwen3.5 de l'analyse inter-marchés, à partir des SEULES preuves M4 calculées.

Qwen rédige ; il ne décide rien et n'est pas une source de faits. Chaque réponse est contrôlée :
citations [E1]… existantes, mois et nombres présents dans les preuves, couples pays ↔ mois exacts,
aucune affirmation causale. Une relance si échec, sinon repli sur le texte déterministe.
"""
from __future__ import annotations
import json
import re
import time

import httpx

from .engine import PAYS
from .settings import Settings

SYSTEM = """Tu rédiges l'analyse inter-marchés du projet Sillage (veille des tendances alimentaires pour Givaudan).
Règles obligatoires :
1. Utilise UNIQUEMENT les preuves fournies [E1], [E2]… ; aucune connaissance extérieure.
2. Après chaque phrase factuelle, cite la ou les preuves entre crochets, ex. [E1].
3. Recopie les mois (AAAA-MM) et les nombres exactement ; garde chaque mois avec le pays de SA preuve.
4. N'affirme JAMAIS une causalité : pas de « cause », « provoque », « entraîne », « grâce à », « parce que ».
   Parle de « signal observé plus tôt », « candidat meneur », « décalage observé ».
5. S'il n'y a pas de candidat meneur (pays ex æquo), dis-le ; n'en invente pas et n'interprète pas l'ex æquo.
6. Deux méthodes distinctes : le « décalage du premier signal » (mois calendaires entre deux dates AAAA-MM) et le
   « lag de corrélation » (indicatif). Ne les mélange jamais dans une même phrase ; une phrase sur une corrélation
   ne contient aucune date AAAA-MM.
7. Écris les nombres en chiffres et les dates au format AAAA-MM. Cite les preuves [E1], [E2]… et les limites [L1], [L2]… ;
   aucune autre forme de citation.
8. Termine par une ligne « Limites : » reprenant une limite fournie, citée [L1], [L2]…
9. Français, 4 à 7 phrases, sans titre ni liste."""

RETRY = ("Ta réponse ne respecte pas les règles : {p}. Réécris-la en citant [E1], [E2]… après chaque phrase, "
         "avec uniquement les mois et nombres des preuves, chaque mois avec son pays, et sans causalité.")

CAUSAL = re.compile(r"\b(cause[nst]?|caus[ée]e?s?|provoqu\w*|entra[iî]n\w*|gr[aâ]ce [aà]|parce qu|à l'origine|"
                    r"influenc\w*|impuls\w*|d[ée]clench\w*|coordonn\w*)\b", re.I)
CITE = re.compile(r"\[([EL]\d+)\]")
MONTH = re.compile(r"\b(20\d{2})-(0[1-9]|1[0-2])\b")
NUM = re.compile(r"(?<![\w.-])-?\d+(?:[.,]\d+)?(?![\w-])")
THINK = re.compile(r"<think>.*?</think>", re.S)
BRACKET = re.compile(r"\[([^\]]{1,40})\]")
WORDNUM = {'un': 1, 'une': 1, 'deux': 2, 'trois': 3, 'quatre': 4, 'cinq': 5, 'six': 6, 'sept': 7, 'huit': 8,
           'neuf': 9, 'dix': 10, 'onze': 11, 'douze': 12, 'treize': 13, 'quatorze': 14, 'quinze': 15, 'seize': 16,
           'vingt': 20, 'trente': 30, 'quarante': 40, 'cinquante': 50, 'soixante': 60}
WORDNUM_RE = re.compile(r"\b(" + "|".join(WORDNUM) + r")\s+(mois|ans?|points?|pays|marchés|variations)\b", re.I)
COUNTRY_RE = {c: re.compile(rf"\b({c}|{re.escape(n)})\b", re.I) for c, n in PAYS.items()}


MOIS = {'janvier': 1, 'février': 2, 'fevrier': 2, 'mars': 3, 'avril': 4, 'mai': 5, 'juin': 6, 'juillet': 7,
        'août': 8, 'aout': 8, 'septembre': 9, 'octobre': 10, 'novembre': 11, 'décembre': 12, 'decembre': 12}
MOIS_RE = re.compile(r"\b(" + "|".join(MOIS) + r")\s+(20\d{2})\b", re.I)


def normalize_months(text: str) -> str:
    """« juin 2024 » -> « 2024-06 » pour que les contrôles de dates s'appliquent aussi aux mois en lettres."""
    return MOIS_RE.sub(lambda m: f"{m.group(2)}-{MOIS[m.group(1).lower()]:02d}", text)


def context(result: dict) -> str:
    lines = [f"[{e['id']}] {e['text']}" for e in result['evidence']]
    lead = result['lead_market_candidate']
    lines.append(f"Candidat meneur : {lead['market'] + ' (' + lead['first_signal_month'] + ')' if lead else 'aucun'}.")
    lines += [f"[L{i}] Limite : {l}" for i, l in enumerate(result['limitations'], 1)]
    return (f"Aliment : {result['topic_id']} ; date d'analyse (as-of) : {result['as_of_month']} ; "
            f"marchés analysés ({len(result['markets_analyzed'])}) : {', '.join(result['markets_analyzed'])}.\n"
            + "\n".join(lines))


def check(text: str, result: dict) -> list[str]:
    ev = {e['id']: e for e in result['evidence']}
    ev.update({f"L{i}": l for i, l in enumerate(result['limitations'], 1)})
    text = normalize_months(text)
    src = context(result)
    problems = []
    cites = CITE.findall(text)
    if not [c for c in cites if c.startswith('E')]:
        problems.append('aucune citation de preuve [Ex]')
    bad = sorted({c for c in cites if c not in ev})
    if bad:
        problems.append(f"citations inexistantes {bad}")
    allowed_months = set(MONTH.findall(src))
    for m in set(MONTH.findall(text)) - allowed_months:
        problems.append(f"mois absent des preuves {m[0]}-{m[1]}")
    src_nums = {n.replace(',', '.') for n in NUM.findall(MONTH.sub(' ', src))}
    for n in NUM.findall(MONTH.sub(' ', CITE.sub(' ', text))):
        if n.replace(',', '.') not in src_nums:
            problems.append(f"nombre absent des preuves {n}")
    for b in BRACKET.findall(text):
        if not re.fullmatch(r"[EL]\d+(\s*,\s*[EL]\d+)*", b.strip()):
            problems.append(f"citation non autorisée [{b}]")
    for w, _unit in WORDNUM_RE.findall(text):
        if str(WORDNUM[w.lower()]) not in src_nums:
            problems.append(f"nombre absent des preuves « {w} »")
    corr_ids = {e['id'] for e in result['evidence'] if e['type'] == 'lagged_correlation'}
    pair = {(e['market'], e['month']) for e in result['evidence'] if e['month']}
    for sent in re.split(r"(?<=[.!?])\s+", text):
        months = {f"{a}-{b}" for a, b in MONTH.findall(sent)}
        ctry = [c for c, rx in COUNTRY_RE.items() if rx.search(sent)]
        if len(months) == 1 and len(ctry) == 1 and (ctry[0], next(iter(months))) not in pair:
            problems.append(f"mois {next(iter(months))} associé à tort à {ctry[0]}")
        if months and (set(CITE.findall(sent)) & corr_ids or re.search(r"corr[ée]lation", sent, re.I)):
            problems.append("corrélation mélangée avec une date de premier signal dans la même phrase")
    lead = result.get('lead_market_candidate')
    if lead is not None:
        says_stable = re.search(r"(?<!non )(?<!pas )\b(meneur|candidat)\s+(meneur\s+)?stable\b|\bstable selon\b", text, re.I)
        says_unstable = re.search(r"\b(instable|non stable|pas stable|n'est (pas )?stable|change selon le seuil)\b", text, re.I)
        if not lead['stable_across_thresholds'] and says_stable:
            problems.append("meneur présenté comme stable alors qu'il change selon le seuil")
        if lead['stable_across_thresholds'] and says_unstable and not says_stable:
            problems.append("meneur présenté comme instable alors qu'il est stable sur les 3 seuils")
    if CAUSAL.search(text):
        problems.append(f"causalité affirmée (« {CAUSAL.search(text).group(0)} »)")
    return sorted(set(problems))


def deterministic(result: dict) -> str:
    lead = result['lead_market_candidate']
    parts = [e['text'] + f" [{e['id']}]" for e in result['evidence'] if e['type'] != 'lagged_correlation']
    head = (f"Candidat meneur : {PAYS[lead['market']]} ({lead['market']}), premier signal {lead['first_signal_month']}, "
            f"sans causalité démontrée." if lead else "Aucun candidat meneur unique.")
    return " ".join([head] + parts + [f"Limites : {result['limitations'][0]} [L1]"])


def _call(cfg: Settings, messages: list[dict]) -> str:
    if cfg.qwen_provider == 'ollama':
        root = cfg.qwen_base_url.removesuffix('/v1')
        r = httpx.post(f"{root}/api/chat", timeout=cfg.llm_timeout_s, json={
            'model': cfg.qwen_model, 'messages': messages, 'stream': False, 'think': False,
            'options': {'temperature': 0.1, 'num_ctx': 8192}})
        r.raise_for_status()
        out = r.json()['message']['content']
    elif cfg.qwen_provider == 'modelstudio':
        if not cfg.allow_external:
            raise PermissionError('SILLAGE_ALLOW_EXTERNAL_DOCUMENTS=true requis pour un Qwen hébergé')
        r = httpx.post(f"{cfg.qwen_base_url}/chat/completions", timeout=cfg.llm_timeout_s,
                       headers={'Authorization': f'Bearer {cfg.qwen_api_key}'},
                       json={'model': cfg.qwen_model, 'messages': messages, 'temperature': 0.1})
        r.raise_for_status()
        out = r.json()['choices'][0]['message']['content']
    else:
        raise RuntimeError('Qwen désactivé (SILLAGE_QWEN_PROVIDER=disabled)')
    return THINK.sub('', out).strip()


def explain(result: dict, question: str = '') -> dict:
    cfg = Settings.from_env()
    user = context(result) + (f"\n\nQuestion de l'analyste : {question}" if question else
                              "\n\nRédige l'analyse inter-marchés.")
    messages = [{'role': 'system', 'content': SYSTEM}, {'role': 'user', 'content': user}]
    t0, calls = time.time(), 0
    try:
        text = _call(cfg, messages); calls += 1
        problems = check(text, result)
        if problems:
            messages += [{'role': 'assistant', 'content': text},
                         {'role': 'user', 'content': RETRY.format(p='; '.join(problems))}]
            text = _call(cfg, messages); calls += 1
            problems = check(text, result)
    except Exception as exc:  # Ollama éteint, modèle absent, refus de transfert externe…
        return {'llm_used': False, 'model': cfg.qwen_model, 'text': deterministic(result),
                'reason': f'{type(exc).__name__}: {exc}', 'llm_calls': calls,
                'seconds': round(time.time() - t0, 1)}
    if problems:
        return {'llm_used': False, 'model': cfg.qwen_model, 'text': deterministic(result),
                'reason': 'réponse Qwen rejetée par les contrôles : ' + '; '.join(problems),
                'rejected_text': text, 'llm_calls': calls, 'seconds': round(time.time() - t0, 1)}
    return {'llm_used': True, 'model': cfg.qwen_model, 'text': text, 'citations': sorted(set(CITE.findall(text))),
            'checks': 'citations, mois, nombres, couples pays-mois, absence de causalité : OK',
            'llm_calls': calls, 'seconds': round(time.time() - t0, 1),
            'warning': 'Texte rédigé par un LLM à partir des preuves M4 : relecture humaine requise.'}
