"""Synthetic top-(k+1) generators: exact order statistics of N iid nulls (and planted items)."""
from __future__ import annotations
import numpy as np
from scipy import stats

K = 20


def top_tail_probs(n_items: np.ndarray, rng: np.random.Generator, k: int = K) -> np.ndarray:
    """Upper-tail probabilities P(1) < ... < P(k+1) of the top k+1 of n iid uniforms, per row."""
    n_items = np.asarray(n_items)
    p_k1 = rng.beta(k + 1, n_items - k)
    inner = np.sort(rng.uniform(size=(n_items.size, k)), axis=1) * p_k1[:, None]
    return np.concatenate([inner, p_k1[:, None]], axis=1)


def isf_for(name: str, shape: np.ndarray | None = None):
    """Inverse survival function by family; shape is a per-row parameter where used."""
    if name == "exponential":
        return lambda p: -np.log(p)
    if name == "gauss":
        return lambda p: stats.norm.isf(p)
    if name.startswith("power"):  # Beta(1, g): survival (1 - y)^g exactly
        return lambda p: 1.0 - p ** (1.0 / shape[:, None])
    if name.startswith("beta2"):  # Beta(2, g): power tail only near the endpoint
        return lambda p: stats.beta.isf(p, 2.0, shape[:, None])
    if name.startswith("cos"):  # cosine to a uniform direction in R^d
        return lambda p: 2.0 * stats.beta.isf(p, shape[:, None], shape[:, None]) - 1.0
    raise ValueError(name)


FAMILIES = {
    # name: (family, per-query shape sampler or None, nominal gamma)
    "power g=5": ("power", lambda r, n: np.full(n, 5.0), "5"),
    "power g=30": ("power", lambda r, n: np.full(n, 30.0), "30"),
    "power g~logU(3,30)": ("power", lambda r, n: np.exp(r.uniform(np.log(3), np.log(30), n)), "3..30"),
    "beta(2,5)": ("beta2", lambda r, n: np.full(n, 5.0), "5 (asympt.)"),
    "cos d=64": ("cos", lambda r, n: np.full(n, 31.5), "31.5 (asympt.)"),
    "cos d=384": ("cos", lambda r, n: np.full(n, 191.5), "191.5 (asympt.)"),
    "gaussian": ("gauss", None, "inf (Gumbel)"),
    "exponential": ("exponential", None, "inf (exact A2)"),
}


def null_rows(family: str, shapes: np.ndarray | None, n_items: np.ndarray, rng) -> np.ndarray:
    """Top k+1 scores (decreasing) for rows with the given sizes and per-row shapes."""
    fam = FAMILIES[family][0]
    p = top_tail_probs(n_items, rng)
    return isf_for(fam, shapes)(p)
