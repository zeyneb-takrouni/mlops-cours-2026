"""Extension « Inférence optimisée » — étape 1 : variantes optimisées du modèle ONNX servi.

Le modèle de production (packaging/model/model.onnx) est exporté par skl2onnx : son
classifieur est un nœud `LinearClassifier` du domaine `ai.onnx.ml`. La quantification
dynamique d'ONNX Runtime ne traite que les opérateurs standard (MatMul, Gemm…) : appliquée
telle quelle, elle ne quantifie rien. On produit donc trois variantes :

  1. model_std.onnx  : le LinearClassifier réécrit en opérateurs standard
                       (Cast -> MatMul -> Add -> Sigmoid -> ArgMax), mathématiquement identique ;
  2. model_int8.onnx : model_std quantifié (poids INT8, quantification dynamique de MatMul) ;
  3. model_ort.onnx  : le modèle d'origine après les optimisations de graphe d'ONNX Runtime
                       (niveau « extended »), sauvegardées sur disque.

Usage (racine du repo) :
    uv run python -m optimization.onnx_optimize
Sorties : reports/inference/model_{std,int8,ort}.onnx
"""

import argparse
from pathlib import Path

import numpy as np
import onnx
import onnxruntime as ort
from onnx import TensorProto, helper, numpy_helper
from onnxruntime.quantization import QuantType, quantize_dynamic

SOURCE = Path("packaging/model/model.onnx")
OUT_DIR = Path("reports/inference")
POST_TRANSFORMS = {"LOGISTIC": "Sigmoid", "SOFTMAX": "Softmax", "NONE": "Identity"}


def linear_classifier_to_standard(model: onnx.ModelProto) -> onnx.ModelProto:
    """Remplace le nœud LinearClassifier par des opérateurs standard équivalents."""
    graph = model.graph
    nodes = [n for n in graph.node if n.op_type == "LinearClassifier"]
    if len(nodes) != 1:
        raise ValueError(f"1 LinearClassifier attendu, {len(nodes)} trouvé(s)")
    lc = nodes[0]
    att = {a.name: helper.get_attribute_value(a) for a in lc.attribute}
    if "classlabels_ints" not in att:
        raise NotImplementedError("seules les classes entières (classlabels_ints) sont gérées")
    labels = np.array(att["classlabels_ints"], dtype=np.int64)
    coef = np.array(att["coefficients"], dtype=np.float32).reshape(len(labels), -1)
    if coef.shape[0] != len(labels):
        raise NotImplementedError("une ligne de coefficients par classe est attendue")
    post = att.get("post_transform", b"NONE")
    post = post.decode() if isinstance(post, bytes) else post
    if post not in POST_TRANSFORMS:
        raise NotImplementedError(f"post_transform {post} non géré")

    x, (label_out, proba_out) = lc.input[0], lc.output
    graph.initializer.extend(
        [
            numpy_helper.from_array(coef.T.copy(), "lc_weights"),
            numpy_helper.from_array(np.array(att["intercepts"], dtype=np.float32), "lc_bias"),
            numpy_helper.from_array(labels, "lc_labels"),
        ]
    )
    post_kwargs = {"axis": 1} if post == "SOFTMAX" else {}
    replacement = [
        # Cast : l'entrée du classifieur peut être en double selon l'export
        helper.make_node("Cast", [x], ["lc_x"], to=TensorProto.FLOAT),
        helper.make_node("MatMul", ["lc_x", "lc_weights"], ["lc_matmul"]),
        helper.make_node("Add", ["lc_matmul", "lc_bias"], ["lc_scores"]),
        helper.make_node(POST_TRANSFORMS[post], ["lc_scores"], [proba_out], **post_kwargs),
        helper.make_node("ArgMax", [proba_out], ["lc_argmax"], axis=1, keepdims=0),
        helper.make_node("Gather", ["lc_labels", "lc_argmax"], [label_out], axis=0),
    ]
    position = list(graph.node).index(lc)
    graph.node.remove(lc)
    for offset, node in enumerate(replacement):
        graph.node.insert(position + offset, node)
    onnx.checker.check_model(model)
    return model


def quantize(src: Path, dst: Path) -> None:
    """Quantification dynamique INT8 des MatMul (poids en INT8, activations à la volée)."""
    quantize_dynamic(
        str(src),
        str(dst),
        weight_type=QuantType.QInt8,
        op_types_to_quantize=["MatMul"],
        # Les sorties des opérateurs ai.onnx.ml échappent à l'inférence de types d'ONNX
        extra_options={"DefaultTensorType": TensorProto.FLOAT},
    )


def ort_optimized(src: Path, dst: Path) -> None:
    """Optimisations de graphe d'ONNX Runtime (« extended »), écrites dans un fichier."""
    options = ort.SessionOptions()
    options.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_EXTENDED
    options.optimized_model_filepath = str(dst)
    ort.InferenceSession(str(src), options, providers=["CPUExecutionProvider"])


def build_variants(source: Path = SOURCE, out_dir: Path = OUT_DIR) -> dict[str, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = {
        "original": source,
        "standard": out_dir / "model_std.onnx",
        "int8": out_dir / "model_int8.onnx",
        "ort_optimise": out_dir / "model_ort.onnx",
    }
    onnx.save(linear_classifier_to_standard(onnx.load(str(source))), str(paths["standard"]))
    quantize(paths["standard"], paths["int8"])
    ort_optimized(source, paths["ort_optimise"])
    return paths


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--source", type=Path, default=SOURCE)
    parser.add_argument("--out", type=Path, default=OUT_DIR)
    args = parser.parse_args()
    for name, path in build_variants(args.source, args.out).items():
        ops = sorted({n.op_type for n in onnx.load(str(path)).graph.node})
        print(f"{name:13s} {path.stat().st_size:>7d} octets  {path}")
        print(f"{'':13s} opérateurs : {', '.join(ops)}")


if __name__ == "__main__":
    main()
