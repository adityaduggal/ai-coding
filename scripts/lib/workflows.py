"""Resolve a workflow step to a model.

Reads standards/workflows.yml and standards/models.yml. Needs PyYAML.
Python 3.8.
"""

from pathlib import Path

import yaml

STANDARDS = Path(__file__).resolve().parent.parent.parent / "standards"


def load_workflows():
    return yaml.safe_load((STANDARDS / "workflows.yml").read_text())


def load_models():
    return yaml.safe_load((STANDARDS / "models.yml").read_text())["providers"]


def providers():
    return list(load_models())


def model_for_tier(tier, provider):
    """The model of a tier. KeyError for an unknown provider or tier."""
    return load_models()[provider]["tiers"][tier]


def resolve(workflow, step_id, provider):
    """The model for one step, or None for a user-only step with no tier.

    Raises KeyError for an unknown workflow, step or provider.
    """
    steps = load_workflows()["workflows"][workflow]["steps"]
    step = next((s for s in steps if s["id"] == step_id), None)
    if step is None:
        raise KeyError("%s has no step %s" % (workflow, step_id))
    load_models()[provider]  # fail on an unknown provider, also for a step with no tier
    if "tier" not in step:
        return None
    return model_for_tier(step["tier"], provider)
