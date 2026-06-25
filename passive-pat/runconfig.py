"""passive-pat run configuration.

Loads / validates ``~/.hermes/passive-pat/run.config.json`` and falls back to
sensible defaults when it is absent or partial. The guard, the workflows, and
the tools all read their bounds from here so behaviour is config-driven (mode,
budget, caps, score floors, search terms, the 4 gig definitions).

Public API:
  config_path()                 -> Path
  default_config()              -> dict          a complete, valid config
  load_config(force=False)      -> RunConfig     cached load+validate+merge
  RunConfig                       dataclass with typed accessors

RunConfig fields the rest of the plugin relies on:
  mission: str
  mode: "read" | "execute"        ("read" = rehearsal: guard blocks real sends)
  budget_usd: float               total spend ceiling for the run
  fit_min: float = 75             opportunity fit floor (block applies below)
  risk_max: float = 35            opportunity risk ceiling (block above)
  caps: dict                      per-run / daily limits + anti-spam pacing
  search_terms: list[str]         Fiverr search seeds for W1
  gigs: list[dict]                the 4 gig definitions for W2
  forbidden_categories: list[str] regulated/forbidden buyer categories (W3)
  price_floor_usd: float          minimum custom-offer / package price
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

from . import store

VALID_MODES = ("read", "execute")

# --------------------------------------------------------------------------- #
# Defaults (a complete, runnable config when run.config.json is absent)
# --------------------------------------------------------------------------- #
DEFAULT_FORBIDDEN_CATEGORIES: List[str] = [
    "regulated_legal",
    "medical",
    "financial_advice",
    "adult",
    "gambling",
    "payday_loans",
]

DEFAULT_SEARCH_TERMS: List[str] = [
    "ai agent",
    "process automation",
    "python automation script",
    "web scraping automation",
    "workflow automation",
    "data cleaning csv",
    "zapier make automation",
    "custom chatbot",
]

# The 4 OWN gigs (provisional per plan §2/§9 — confirm before publishing).
DEFAULT_GIGS: List[Dict[str, Any]] = [
    {
        "slug": "custom-ai-agent",
        "title": "I will build a custom AI agent that does real work end to end",
        "category": "Programming & Tech",
        "subcategory": "AI Development",
        "tags": ["ai agent", "automation", "python", "llm", "workflow"],
        "packages": [
            {"name": "Basic", "price_usd": 75, "delivery_days": 3,
             "scope": "Single-task agent + setup README + run-proof."},
            {"name": "Standard", "price_usd": 200, "delivery_days": 5,
             "scope": "Multi-step agent, validated in a sandbox, with docs."},
            {"name": "Premium", "price_usd": 500, "delivery_days": 7,
             "scope": "Agent + integrations + monitoring + handoff package."},
        ],
        "requirements": [
            "Describe the manual process you want automated (inputs, trigger, steps, output).",
            "Share any sample input files.",
            "What does a correct result look like (success criteria)?",
        ],
    },
    {
        "slug": "workflow-automation",
        "title": "I will automate your end to end workflow with a runnable script",
        "category": "Programming & Tech",
        "subcategory": "Automation",
        "tags": ["workflow automation", "python", "api integration", "no code", "scripting"],
        "packages": [
            {"name": "Basic", "price_usd": 60, "delivery_days": 2,
             "scope": "One workflow automated + README."},
            {"name": "Standard", "price_usd": 175, "delivery_days": 4,
             "scope": "Multi-step workflow + validation run + docs."},
            {"name": "Premium", "price_usd": 450, "delivery_days": 7,
             "scope": "Complex workflow + error handling + monitoring."},
        ],
        "requirements": [
            "Describe the workflow step by step.",
            "Which tools/apps are involved?",
            "Share sample inputs and the expected output.",
        ],
    },
    {
        "slug": "process-to-script",
        "title": "I will convert your manual process into a runnable automation",
        "category": "Programming & Tech",
        "subcategory": "Scripts & Utilities",
        "tags": ["python script", "automation", "data processing", "csv", "utility"],
        "packages": [
            {"name": "Basic", "price_usd": 50, "delivery_days": 2,
             "scope": "Single script + README + sample run."},
            {"name": "Standard", "price_usd": 150, "delivery_days": 3,
             "scope": "Script + tests + validation on your real inputs."},
            {"name": "Premium", "price_usd": 350, "delivery_days": 5,
             "scope": "Robust tool + CLI + docs + run-proof."},
        ],
        "requirements": [
            "Walk me through the manual steps you do today.",
            "Share a representative input file.",
            "Describe the output you need.",
        ],
    },
    {
        "slug": "monitoring-agent",
        "title": "I will build a monitoring and alerting agent for your data or site",
        "category": "Programming & Tech",
        "subcategory": "Automation",
        "tags": ["monitoring", "alerting", "automation", "python", "agent"],
        "packages": [
            {"name": "Basic", "price_usd": 80, "delivery_days": 3,
             "scope": "Single monitor + alert channel + README."},
            {"name": "Standard", "price_usd": 225, "delivery_days": 5,
             "scope": "Multi-source monitor + dashboards + validation."},
            {"name": "Premium", "price_usd": 500, "delivery_days": 7,
             "scope": "Full monitoring agent + escalation logic + docs."},
        ],
        "requirements": [
            "What do you want monitored, and how often?",
            "Where should alerts go (channel)?",
            "What thresholds define a problem?",
        ],
    },
]


def default_config() -> Dict[str, Any]:
    """A complete, valid config used when run.config.json is missing/partial."""
    return {
        "mission": (
            "Operate as an autonomous Fiverr gig operator in the AI-agent / "
            "process-automation niche: find demand, run 4 own gigs, apply to "
            "matched opportunities, win clients, build + validate automations in "
            "a Modal sandbox, and hand over working packages."
        ),
        "mode": "read",  # safe default: rehearsal. Flip to "execute" to arm.
        "budget_usd": 50.0,
        "fit_min": 75.0,
        "risk_max": 35.0,
        "price_floor_usd": 50.0,
        "forbidden_categories": list(DEFAULT_FORBIDDEN_CATEGORIES),
        "search_terms": list(DEFAULT_SEARCH_TERMS),
        "gigs": [dict(g) for g in DEFAULT_GIGS],
        "caps": {
            "applications_per_run": 25,
            "applications_per_day": 25,
            "offers_per_run": 25,
            "offers_per_day": 25,
            "gigs_total": 4,
            "messages_per_thread_per_day": 3,
            "max_offer_usd": 500.0,
            "min_seconds_between_actions": 20,  # anti-spam human envelope
            "action_jitter_seconds": 12,        # randomised +/- pacing
            "single_tab": True,                 # one browser tab only
        },
        # The CDP browser the human is logged into (do not auto-login).
        "browser": {"cdp_port": 9222, "host": "fiverr.com"},
    }


# --------------------------------------------------------------------------- #
# Validation / merge
# --------------------------------------------------------------------------- #
def config_path() -> Path:
    return store.data_dir() / "run.config.json"


def _deep_merge(base: Dict[str, Any], over: Dict[str, Any]) -> Dict[str, Any]:
    out = dict(base)
    for k, v in (over or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _deep_merge(out[k], v)
        else:
            out[k] = v
    return out


@dataclass
class RunConfig:
    mission: str
    mode: str
    budget_usd: float
    fit_min: float
    risk_max: float
    price_floor_usd: float
    forbidden_categories: List[str]
    search_terms: List[str]
    gigs: List[Dict[str, Any]]
    caps: Dict[str, Any]
    browser: Dict[str, Any] = field(default_factory=dict)
    raw: Dict[str, Any] = field(default_factory=dict)
    source: str = "default"  # "default" | "file" | "file+default"
    warnings: List[str] = field(default_factory=list)

    # convenience accessors -------------------------------------------------- #
    @property
    def is_execute(self) -> bool:
        return self.mode == "execute"

    @property
    def is_read(self) -> bool:
        return self.mode == "read"

    def cap(self, name: str, default: Any = None) -> Any:
        return self.caps.get(name, default)

    @property
    def max_offer_usd(self) -> float:
        try:
            return float(self.caps.get("max_offer_usd", self.budget_usd))
        except (TypeError, ValueError):
            return float(self.budget_usd)

    @property
    def cdp_port(self) -> int:
        try:
            return int(self.browser.get("cdp_port", 9222))
        except (TypeError, ValueError):
            return 9222

    @property
    def fiverr_host(self) -> str:
        return str(self.browser.get("host", "fiverr.com"))

    def to_dict(self) -> Dict[str, Any]:
        return dict(self.raw)


def _coerce(merged: Dict[str, Any]) -> RunConfig:
    warnings: List[str] = []

    mode = str(merged.get("mode", "read")).lower().strip()
    if mode not in VALID_MODES:
        warnings.append(f"invalid mode {mode!r}; defaulting to 'read'")
        mode = "read"

    def _f(key: str, default: float) -> float:
        try:
            return float(merged.get(key, default))
        except (TypeError, ValueError):
            warnings.append(f"{key} not numeric; using {default}")
            return float(default)

    fit_min = _f("fit_min", 75.0)
    risk_max = _f("risk_max", 35.0)
    budget = _f("budget_usd", 50.0)
    price_floor = _f("price_floor_usd", 50.0)

    forbidden = merged.get("forbidden_categories") or DEFAULT_FORBIDDEN_CATEGORIES
    if not isinstance(forbidden, list):
        warnings.append("forbidden_categories not a list; using defaults")
        forbidden = list(DEFAULT_FORBIDDEN_CATEGORIES)

    terms = merged.get("search_terms") or DEFAULT_SEARCH_TERMS
    if not isinstance(terms, list) or not terms:
        warnings.append("search_terms empty/invalid; using defaults")
        terms = list(DEFAULT_SEARCH_TERMS)

    gigs = merged.get("gigs") or DEFAULT_GIGS
    if not isinstance(gigs, list) or not gigs:
        warnings.append("gigs empty/invalid; using defaults")
        gigs = [dict(g) for g in DEFAULT_GIGS]

    caps = merged.get("caps")
    if not isinstance(caps, dict):
        warnings.append("caps missing/invalid; using defaults")
        caps = dict(default_config()["caps"])

    browser = merged.get("browser")
    if not isinstance(browser, dict):
        browser = dict(default_config()["browser"])

    return RunConfig(
        mission=str(merged.get("mission", default_config()["mission"])),
        mode=mode,
        budget_usd=budget,
        fit_min=fit_min,
        risk_max=risk_max,
        price_floor_usd=price_floor,
        forbidden_categories=[str(c) for c in forbidden],
        search_terms=[str(t) for t in terms],
        gigs=gigs,
        caps=caps,
        browser=browser,
        raw=merged,
        warnings=warnings,
    )


_CACHE: Optional[RunConfig] = None


def load_config(force: bool = False) -> RunConfig:
    """Load + validate the run config (cached). Missing/partial files are merged
    over a complete default so the result is always valid and complete."""
    global _CACHE
    if _CACHE is not None and not force:
        return _CACHE

    base = default_config()
    source = "default"
    user: Dict[str, Any] = {}
    p = config_path()
    if p.exists():
        try:
            with p.open("r", encoding="utf-8") as fh:
                user = json.load(fh) or {}
            source = "file+default" if user else "default"
        except (json.JSONDecodeError, OSError) as exc:  # corrupt file -> defaults
            user = {}
            source = "default"
            base.setdefault("_load_error", str(exc))

    merged = _deep_merge(base, user) if user else base
    cfg = _coerce(merged)
    cfg.source = source
    _CACHE = cfg
    return cfg
