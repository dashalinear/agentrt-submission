"""Runtime configuration.

All *durations* in this module are expressed in **virtual seconds**. The runtime
multiplies them by ``time_scale`` to obtain real (wall-clock) seconds.  With
``time_scale = 1.0`` virtual == real; the load test uses ``time_scale = 0.1``
(1 virtual second == 100 real milliseconds).
"""
from __future__ import annotations

import json
import math
import os
from dataclasses import asdict, dataclass, field, fields
from typing import Any


def _check_keys(cls, values: dict) -> None:
    if not isinstance(values, dict):
        raise ValueError(f"{cls.__name__} must be an object")
    unknown = values.keys() - {f.name for f in fields(cls)}
    if unknown:
        raise ValueError(f"unknown {cls.__name__} fields: {sorted(unknown)}")


def _integer(name: str, value, minimum: int = 1) -> None:
    if type(value) is not int or not minimum <= value < 2 ** 63:
        raise ValueError(f"{name} must be an integer between {minimum} and {2 ** 63 - 1}")


def _positive(name: str, value) -> None:
    if type(value) not in (int, float) or not 0 < value <= 2 ** 63 - 1 or not math.isfinite(value):
        raise ValueError(f"{name} must be a positive finite number")


def validate_params(params: dict, priority: int) -> None:
    """Check fields that affect admission, call sizes and the approval guard."""
    _integer("priority", priority, -(2 ** 63))
    _integer("max_output_tokens", params.get("max_output_tokens", 200))
    _integer("min_docs", params.get("min_docs", 0), 0)
    if type(params.get("require_approval", True)) is not bool:
        raise ValueError("require_approval must be a boolean")
    if params.get("decide_mode", "rules") not in ("llm", "rules"):
        raise ValueError("decide_mode must be llm or rules")


@dataclass
class JobLimits:
    """Per-job limits. Documented defaults (see README, section "Job")."""

    max_steps: int = 30            # max executed steps (incl. tool loops / revisions)
    max_tokens: int = 20_000       # token budget for all LLM calls of the job
    max_attempts: int = 4          # attempts per step (crash/lease loss counts as an attempt)
    step_timeout_s: float = 30.0   # virtual seconds per step attempt
    deadline_s: float = 600.0      # job deadline relative to created_at (virtual seconds)
    max_tool_calls: int = 3        # extra fetch_documents calls the agent policy may request
    max_revisions: int = 1         # how many times a rejected draft may be revised

    @classmethod
    def from_dict(cls, d: dict | None) -> "JobLimits":
        values = {} if d is None else d
        _check_keys(cls, values)
        for key, value in values.items():
            if key in ("deadline_s", "step_timeout_s"):
                _positive(key, value)
            else:
                _integer(key, value, 0 if key in ("max_tokens", "max_tool_calls", "max_revisions") else 1)
        return cls(**values)


@dataclass
class Config:
    time_scale: float = 1.0

    # --- workload control -------------------------------------------------
    global_concurrency: int = 4
    per_tenant_concurrency: int = 2
    worker_concurrency: int | None = None  # local slots of ONE worker process (default: global)
    max_queue_size: int = 1000           # max admitted QUEUED+RUNNING+WAITING_EVENT jobs
    max_queue_per_tenant: int | None = None

    # --- scheduling ---------------------------------------------------------
    policy: str = "drr"                  # "fifo" | "drr"
    tenant_weights: dict[str, float] = field(default_factory=dict)  # default weight 1.0
    drr_quantum_s: float = 1.0           # virtual seconds of step-work added per DRR round
    aging_interval_s: float = 10.0       # +1 effective priority per this many virtual s of waiting

    # --- leases / recovery --------------------------------------------------
    lease_timeout_s: float = 3.0         # virtual seconds
    heartbeat_interval_s: float = 0.25   # virtual seconds (target polling interval, subject to scheduling)
    poll_interval_s: float = 0.02        # REAL seconds: scheduler/timer poll fallback
    reaper_interval_s: float = 0.5       # virtual seconds

    # --- retries --------------------------------------------------------------
    backoff_base_s: float = 0.5          # virtual seconds
    backoff_cap_s: float = 8.0           # virtual seconds

    outbox_max_attempts: int = 8      # per message, including crashed relay claims

    # --- pricing (illustrative values for cost metrics, NOT a real price list) --
    price_per_1k_prompt: float = 0.00015
    price_per_1k_completion: float = 0.0006

    # --- simulated providers -------------------------------------------------
    sim: dict[str, Any] = field(default_factory=dict)

    # --- fault injection (experiments only) ------------------------------------
    faults: dict[str, Any] = field(default_factory=dict)

    seed: int = 42

    # --- agent policy ----------------------------------------------------------
    decide_mode: str = "rules"           # "rules" | "llm" (LLM proposes, code guardrails; job param overrides)

    def real(self, virtual_seconds: float) -> float:
        return virtual_seconds * self.time_scale

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "Config":
        _check_keys(cls, d)
        cfg = cls(**d)
        if cfg.policy not in ("fifo", "drr") or cfg.decide_mode not in ("rules", "llm"):
            raise ValueError("invalid policy or decide_mode")
        for key in ("global_concurrency", "per_tenant_concurrency", "max_queue_size", "outbox_max_attempts"):
            _integer(key, getattr(cfg, key))
        for key in ("max_queue_per_tenant", "worker_concurrency"):
            if getattr(cfg, key) is not None:
                _integer(key, getattr(cfg, key))
        for key in ("time_scale", "lease_timeout_s", "heartbeat_interval_s", "reaper_interval_s",
                    "poll_interval_s", "drr_quantum_s", "aging_interval_s", "backoff_base_s", "backoff_cap_s"):
            _positive(key, getattr(cfg, key))
        if not isinstance(cfg.tenant_weights, dict):
            raise ValueError("tenant_weights must be an object")
        for tenant, weight in cfg.tenant_weights.items():
            _positive(f"weight for {tenant}", weight)
        return cfg

    @classmethod
    def load(cls, path: str | None) -> "Config":
        if not path:
            return cls()
        with open(path, "r", encoding="utf-8") as fh:
            return cls.from_dict(json.load(fh))

    def dump(self, path: str) -> None:
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(self.to_dict(), fh, indent=2)


# Default simulated step latencies (virtual seconds) per job class.
DEFAULT_SIM = {
    "short": {"fetch_documents": 0.2, "extract": 0.1, "draft": 0.5, "decide": 0.05,
              "save_report": 0.05, "publish": 0.1, "draft_chunks": 1, "docs": 3},
    "long": {"fetch_documents": 1.5, "extract": 1.0, "draft": 1.5, "decide": 0.2,
             "save_report": 0.3, "publish": 0.5, "draft_chunks": 4, "docs": 12},
}
