"""Tests de l'extension « Inférence optimisée » (optimization/).

Ils vérifient que les variantes du modèle servi sont valides et que leur qualité est connue :
la réécriture en opérateurs standard ne change RIEN, la quantification INT8 est bien
appliquée. Ils tournent sur des demandes synthétiques construites depuis dataset.yaml
(le jeu de test versionné par DVC n'est pas forcément présent dans la CI).
"""

import numpy as np
import onnx
import onnxruntime as ort
import pytest

from optimization.onnx_optimize import SOURCE, build_variants, linear_classifier_to_standard
from src.dataset_config import load_config

pytestmark = pytest.mark.skipif(not SOURCE.exists(), reason="modèle ONNX absent")


@pytest.fixture(scope="module")
def variants(tmp_path_factory):
    return build_variants(SOURCE, tmp_path_factory.mktemp("inference"))


@pytest.fixture(scope="module")
def feed():
    """200 demandes synthétiques : numériques aléatoires, modalités connues ou vides."""
    cfg = load_config()
    rng = np.random.default_rng(0)
    n = 200
    data = {c: rng.uniform(0, 100, size=(n, 1)).astype(np.float64) for c in cfg.numeric}
    for c in cfg.categorical:
        data[c] = rng.choice(["", "A11", "A30", "inconnue"], size=(n, 1)).astype(object)
    return data


def run(path, feed):
    session = ort.InferenceSession(str(path), providers=["CPUExecutionProvider"])
    labels, proba = session.run(None, feed)
    return labels, proba


def ops(path) -> set[str]:
    return {n.op_type for n in onnx.load(str(path)).graph.node}


def test_original_uses_linear_classifier():
    # Raison d'être de la réécriture : la quantification d'ORT ignore ce nœud ai.onnx.ml
    assert "LinearClassifier" in ops(SOURCE)


def test_standard_variant_is_identical(variants, feed):
    assert "LinearClassifier" not in ops(variants["standard"])
    assert {"MatMul", "Add", "ArgMax"} <= ops(variants["standard"])
    ref_labels, ref_proba = run(variants["original"], feed)
    labels, proba = run(variants["standard"], feed)
    np.testing.assert_allclose(proba, ref_proba, atol=1e-6)
    np.testing.assert_array_equal(labels, ref_labels)


def test_ort_optimized_variant_is_identical(variants, feed):
    _, ref_proba = run(variants["original"], feed)
    _, proba = run(variants["ort_optimise"], feed)
    np.testing.assert_allclose(proba, ref_proba, atol=1e-6)


def test_int8_variant_is_quantized(variants, feed):
    assert "MatMulInteger" in ops(variants["int8"])
    _, ref_proba = run(variants["original"], feed)
    _, proba = run(variants["int8"], feed)
    assert np.isfinite(proba).all() and ((proba >= 0) & (proba <= 1)).all()
    # Approximation bornée mais non nulle (mesurée par le benchmark) : jamais déployée seule
    assert np.abs(proba - ref_proba).max() < 0.25


def test_rewrite_rejects_models_without_classifier():
    model = onnx.load(str(SOURCE))
    for node in list(model.graph.node):
        if node.op_type == "LinearClassifier":
            model.graph.node.remove(node)
    with pytest.raises(ValueError):
        linear_classifier_to_standard(model)
