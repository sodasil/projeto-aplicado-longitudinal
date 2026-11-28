#!/usr/bin/env python3
"""Pipeline final M3: deteccao, extracao de descritores, classificacao e contagem de drones e aves."""

from __future__ import annotations

import argparse
import csv
import json
import math
import os
import platform
import time
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import sys
import cv2
import numpy as np

_SRC_DIR = str(Path(__file__).resolve().parent)
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)
import run_experiment as m2_exp

FEATURE_NAMES = [
    "aspect_ratio",
    "extent",
    "circularity",
    "solidity",
    "eccentricity",
    "hu1_log",
    "log_area",
]

CLASSES = ("bird", "drone")


def preprocess_image(image_bgr: np.ndarray, max_side: int = 1280) -> Tuple[np.ndarray, np.ndarray, np.ndarray, float]:
    """Reutiliza resize_for_processing da M2, converte para cinza e aplica filtro Gaussiano 5x5."""
    proc_bgr, scale = m2_exp.resize_for_processing(image_bgr, max_side=max_side)
    gray = cv2.cvtColor(proc_bgr, cv2.COLOR_BGR2GRAY)
    blur = cv2.GaussianBlur(gray, (5, 5), 0)
    return proc_bgr, gray, blur, scale


def compute_blackhat(blur: np.ndarray, kernel_size: int = 51) -> np.ndarray:
    """Realca objetos escuros pequenos/medios contra fundos de ceu e nuvens variaveis."""
    k = min(kernel_size, max(3, (min(blur.shape[:2]) // 3) | 1))
    if k % 2 == 0:
        k += 1
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k))
    return cv2.morphologyEx(blur, cv2.MORPH_BLACKHAT, kernel)


def segment_image(blur: np.ndarray, method: str, gray: Optional[np.ndarray] = None) -> Tuple[np.ndarray, np.ndarray]:
    """Gera mascara binaria (reutilizando threshold_image da M2 nos baselines) e mapa Black-Hat."""
    bh = compute_blackhat(blur, kernel_size=51)
    k_open = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))

    if method == "m2_otsu":
        mask = m2_exp.threshold_image(gray if gray is not None else blur, "otsu")
    elif method == "m2_adaptive":
        mask = m2_exp.threshold_image(gray if gray is not None else blur, "adaptive")
    elif method == "m3_blackhat_raw":
        _, raw = cv2.threshold(bh, 50, 255, cv2.THRESH_BINARY)
        mask = cv2.morphologyEx(raw, cv2.MORPH_OPEN, k_open)
    elif method == "m3_final":
        _, raw = cv2.threshold(bh, 50, 255, cv2.THRESH_BINARY)
        k_close = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7))
        closed = cv2.morphologyEx(raw, cv2.MORPH_CLOSE, k_close)
        mask = cv2.morphologyEx(closed, cv2.MORPH_OPEN, k_open)
    else:
        raise ValueError(f"Metodo de segmentacao desconhecido: {method}")

    return mask, bh


def extract_components(
    mask: np.ndarray,
    blackhat: np.ndarray,
    scale: float,
    min_area: int = 4,
    max_area_ratio: float = 0.25,
    min_contrast: float = 0.0,
    ignore_watermark: bool = False,
) -> List[Dict[str, float]]:
    """Extrai componentes conectados e calcula descritores geometricos e fotometricos."""
    h, w = mask.shape[:2]
    max_area = int(h * w * max_area_ratio)
    num_labels, labels, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)

    components: List[Dict[str, float]] = []
    for idx in range(1, num_labels):
        x, y, bw, bh_box, area = stats[idx]
        if area < min_area or area > max_area:
            continue
        if ignore_watermark and x < 100 and y < 25:
            continue

        comp_mask = (labels[y : y + bh_box, x : x + bw] == idx).astype(np.uint8) * 255
        bh_crop = blackhat[y : y + bh_box, x : x + bw]
        fg_vals = bh_crop[comp_mask > 0]
        max_contrast = float(fg_vals.max()) if fg_vals.size > 0 else 0.0
        mean_contrast = float(fg_vals.mean()) if fg_vals.size > 0 else 0.0

        if max_contrast < min_contrast:
            continue

        contours, _ = cv2.findContours(comp_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
        if not contours:
            continue
        cnt = max(contours, key=cv2.contourArea)
        perimeter = float(cv2.arcLength(cnt, True))
        hull = cv2.convexHull(cnt)
        hull_area = float(cv2.contourArea(hull))
        circularity = (4.0 * math.pi * area / (perimeter * perimeter)) if perimeter > 0 else 0.0
        solidity = (area / hull_area) if hull_area > 0 else 0.0
        extent = float(area) / float(max(1, bw * bh_box))
        aspect_ratio = float(bw) / float(max(1, bh_box))

        moments = cv2.moments(comp_mask, binaryImage=True)
        mu20 = moments["mu20"]
        mu02 = moments["mu02"]
        mu11 = moments["mu11"]
        common = math.sqrt(max(0.0, (mu20 - mu02) ** 2 + 4.0 * (mu11 ** 2)))
        lam1 = (mu20 + mu02 + common) / 2.0
        lam2 = max(0.0, (mu20 + mu02 - common) / 2.0)
        eccentricity = math.sqrt(max(0.0, 1.0 - (lam2 / lam1))) if lam1 > 1e-9 else 0.0
        hu = cv2.HuMoments(moments).flatten()
        hu1_log = -math.copysign(1.0, hu[0]) * math.log10(abs(hu[0]) + 1e-12) if abs(hu[0]) > 0 else 0.0

        ox = int(round(x / scale))
        oy = int(round(y / scale))
        ow = max(1, int(round(bw / scale)))
        oh = max(1, int(round(bh_box / scale)))

        components.append(
            {
                "x": ox,
                "y": oy,
                "width": ow,
                "height": oh,
                "area_px": float(area),
                "bbox_area_px": float(ow * oh),
                "aspect_ratio": aspect_ratio,
                "extent": extent,
                "perimeter_px": perimeter,
                "circularity": circularity,
                "solidity": solidity,
                "eccentricity": eccentricity,
                "hu1_log": hu1_log,
                "log_area": math.log1p(float(area)),
                "mean_contrast": mean_contrast,
                "max_contrast": max_contrast,
            }
        )
    return components


def detect_objects(image_bgr: np.ndarray, method: str = "m3_final") -> Tuple[List[Dict[str, float]], np.ndarray, float]:
    """Executa pre-processamento, segmentacao e extracao de candidatos para uma imagem."""
    t0 = time.perf_counter()
    _, gray, blur, scale = preprocess_image(image_bgr)
    mask, bh = segment_image(blur, method, gray=gray)
    if method == "m3_final":
        comps = extract_components(
            mask, bh, scale, min_area=12, max_area_ratio=0.25, min_contrast=70.0, ignore_watermark=True
        )
    elif method == "m3_blackhat_raw":
        comps = extract_components(
            mask, bh, scale, min_area=4, max_area_ratio=0.25, min_contrast=0.0, ignore_watermark=False
        )
    else:
        comps = extract_components(
            mask, bh, scale, min_area=4, max_area_ratio=0.25, min_contrast=0.0, ignore_watermark=False
        )
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    return comps, mask, elapsed_ms


def compute_iou(box_a: Dict[str, float], box_b: Dict[str, float]) -> float:
    """Calcula Intersecao sobre Uniao (IoU) entre duas caixas delimitadoras."""
    ax1, ay1 = box_a["x"], box_a["y"]
    ax2, ay2 = ax1 + box_a["width"], ay1 + box_a["height"]
    bx1, by1 = box_b["x"], box_b["y"]
    bx2, by2 = bx1 + box_b["width"], by1 + box_b["height"]

    ix1, iy1 = max(ax1, bx1), max(ay1, by1)
    ix2, iy2 = min(ax2, bx2), min(ay2, by2)
    inter = max(0.0, ix2 - ix1) * max(0.0, iy2 - iy1)
    if inter <= 0.0:
        return 0.0
    area_a = max(0.0, box_a["width"]) * max(0.0, box_a["height"])
    area_b = max(0.0, box_b["width"]) * max(0.0, box_b["height"])
    union = area_a + area_b - inter
    return inter / union if union > 0.0 else 0.0


def match_boxes(
    preds: Sequence[Dict[str, float]],
    gts: Sequence[Dict[str, float]],
    iou_threshold: float = 0.3,
) -> Tuple[List[Tuple[int, int, float]], List[int], List[int]]:
    """Pareamento guloso 1-para-1 entre caixas preditas e de referencia."""
    pairs: List[Tuple[float, int, int]] = []
    for pi, p in enumerate(preds):
        for gi, g in enumerate(gts):
            iou = compute_iou(p, g)
            if iou >= iou_threshold:
                pairs.append((iou, pi, gi))
    pairs.sort(key=lambda item: -item[0])

    matched_p = set()
    matched_g = set()
    matches: List[Tuple[int, int, float]] = []
    for iou, pi, gi in pairs:
        if pi not in matched_p and gi not in matched_g:
            matched_p.add(pi)
            matched_g.add(gi)
            matches.append((pi, gi, iou))

    unmatched_p = [i for i in range(len(preds)) if i not in matched_p]
    unmatched_g = [i for i in range(len(gts)) if i not in matched_g]
    return matches, unmatched_p, unmatched_g


def load_annotations(csv_path: Path) -> Tuple[Dict[str, List[Dict[str, float]]], List[str]]:
    """Carrega anotacoes de caixas de referencia e lista de imagens revisadas."""
    boxes_by_img: Dict[str, List[Dict[str, float]]] = {}
    reviewed: List[str] = []
    with csv_path.open("r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            img = row["image"].strip()
            status = row.get("status", "").strip()
            if status == "reviewed":
                if img not in reviewed:
                    reviewed.append(img)
                boxes_by_img.setdefault(img, [])
            elif status == "object" and row.get("x"):
                boxes_by_img.setdefault(img, []).append(
                    {
                        "class": row["class"].strip(),
                        "x": float(row["x"]),
                        "y": float(row["y"]),
                        "width": float(row["width"]),
                        "height": float(row["height"]),
                    }
                )
    return boxes_by_img, reviewed


def feature_vector(comp: Dict[str, float]) -> np.ndarray:
    return np.array([float(comp[k]) for k in FEATURE_NAMES], dtype=np.float64)


def classify_rule_baseline(comp: Dict[str, float]) -> Tuple[str, float]:
    """Baseline interpretavel por regra geometrica: drones tendem a ter razao de aspecto >= 1.15 e menor excentricidade."""
    if comp["aspect_ratio"] >= 1.15 and comp["eccentricity"] < 0.88:
        return "drone", 0.65
    return "bird", 0.65


class StandardizedKNNClassifier:
    """Classificador k-NN padronizado (z-score) implementado em NumPy puro."""

    def __init__(self, k: int = 3):
        self.k = k
        self.mean_: Optional[np.ndarray] = None
        self.std_: Optional[np.ndarray] = None
        self.X_train_: Optional[np.ndarray] = None
        self.y_train_: Optional[List[str]] = None

    def fit(self, X: np.ndarray, y: Sequence[str]) -> "StandardizedKNNClassifier":
        self.mean_ = X.mean(axis=0)
        self.std_ = X.std(axis=0)
        self.std_[self.std_ < 1e-9] = 1.0
        self.X_train_ = (X - self.mean_) / self.std_
        self.y_train_ = list(y)
        return self

    def predict_one(self, x: np.ndarray) -> Tuple[str, float]:
        assert self.X_train_ is not None and self.y_train_ is not None
        assert self.mean_ is not None and self.std_ is not None
        xz = (x - self.mean_) / self.std_
        dists = np.linalg.norm(self.X_train_ - xz, axis=1)
        k_eff = min(self.k, len(dists))
        nn_idx = np.argsort(dists)[:k_eff]
        weights: Dict[str, float] = {c: 0.0 for c in CLASSES}
        for idx in nn_idx:
            w = 1.0 / (float(dists[idx]) + 1e-6)
            weights[self.y_train_[idx]] += w
        total_w = sum(weights.values())
        pred = max(CLASSES, key=lambda c: weights[c])
        conf = weights[pred] / total_w if total_w > 0 else 0.5
        return pred, conf


def compute_classification_metrics(y_true: Sequence[str], y_pred: Sequence[str]) -> Dict[str, object]:
    """Calcula matriz de confusao, precisao, recall, F1 por classe e macro-F1."""
    cm = {t: {p: 0 for p in CLASSES} for t in CLASSES}
    for t, p in zip(y_true, y_pred):
        if t in cm and p in cm[t]:
            cm[t][p] += 1

    per_class = {}
    f1s = []
    for c in CLASSES:
        tp = cm[c][c]
        fp = sum(cm[other][c] for other in CLASSES if other != c)
        fn = sum(cm[c][other] for other in CLASSES if other != c)
        prec = tp / (tp + fp) if (tp + fp) > 0 else 0.0
        rec = tp / (tp + fn) if (tp + fn) > 0 else 0.0
        f1 = (2.0 * prec * rec / (prec + rec)) if (prec + rec) > 0 else 0.0
        per_class[c] = {"tp": tp, "fp": fp, "fn": fn, "precision": prec, "recall": rec, "f1": f1}
        f1s.append(f1)

    total = len(y_true)
    correct = sum(1 for t, p in zip(y_true, y_pred) if t == p)
    acc = correct / total if total > 0 else 0.0
    macro_f1 = sum(f1s) / len(f1s) if f1s else 0.0
    return {
        "total": total,
        "accuracy": acc,
        "macro_f1": macro_f1,
        "confusion_matrix": cm,
        "per_class": per_class,
    }


def draw_annotated_image(image_bgr: np.ndarray, predictions: Sequence[Dict[str, object]], title: str = "") -> np.ndarray:
    """Desenha caixas coloridas (vermelho=drone, verde=ave) e contagem total na imagem."""
    h, w = image_bgr.shape[:2]
    scale = min(1.0, 1280.0 / max(h, w))
    vis = cv2.resize(image_bgr, (int(round(w * scale)), int(round(h * scale))), interpolation=cv2.INTER_AREA) if scale < 1.0 else image_bgr.copy()

    n_drone = sum(1 for p in predictions if p["pred_class"] == "drone")
    n_bird = sum(1 for p in predictions if p["pred_class"] == "bird")

    for p in predictions:
        x = int(round(float(p["x"]) * scale))
        y = int(round(float(p["y"]) * scale))
        bw = max(2, int(round(float(p["width"]) * scale)))
        bh = max(2, int(round(float(p["height"]) * scale)))
        cls = str(p["pred_class"])
        conf = float(p.get("confidence", 0.0))
        color = (0, 0, 255) if cls == "drone" else (0, 200, 0)
        cv2.rectangle(vis, (x, y), (x + bw, y + bh), color, 2)
        label = f"{cls} ({conf:.2f})"
        ty = max(16, y - 5)
        cv2.putText(vis, label, (x, ty), cv2.FONT_HERSHEY_SIMPLEX, 0.48, color, 1, cv2.LINE_AA)

    banner = f"Drones: {n_drone} | Aves: {n_bird} | Total: {n_drone + n_bird}"
    if title:
        banner = f"{title} | {banner}"
    cv2.rectangle(vis, (0, 0), (vis.shape[1], 30), (20, 20, 20), -1)
    cv2.putText(vis, banner, (10, 21), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 1, cv2.LINE_AA)
    return vis


def make_comparison_grid(project_root: Path, sample_images: Sequence[str], out_path: Path) -> None:
    """Gera figura comparativa: Entrada | M2 Otsu | M2 Adaptativo | M3 Final."""
    methods = ["m2_otsu", "m2_adaptive", "m3_final"]
    titles = ["Entrada", "M2 Otsu", "M2 Adaptativo", "M3 Final (Black-Hat)"]
    cell_w, cell_h = 340, 220
    rows = []

    for rel in sample_images:
        img = cv2.imread(str(project_root / rel))
        if img is None:
            continue
        row_cells = []
        inp_res = cv2.resize(img, (cell_w, cell_h), interpolation=cv2.INTER_AREA)
        cv2.rectangle(inp_res, (0, 0), (cell_w, 24), (20, 20, 20), -1)
        short_name = "/".join(Path(rel).parts[-2:])
        cv2.putText(inp_res, f"{short_name}", (6, 17), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (255, 255, 255), 1, cv2.LINE_AA)
        row_cells.append(inp_res)

        h, w = img.shape[:2]
        sx, sy = cell_w / float(w), cell_h / float(h)
        for m, t in zip(methods, titles[1:]):
            comps, _, _ = detect_objects(img, method=m)
            cell = cv2.resize(img, (cell_w, cell_h), interpolation=cv2.INTER_AREA)
            for c in comps:
                x1 = int(round(c["x"] * sx))
                y1 = int(round(c["y"] * sy))
                x2 = int(round((c["x"] + c["width"]) * sx))
                y2 = int(round((c["y"] + c["height"]) * sy))
                cv2.rectangle(cell, (x1, y1), (max(x1 + 2, x2), max(y1 + 2, y2)), (0, 220, 0), 1)
            cv2.rectangle(cell, (0, 0), (cell_w, 24), (20, 20, 20), -1)
            cv2.putText(cell, f"{t} ({len(comps)})", (6, 17), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (255, 255, 255), 1, cv2.LINE_AA)
            row_cells.append(cell)
        rows.append(np.hstack(row_cells))

    if rows:
        grid = np.vstack(rows)
        cv2.imwrite(str(out_path), grid, [int(cv2.IMWRITE_JPEG_QUALITY), 90])


def make_success_failure_panel(
    project_root: Path,
    annotated_dir: Path,
    cases: Sequence[Tuple[str, str]],
    out_path: Path,
) -> None:
    """Gera painel 2x3 de casos de sucesso e falha da solucao M3."""
    cell_w, cell_h = 420, 280
    cells = []
    for rel, caption in cases:
        fname = Path(rel).parent.name + "_" + Path(rel).name
        ann_path = annotated_dir / fname
        img = cv2.imread(str(ann_path)) if ann_path.exists() else cv2.imread(str(project_root / rel))
        if img is None:
            continue
        cell = cv2.resize(img, (cell_w, cell_h), interpolation=cv2.INTER_AREA)
        cv2.rectangle(cell, (0, cell_h - 26), (cell_w, cell_h), (20, 20, 20), -1)
        cv2.putText(cell, caption, (8, cell_h - 8), cv2.FONT_HERSHEY_SIMPLEX, 0.48, (255, 255, 255), 1, cv2.LINE_AA)
        cells.append(cell)

    if len(cells) >= 6:
        top = np.hstack(cells[:3])
        bot = np.hstack(cells[3:6])
        panel = np.vstack([top, bot])
        cv2.imwrite(str(out_path), panel, [int(cv2.IMWRITE_JPEG_QUALITY), 92])


def run_evaluation(project_root: Path, annotations_path: Path, results_dir: Path) -> Dict[str, object]:
    """Executa avaliacao completa M3: ablacao de deteccao, classificacao LOIO-CV, contagem e figuras."""
    np.random.seed(42)
    boxes_by_img, reviewed_imgs = load_annotations(annotations_path)
    results_dir.mkdir(parents=True, exist_ok=True)
    ann_out_dir = results_dir / "m3_annotated"
    ann_out_dir.mkdir(parents=True, exist_ok=True)

    det_methods = ["m2_otsu", "m2_adaptive", "m3_blackhat_raw", "m3_final"]
    det_summary = {}
    m3_dets_by_img: Dict[str, List[Dict[str, float]]] = {}

    for method in det_methods:
        tp_tot = fp_tot = fn_tot = 0
        total_preds = 0
        times_ms = []
        for rel in reviewed_imgs:
            img = cv2.imread(str(project_root / rel))
            comps, _, dt = detect_objects(img, method=method)
            times_ms.append(dt)
            total_preds += len(comps)
            if method == "m3_final":
                m3_dets_by_img[rel] = comps
            gts = boxes_by_img.get(rel, [])
            matches, un_p, un_g = match_boxes(comps, gts, iou_threshold=0.3)
            tp_tot += len(matches)
            fp_tot += len(un_p)
            fn_tot += len(un_g)

        prec = tp_tot / (tp_tot + fp_tot) if (tp_tot + fp_tot) > 0 else 0.0
        rec = tp_tot / (tp_tot + fn_tot) if (tp_tot + fn_tot) > 0 else 0.0
        f1 = (2.0 * prec * rec / (prec + rec)) if (prec + rec) > 0 else 0.0
        det_summary[method] = {
            "candidates": total_preds,
            "tp": tp_tot,
            "fp": fp_tot,
            "fn": fn_tot,
            "precision": round(prec, 4),
            "recall": round(rec, 4),
            "f1": round(f1, 4),
            "mean_ms": round(float(np.mean(times_ms)), 2),
        }

    with (results_dir / "m3_detection_metrics.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["method", "candidates", "tp", "fp", "fn", "precision", "recall", "f1", "mean_ms"])
        for m, d in det_summary.items():
            w.writerow([m, d["candidates"], d["tp"], d["fp"], d["fn"], d["precision"], d["recall"], d["f1"], d["mean_ms"]])

    matched_records = []
    for rel in reviewed_imgs:
        comps = m3_dets_by_img[rel]
        gts = boxes_by_img.get(rel, [])
        matches, _, _ = match_boxes(comps, gts, iou_threshold=0.3)
        for pi, gi, iou in matches:
            matched_records.append(
                {
                    "image": rel,
                    "comp": comps[pi],
                    "true_class": str(gts[gi]["class"]),
                    "iou": iou,
                }
            )

    y_true_all = [r["true_class"] for r in matched_records]
    y_pred_rule = [classify_rule_baseline(r["comp"])[0] for r in matched_records]

    y_pred_knn = []
    for idx, rec in enumerate(matched_records):
        test_img = rec["image"]
        train_recs = [r for r in matched_records if r["image"] != test_img]
        X_tr = np.vstack([feature_vector(r["comp"]) for r in train_recs])
        y_tr = [r["true_class"] for r in train_recs]
        clf = StandardizedKNNClassifier(k=3).fit(X_tr, y_tr)
        pred_cls, _ = clf.predict_one(feature_vector(rec["comp"]))
        y_pred_knn.append(pred_cls)

    with (results_dir / "m3_object_evaluation.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow([
            "object_id", "image", "true_class", "localization_iou",
            "pred_rule", "pred_knn", "area_px", "aspect_ratio", "circularity", "solidity"
        ])
        for idx, (rec, pr, pk) in enumerate(zip(matched_records, y_pred_rule, y_pred_knn), start=1):
            c = rec["comp"]
            w.writerow([
                f"obj_{idx:02d}", rec["image"], rec["true_class"], round(rec["iou"], 4),
                pr, pk, round(c["area_px"], 1), round(c["aspect_ratio"], 3),
                round(c["circularity"], 3), round(c["solidity"], 3)
            ])

    cls_rule_metrics = compute_classification_metrics(y_true_all, y_pred_rule)
    cls_knn_metrics = compute_classification_metrics(y_true_all, y_pred_knn)

    with (results_dir / "m3_classification_metrics.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["classifier", "total_matched", "accuracy", "macro_f1", "bird_f1", "drone_f1", "bird_prec", "bird_rec", "drone_prec", "drone_rec"])
        for name, m in [("rule_baseline", cls_rule_metrics), ("knn_loio_cv", cls_knn_metrics)]:
            pc = m["per_class"]
            w.writerow([
                name, m["total"], round(m["accuracy"], 4), round(m["macro_f1"], 4),
                round(pc["bird"]["f1"], 4), round(pc["drone"]["f1"], 4),
                round(pc["bird"]["precision"], 4), round(pc["bird"]["recall"], 4),
                round(pc["drone"]["precision"], 4), round(pc["drone"]["recall"], 4),
            ])

    counting_rows = []
    all_pred_rows = []
    err_total_list, err_bird_list, err_drone_list = [], [], []

    for rel in reviewed_imgs:
        comps = m3_dets_by_img[rel]
        gts = boxes_by_img.get(rel, [])
        gt_bird = sum(1 for g in gts if g["class"] == "bird")
        gt_drone = sum(1 for g in gts if g["class"] == "drone")
        gt_total = len(gts)

        train_recs = [r for r in matched_records if r["image"] != rel]
        X_tr = np.vstack([feature_vector(r["comp"]) for r in train_recs])
        y_tr = [r["true_class"] for r in train_recs]
        clf = StandardizedKNNClassifier(k=3).fit(X_tr, y_tr)

        img_preds = []
        for c in comps:
            pred_cls, conf = clf.predict_one(feature_vector(c))
            row_p = dict(c)
            row_p["image"] = rel
            row_p["pred_class"] = pred_cls
            row_p["confidence"] = round(conf, 4)
            img_preds.append(row_p)
            all_pred_rows.append(row_p)

        pred_bird = sum(1 for p in img_preds if p["pred_class"] == "bird")
        pred_drone = sum(1 for p in img_preds if p["pred_class"] == "drone")
        pred_total = len(img_preds)

        err_t = abs(pred_total - gt_total)
        err_b = abs(pred_bird - gt_bird)
        err_d = abs(pred_drone - gt_drone)
        err_total_list.append(err_t)
        err_bird_list.append(err_b)
        err_drone_list.append(err_d)

        counting_rows.append([rel, gt_bird, pred_bird, err_b, gt_drone, pred_drone, err_d, gt_total, pred_total, err_t])

        img = cv2.imread(str(project_root / rel))
        short_name = Path(rel).parent.name + "_" + Path(rel).name
        vis = draw_annotated_image(img, img_preds, title=Path(rel).name)
        cv2.imwrite(str(ann_out_dir / short_name), vis, [int(cv2.IMWRITE_JPEG_QUALITY), 90])

    with (results_dir / "m3_counting_metrics.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["image", "gt_bird", "pred_bird", "abs_err_bird", "gt_drone", "pred_drone", "abs_err_drone", "gt_total", "pred_total", "abs_err_total"])
        w.writerows(counting_rows)

    with (results_dir / "m3_predictions.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["image", "pred_class", "confidence", "x", "y", "width", "height", "area_px", "aspect_ratio", "solidity", "circularity", "eccentricity", "max_contrast"])
        for p in all_pred_rows:
            w.writerow([
                p["image"], p["pred_class"], p["confidence"], p["x"], p["y"], p["width"], p["height"],
                round(p["area_px"], 1), round(p["aspect_ratio"], 3), round(p["solidity"], 3),
                round(p["circularity"], 3), round(p["eccentricity"], 3), round(p["max_contrast"], 1)
            ])

    comp_samples = [
        "images/input/HighResolution/Drone e Aves 2.jpg",
        "images/input/HighResolution/Aves 4.jpg",
        "images/input/LowResolution/Drone 2.jpg",
        "images/input/LowResolution/Drone 6.jpg",
        "images/input/LowResolution/Nada 1.jpg",
    ]
    make_comparison_grid(project_root, comp_samples, results_dir / "m3_detection_comparison.jpg")

    sf_cases = [
        ("images/input/HighResolution/Drone e Aves 2.jpg", "Sucesso: 1 drone + 1 ave (HR)"),
        ("images/input/HighResolution/Aves 4.jpg", "Sucesso: 7 aves em voo (HR)"),
        ("images/input/LowResolution/Nada 1.jpg", "Sucesso: controle negativo (0 det.)"),
        ("images/input/LowResolution/Drone 2.jpg", "Falha parcial: nuvens + drone pequeno"),
        ("images/input/LowResolution/Drone 3.jpg", "Falha parcial: contraste de nuvem"),
        ("images/input/LowResolution/Aves 3.jpg", "Desafio: bando denso (23 aves)"),
    ]
    make_success_failure_panel(project_root, ann_out_dir, sf_cases, results_dir / "m3_success_failure.jpg")

    summary = {
        "environment": {
            "python": platform.python_version(),
            "opencv": cv2.__version__,
            "numpy": np.__version__,
            "platform": platform.platform(),
            "seed": 42,
        },
        "dataset": {
            "images": len(reviewed_imgs),
            "gt_objects": sum(len(boxes_by_img.get(r, [])) for r in reviewed_imgs),
            "gt_birds": sum(1 for r in reviewed_imgs for g in boxes_by_img.get(r, []) if g["class"] == "bird"),
            "gt_drones": sum(1 for r in reviewed_imgs for g in boxes_by_img.get(r, []) if g["class"] == "drone"),
        },
        "detection_ablation": det_summary,
        "classification_loio_cv": {
            "rule_baseline": cls_rule_metrics,
            "knn_descriptors": cls_knn_metrics,
        },
        "counting_mae": {
            "mae_total": round(float(np.mean(err_total_list)), 4),
            "mae_bird": round(float(np.mean(err_bird_list)), 4),
            "mae_drone": round(float(np.mean(err_drone_list)), 4),
        },
    }
    with (results_dir / "m3_summary.json").open("w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2, ensure_ascii=False)
    return summary


def run_single_image(image_path: Path, annotations_path: Path, project_root: Path, output_dir: Path) -> Dict[str, object]:
    """Executa o pipeline final M3 em uma unica imagem de exemplo e salva imagem anotada + JSON."""
    img = cv2.imread(str(image_path))
    if img is None:
        raise FileNotFoundError(f"Nao foi possivel ler a imagem: {image_path}")

    boxes_by_img, reviewed_imgs = load_annotations(annotations_path)
    rel_target = os.path.relpath(image_path.resolve(), project_root.resolve()) if project_root in image_path.resolve().parents else str(image_path)

    train_X, train_y = [], []
    for rel in reviewed_imgs:
        if rel == rel_target:
            continue
        ref_img = cv2.imread(str(project_root / rel))
        if ref_img is None:
            continue
        comps_ref, _, _ = detect_objects(ref_img, method="m3_final")
        matches, _, _ = match_boxes(comps_ref, boxes_by_img.get(rel, []), iou_threshold=0.3)
        for pi, gi, _ in matches:
            train_X.append(feature_vector(comps_ref[pi]))
            train_y.append(str(boxes_by_img[rel][gi]["class"]))

    clf = StandardizedKNNClassifier(k=3).fit(np.vstack(train_X), train_y)
    comps, _, dt_ms = detect_objects(img, method="m3_final")

    preds = []
    for c in comps:
        pred_cls, conf = clf.predict_one(feature_vector(c))
        p = dict(c)
        p["pred_class"] = pred_cls
        p["confidence"] = round(conf, 4)
        preds.append(p)

    output_dir.mkdir(parents=True, exist_ok=True)
    out_img_path = output_dir / f"annotated_{image_path.name}"
    vis = draw_annotated_image(img, preds, title=image_path.name)
    cv2.imwrite(str(out_img_path), vis, [int(cv2.IMWRITE_JPEG_QUALITY), 92])

    result = {
        "image": str(image_path),
        "elapsed_ms": round(dt_ms, 2),
        "counts": {
            "drone": sum(1 for p in preds if p["pred_class"] == "drone"),
            "bird": sum(1 for p in preds if p["pred_class"] == "bird"),
            "total": len(preds),
        },
        "detections": preds,
        "output_image": str(out_img_path),
    }
    out_json = output_dir / f"result_{image_path.stem}.json"
    with out_json.open("w", encoding="utf-8") as f:
        json.dump(result, f, indent=2, ensure_ascii=False)
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description="Pipeline final M3: deteccao, classificacao e contagem de drones e aves.")
    parser.add_argument("--project-root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--annotations", type=Path, default=None)
    parser.add_argument("--results-dir", type=Path, default=None)
    parser.add_argument("--image", type=Path, default=None, help="Executa inferencia em uma unica imagem de exemplo.")
    parser.add_argument("--output-dir", type=Path, default=Path("results/single_run"))
    args = parser.parse_args()

    ann_path = args.annotations or (args.project_root / "data/object_annotations.csv")
    res_dir = args.results_dir or (args.project_root / "results")

    if args.image is not None:
        res = run_single_image(args.image, ann_path, args.project_root, args.output_dir)
        print(json.dumps(res["counts"], ensure_ascii=False))
        print(f"Saida salva em: {res['output_image']}")
    else:
        summary = run_evaluation(args.project_root, ann_path, res_dir)
        print(json.dumps(summary, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
