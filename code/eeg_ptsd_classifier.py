"""
P4: EEG Educational PTSD Markers
Simulate EEG data for 200 participants (100 PTSD-positive, 100 controls)
across 5 cognitive stress tasks. Extract spectral, entropy, and
cross-frequency coupling features. Train classifier and map brain markers.

Libraries used: numpy, scipy, antropy, PyWavelets, mne, sklearn, matplotlib
"""

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import seaborn as sns
from scipy import signal as sig
from scipy.stats import ttest_ind, mannwhitneyu
import pywt
import antropy as ant
from sklearn.preprocessing import StandardScaler
from sklearn.model_selection import StratifiedKFold, cross_val_score
from sklearn.ensemble import RandomForestClassifier, GradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (roc_auc_score, roc_curve,
                              classification_report, confusion_matrix)
import warnings, json
from pathlib import Path

warnings.filterwarnings("ignore")

BASE    = Path(__file__).parent
FIG_DIR = BASE / "figures"
RES_DIR = BASE / "results"
FIG_DIR.mkdir(exist_ok=True)
RES_DIR.mkdir(exist_ok=True)

RNG = np.random.default_rng(42)

plt.rcParams.update({"figure.dpi": 150, "font.size": 11,
                      "axes.spines.top": False, "axes.spines.right": False,
                      "axes.grid": True, "grid.alpha": 0.3})
PALETTE = ["#2196F3", "#FF5722", "#4CAF50", "#9C27B0", "#FF9800", "#00BCD4"]

# EEG setup
FS        = 256        # Hz
DURATION  = 30         # seconds per task epoch
N_SAMPLES = FS * DURATION
N_CH      = 16
N_PTSD    = 100
N_CTRL    = 100
N_SUBJ    = N_PTSD + N_CTRL

# Channel labels (10-20 system, 16-channel)
CH_NAMES = ["Fp1","Fp2","F3","F4","C3","C4","P3","P4",
             "O1","O2","F7","F8","T7","T8","P7","P8"]

# EEG frequency bands
BANDS = {
    "delta": (1, 4),
    "theta": (4, 8),
    "alpha": (8, 13),
    "beta":  (13, 30),
    "gamma": (30, 45),
}

# 5 cognitive/stress tasks
TASKS = ["Rest", "Memory", "Attention", "Stress", "Recovery"]


# ─────────────────────────────────────────────────────────────────────────────
# 1. SYNTHETIC EEG GENERATOR
# ─────────────────────────────────────────────────────────────────────────────

def _oscillation(freq: float, n: int, fs: int, amp: float = 1.0) -> np.ndarray:
    """Sinusoidal component + phase noise."""
    t = np.arange(n) / fs
    phase = RNG.uniform(0, 2 * np.pi)
    return amp * np.sin(2 * np.pi * freq * t + phase)


def generate_eeg_epoch(ptsd: bool, task: str,
                        ch_idx: int = 0) -> np.ndarray:
    """
    Generate one 30-s EEG epoch for a single channel.
    PTSD subjects show:
      - Elevated theta (4-8 Hz) in frontal channels during stress
      - Reduced alpha (8-13 Hz) — less relaxed baseline
      - Increased gamma (>30 Hz) — hyperarousal
      - Enhanced delta during rest (disrupted sleep architecture)
    """
    n = N_SAMPLES
    is_frontal = ch_idx < 4   # Fp1, Fp2, F3, F4

    # Base pink noise (1/f^2)
    noise = RNG.normal(0, 1, n)
    b, a  = sig.butter(4, [0.5, 60], btype="band", fs=FS)
    noise = sig.filtfilt(b, a, noise)

    eeg = noise * 5.0  # µV scale

    if ptsd:
        # --- PTSD signature ---
        delta_amp = 3.0 if task == "Rest" else 1.5
        theta_amp = (4.5 if is_frontal else 2.0) * (1.5 if task == "Stress" else 1.0)
        alpha_amp = 1.0   # suppressed alpha
        beta_amp  = 2.5
        gamma_amp = (3.0 if task in ["Stress", "Memory"] else 1.5)
    else:
        # --- Control signature ---
        delta_amp = 1.5 if task == "Rest" else 0.8
        theta_amp = 1.5
        alpha_amp = (3.5 if task in ["Rest", "Recovery"] else 2.0)  # strong alpha
        beta_amp  = 1.8
        gamma_amp = 1.0

    # Compose oscillations
    eeg += _oscillation(2.5,  n, FS, delta_amp)
    eeg += _oscillation(6.0,  n, FS, theta_amp)
    eeg += _oscillation(10.0, n, FS, alpha_amp)
    eeg += _oscillation(20.0, n, FS, beta_amp)
    eeg += _oscillation(40.0, n, FS, gamma_amp)

    # Eye blink artifacts in frontal channels
    if is_frontal:
        n_blinks = RNG.integers(2, 8)
        for _ in range(n_blinks):
            t0 = RNG.integers(FS, n - FS)
            blink = np.zeros(n)
            blink_w = RNG.integers(FS // 8, FS // 4)
            blink[t0:t0+blink_w] = RNG.normal(150, 30)
            eeg += blink

    return eeg.astype(np.float32)


def simulate_subject(ptsd: bool) -> dict:
    """
    Returns dict with EEG for all tasks and all channels.
    Shape: {task: np.ndarray (n_ch × n_samples)}
    """
    data = {}
    for task in TASKS:
        epoch = np.zeros((N_CH, N_SAMPLES), dtype=np.float32)
        for ch in range(N_CH):
            epoch[ch] = generate_eeg_epoch(ptsd, task, ch)
        data[task] = epoch
    return data


# ─────────────────────────────────────────────────────────────────────────────
# 2. FEATURE EXTRACTION
# ─────────────────────────────────────────────────────────────────────────────

def bandpower(x: np.ndarray, fs: int, fmin: float, fmax: float) -> float:
    """Welch-based band power."""
    freqs, psd = sig.welch(x, fs=fs, nperseg=fs * 2)
    idx = (freqs >= fmin) & (freqs <= fmax)
    return float(np.trapezoid(psd[idx], freqs[idx]))


def theta_alpha_ratio(x: np.ndarray, fs: int) -> float:
    t = bandpower(x, fs, *BANDS["theta"])
    a = bandpower(x, fs, *BANDS["alpha"])
    return t / (a + 1e-9)


def perm_entropy(x: np.ndarray) -> float:
    """Permutation entropy (antropy)."""
    try:
        return float(ant.perm_entropy(x, normalize=True))
    except Exception:
        return float("nan")


def sample_entropy(x: np.ndarray) -> float:
    try:
        return float(ant.sample_entropy(x))
    except Exception:
        return float("nan")


def lziv_complexity(x: np.ndarray) -> float:
    try:
        return float(ant.lziv_complexity(x > np.median(x), normalize=True))
    except Exception:
        return float("nan")


def wavelet_energy(x: np.ndarray) -> dict:
    """Discrete wavelet transform sub-band energies (db4, level 5)."""
    coeffs = pywt.wavedec(x, "db4", level=5)
    energies = {}
    band_names = ["gamma", "beta", "alpha", "theta", "delta"]
    for i, c in enumerate(coeffs[1:]):
        name = band_names[i] if i < len(band_names) else f"L{i}"
        energies[f"dwt_{name}"] = float(np.sum(c**2))
    return energies


def theta_gamma_pac(theta_sig: np.ndarray, gamma_sig: np.ndarray,
                     fs: int) -> float:
    """
    Phase-Amplitude Coupling (PAC) between theta phase and gamma amplitude.
    Uses modulation index (MI) approximation.
    """
    # Theta phase
    b_t, a_t = sig.butter(4, BANDS["theta"], btype="band", fs=fs)
    theta_filt = sig.filtfilt(b_t, a_t, theta_sig)
    theta_phase = np.angle(sig.hilbert(theta_filt))

    # Gamma amplitude envelope
    b_g, a_g = sig.butter(4, BANDS["gamma"], btype="band", fs=fs)
    gamma_filt = sig.filtfilt(b_g, a_g, gamma_sig)
    gamma_amp  = np.abs(sig.hilbert(gamma_filt))

    # MI (Tort et al. 2010): bin phase, measure amplitude concentration
    n_bins = 18
    phase_bins = np.linspace(-np.pi, np.pi, n_bins + 1)
    amp_means  = np.zeros(n_bins)
    for k in range(n_bins):
        idx = (theta_phase >= phase_bins[k]) & (theta_phase < phase_bins[k+1])
        amp_means[k] = gamma_amp[idx].mean() if idx.sum() > 0 else 0
    # KL-divergence from uniform
    p = amp_means / (amp_means.sum() + 1e-9)
    uniform = np.ones(n_bins) / n_bins
    mi = np.sum(p * np.log((p + 1e-9) / uniform)) / np.log(n_bins)
    return float(np.clip(mi, 0, 1))


def extract_features(eeg_data: dict, subject_id: int,
                      ptsd_label: bool) -> dict:
    """
    Extract all features from one subject's multi-task EEG.
    Returns flat feature dict.
    """
    feats = {"subject_id": subject_id, "ptsd": int(ptsd_label)}

    for task in TASKS:
        epoch = eeg_data[task]   # (N_CH, N_SAMPLES)

        # Frontal channels average (Fp1, Fp2, F3, F4)
        frontal = epoch[:4].mean(axis=0)
        # Parietal/occipital average
        parietal = epoch[6:10].mean(axis=0)

        # Band powers
        for band, (lo, hi) in BANDS.items():
            feats[f"{task}_{band}_frontal"] = bandpower(frontal, FS, lo, hi)
            feats[f"{task}_{band}_parietal"] = bandpower(parietal, FS, lo, hi)

        # Theta/alpha ratio (frontal — PTSD marker)
        feats[f"{task}_theta_alpha_frontal"] = theta_alpha_ratio(frontal, FS)

        # Entropy features (frontal)
        feats[f"{task}_perm_entropy"]   = perm_entropy(frontal)
        feats[f"{task}_lziv_complexity"] = lziv_complexity(frontal)

        # Wavelet energies
        dwt = wavelet_energy(frontal)
        for k, v in dwt.items():
            feats[f"{task}_{k}"] = v

        # PAC (theta-gamma) — frontal
        feats[f"{task}_pac_theta_gamma"] = theta_gamma_pac(frontal, frontal, FS)

    return feats


# ─────────────────────────────────────────────────────────────────────────────
# 3. CLASSIFICATION
# ─────────────────────────────────────────────────────────────────────────────

def classify(df: pd.DataFrame) -> dict:
    feat_cols = [c for c in df.columns if c not in ("subject_id","ptsd")]
    X = df[feat_cols].values
    y = df["ptsd"].values

    X = np.nan_to_num(X, nan=0.0)

    scaler = StandardScaler()
    X_sc   = scaler.fit_transform(X)

    models = {
        "LogReg": LogisticRegression(max_iter=500, C=0.1, random_state=42),
        "RF":     RandomForestClassifier(n_estimators=100, random_state=42),
        "GBM":    GradientBoostingClassifier(n_estimators=100, random_state=42),
    }

    cv = StratifiedKFold(5, shuffle=True, random_state=42)
    results = {}
    for name, model in models.items():
        aucs = cross_val_score(model, X_sc, y, cv=cv,
                                scoring="roc_auc", n_jobs=1)
        results[name] = {"mean_auc": float(aucs.mean()),
                          "std_auc":  float(aucs.std())}
        print(f"    {name:<8s}: AUC = {aucs.mean():.4f} ± {aucs.std():.4f}")

    # Final RF model
    rf = RandomForestClassifier(n_estimators=200, random_state=42)
    rf.fit(X_sc, y)
    y_prob = rf.predict_proba(X_sc)[:, 1]
    y_pred = (y_prob > 0.5).astype(int)

    auc_final = roc_auc_score(y, y_prob)
    report    = classification_report(y, y_pred, output_dict=True)

    importances = pd.Series(rf.feature_importances_, index=feat_cols)\
                    .sort_values(ascending=False)

    return {
        "cv_results": results,
        "final_auc": auc_final,
        "classification_report": report,
        "feature_importances": importances,
        "X_sc": X_sc, "y": y, "y_prob": y_prob,
        "feat_cols": feat_cols,
    }


# ─────────────────────────────────────────────────────────────────────────────
# 4. FIGURES
# ─────────────────────────────────────────────────────────────────────────────

def plot_all(df: pd.DataFrame, clf_res: dict):
    print("\n  ── Plotting figures ──")

    feat_cols  = clf_res["feat_cols"]
    y          = clf_res["y"]
    y_prob     = clf_res["y_prob"]
    importances = clf_res["feature_importances"]

    # ── Figure 1: EEG example traces ─────────────────────────────────────
    fig, axes = plt.subplots(2, 3, figsize=(16, 8))
    fig.suptitle("P4: Synthetic EEG Traces — PTSD vs Control",
                 fontweight="bold", fontsize=13)
    t = np.arange(N_SAMPLES) / FS

    # Generate one example epoch for display
    ctrl_eeg  = generate_eeg_epoch(False, "Stress", ch_idx=0)
    ptsd_eeg  = generate_eeg_epoch(True,  "Stress", ch_idx=0)

    for col, (eeg, label, color) in enumerate([
        (ctrl_eeg,  "Control — Stress", PALETTE[0]),
        (ptsd_eeg,  "PTSD — Stress",    PALETTE[1]),
    ]):
        axes[0, col].plot(t[:FS*5], eeg[:FS*5], lw=0.6, color=color)
        axes[0, col].set_title(f"{label}\nFrontal (Fp1), first 5s")
        axes[0, col].set_xlabel("Time (s)"); axes[0, col].set_ylabel("µV")

        # PSD
        freqs_, psd_ = sig.welch(eeg, fs=FS, nperseg=FS*2)
        axes[1, col].semilogy(freqs_[:100], psd_[:100], color=color)
        for band, (lo, hi) in BANDS.items():
            axes[1, col].axvspan(lo, hi, alpha=0.1)
        axes[1, col].set_xlabel("Frequency (Hz)")
        axes[1, col].set_ylabel("PSD (µV²/Hz)")
        axes[1, col].set_title(f"{label}\nPSD")
        axes[1, col].set_xlim(0, 60)

    # Rest vs Stress
    rest_ctrl  = generate_eeg_epoch(False, "Rest", 2)
    stress_ctrl = generate_eeg_epoch(False, "Stress", 2)
    freqs_, psd_r = sig.welch(rest_ctrl,   fs=FS, nperseg=FS*2)
    _,       psd_s = sig.welch(stress_ctrl, fs=FS, nperseg=FS*2)
    axes[0, 2].semilogy(freqs_[:80], psd_r[:80], label="Rest",   color=PALETTE[2])
    axes[0, 2].semilogy(freqs_[:80], psd_s[:80], label="Stress", color=PALETTE[3])
    axes[0, 2].set_title("Control: Rest vs Stress PSD")
    axes[0, 2].set_xlabel("Frequency (Hz)"); axes[0, 2].legend()
    axes[0, 2].set_xlim(0, 60)

    rest_ptsd  = generate_eeg_epoch(True, "Rest",   2)
    stress_ptsd = generate_eeg_epoch(True, "Stress", 2)
    _, psd_rp = sig.welch(rest_ptsd,   fs=FS, nperseg=FS*2)
    _, psd_sp = sig.welch(stress_ptsd, fs=FS, nperseg=FS*2)
    axes[1, 2].semilogy(freqs_[:80], psd_rp[:80], label="Rest",   color=PALETTE[4])
    axes[1, 2].semilogy(freqs_[:80], psd_sp[:80], label="Stress", color=PALETTE[1])
    axes[1, 2].set_title("PTSD: Rest vs Stress PSD")
    axes[1, 2].set_xlabel("Frequency (Hz)"); axes[1, 2].legend()
    axes[1, 2].set_xlim(0, 60)

    plt.tight_layout()
    plt.savefig(FIG_DIR / "01_eeg_traces_psd.png", bbox_inches="tight")
    plt.close()
    print("    ✓ 01_eeg_traces_psd.png")

    # ── Figure 2: Band power group comparisons ────────────────────────────
    fig, axes = plt.subplots(2, 3, figsize=(16, 9))
    fig.suptitle("P4: Band Power Group Comparison — PTSD vs Control (Stress Task)",
                 fontweight="bold", fontsize=13)

    ptsd_mask    = df["ptsd"] == 1
    ctrl_mask    = df["ptsd"] == 0
    task_compare = "Stress"

    band_list  = list(BANDS.keys())
    region_list = ["frontal", "parietal"]

    for ax_idx, (band, region) in enumerate(
        [(b, r) for b in band_list[:3] for r in region_list[:1]]
        + [("theta", "parietal"), ("alpha", "parietal"), ("theta_alpha_frontal", None)]
    ):
        ax = axes.flat[ax_idx]
        if region:
            col = f"{task_compare}_{band}_{region}"
        else:
            col = f"{task_compare}_{band}"
        if col not in df.columns:
            ax.set_visible(False); continue

        data_ptsd = df[ptsd_mask][col].dropna()
        data_ctrl = df[ctrl_mask][col].dropna()
        _, pval = mannwhitneyu(data_ptsd, data_ctrl, alternative="two-sided")

        ax.boxplot([data_ctrl.values, data_ptsd.values],
                   labels=["Control", "PTSD"],
                   patch_artist=True,
                   boxprops=dict(facecolor="lightblue"),
                   medianprops=dict(color="red", lw=2))
        title = col.replace(f"{task_compare}_","").replace("_frontal","(F)").replace("_parietal","(P)")
        ax.set_title(f"{title}\np={pval:.4f} {'*' if pval<0.05 else ''}")
        ax.set_ylabel("Power (µV²/Hz)" if "pac" not in col else "MI")

    plt.tight_layout()
    plt.savefig(FIG_DIR / "02_band_power_comparison.png", bbox_inches="tight")
    plt.close()
    print("    ✓ 02_band_power_comparison.png")

    # ── Figure 3: Model comparison & ROC ─────────────────────────────────
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    fig.suptitle("P4: PTSD EEG Classification — Model Performance",
                 fontweight="bold", fontsize=13)

    model_names = list(clf_res["cv_results"].keys())
    means = [clf_res["cv_results"][m]["mean_auc"] for m in model_names]
    stds  = [clf_res["cv_results"][m]["std_auc"]  for m in model_names]

    axes[0].bar(model_names, means, yerr=stds, capsize=6,
                color=PALETTE[:len(model_names)], alpha=0.85, edgecolor="white")
    axes[0].set_ylim(0.5, 1.0)
    axes[0].set_ylabel("5-Fold CV ROC-AUC")
    axes[0].set_title("Model Comparison (5-fold CV)")
    for i, (m, s) in enumerate(zip(means, stds)):
        axes[0].text(i, m + s + 0.01, f"{m:.3f}", ha="center", fontsize=10)

    fpr, tpr, _ = roc_curve(y, y_prob)
    auc_val = clf_res["final_auc"]
    axes[1].plot(fpr, tpr, lw=2.5, color=PALETTE[0], label=f"RF AUC = {auc_val:.3f}")
    axes[1].fill_between(fpr, tpr, alpha=0.15, color=PALETTE[0])
    axes[1].plot([0,1],[0,1],"--", color="gray", lw=1)
    axes[1].set_xlabel("False Positive Rate")
    axes[1].set_ylabel("True Positive Rate")
    axes[1].set_title("ROC Curve — RF Classifier")
    axes[1].legend()

    plt.tight_layout()
    plt.savefig(FIG_DIR / "03_classification_roc.png", bbox_inches="tight")
    plt.close()
    print("    ✓ 03_classification_roc.png")

    # ── Figure 4: Feature importances ────────────────────────────────────
    fig, ax = plt.subplots(figsize=(12, 7))
    top20 = importances.head(20)
    colors_fi = [PALETTE[1] if "theta" in n or "gamma" in n or "pac" in n
                 else PALETTE[0] for n in top20.index]
    top20.plot(kind="barh", ax=ax, color=colors_fi[::-1], edgecolor="white")
    ax.invert_yaxis()
    ax.set_title("P4: Top-20 Feature Importances (Random Forest)\n"
                  "Red = theta/gamma/PAC features (PTSD markers)",
                  fontweight="bold")
    ax.set_xlabel("Feature Importance (Gini)")

    plt.tight_layout()
    plt.savefig(FIG_DIR / "04_feature_importance.png", bbox_inches="tight")
    plt.close()
    print("    ✓ 04_feature_importance.png")

    # ── Figure 5: Task-wise profile (theta-alpha ratio) ───────────────────
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    fig.suptitle("P4: Task-Wise Theta/Alpha Ratio — PTSD Biomarker Profile",
                 fontweight="bold", fontsize=13)

    ta_cols = [f"{t}_theta_alpha_frontal" for t in TASKS]
    ctrl_ta = df[ctrl_mask][ta_cols].mean()
    ptsd_ta = df[ptsd_mask][ta_cols].mean()
    ctrl_se = df[ctrl_mask][ta_cols].sem()
    ptsd_se = df[ptsd_mask][ta_cols].sem()

    x = np.arange(len(TASKS))
    w = 0.35
    axes[0].bar(x - w/2, ctrl_ta.values, w, yerr=ctrl_se.values, capsize=4,
                label="Control", color=PALETTE[0], alpha=0.85, edgecolor="white")
    axes[0].bar(x + w/2, ptsd_ta.values, w, yerr=ptsd_se.values, capsize=4,
                label="PTSD",    color=PALETTE[1], alpha=0.85, edgecolor="white")
    axes[0].set_xticks(x); axes[0].set_xticklabels(TASKS)
    axes[0].set_ylabel("θ/α Ratio (Frontal)")
    axes[0].set_title("θ/α Ratio by Task (Higher = PTSD signature)")
    axes[0].legend()

    # PAC across tasks
    pac_cols = [f"{t}_pac_theta_gamma" for t in TASKS]
    ctrl_pac = df[ctrl_mask][pac_cols].mean()
    ptsd_pac = df[ptsd_mask][pac_cols].mean()
    ctrl_pac_se = df[ctrl_mask][pac_cols].sem()
    ptsd_pac_se = df[ptsd_mask][pac_cols].sem()

    axes[1].plot(TASKS, ctrl_pac.values, "o--", color=PALETTE[0], label="Control", lw=2)
    axes[1].plot(TASKS, ptsd_pac.values, "s-",  color=PALETTE[1], label="PTSD",    lw=2)
    axes[1].fill_between(TASKS,
                          ctrl_pac - ctrl_pac_se,
                          ctrl_pac + ctrl_pac_se, alpha=0.2, color=PALETTE[0])
    axes[1].fill_between(TASKS,
                          ptsd_pac - ptsd_pac_se,
                          ptsd_pac + ptsd_pac_se, alpha=0.2, color=PALETTE[1])
    axes[1].set_ylabel("PAC Modulation Index")
    axes[1].set_title("θ-γ Phase-Amplitude Coupling\n(Higher in PTSD = hyperarousal)")
    axes[1].legend()

    plt.tight_layout()
    plt.savefig(FIG_DIR / "05_task_profiles.png", bbox_inches="tight")
    plt.close()
    print("    ✓ 05_task_profiles.png")

    # ── Figure 6: Brain heatmap (channel × band power) ───────────────────
    fig, axes = plt.subplots(1, 2, figsize=(14, 6))
    fig.suptitle("P4: EEG Band Power Topography Matrix — PTSD Contrast",
                 fontweight="bold", fontsize=13)

    # Compute band power per channel for one subject in Stress task
    rng_ex = np.random.default_rng(7)
    ctrl_topo  = np.zeros((N_CH, 5))
    ptsd_topo  = np.zeros((N_CH, 5))
    for ch_i, ch in enumerate(CH_NAMES):
        for b_i, (band, (lo, hi)) in enumerate(BANDS.items()):
            c_eeg = generate_eeg_epoch(False, "Stress", ch_i)
            p_eeg = generate_eeg_epoch(True,  "Stress", ch_i)
            ctrl_topo[ch_i, b_i] = bandpower(c_eeg, FS, lo, hi)
            ptsd_topo[ch_i, b_i] = bandpower(p_eeg, FS, lo, hi)

    contrast = np.log(ptsd_topo + 1e-9) - np.log(ctrl_topo + 1e-9)

    sns.heatmap(ctrl_topo, ax=axes[0], xticklabels=list(BANDS.keys()),
                yticklabels=CH_NAMES, cmap="viridis",
                cbar_kws={"label": "Power (µV²/Hz)"})
    axes[0].set_title("Control: Band Power by Channel")
    axes[0].set_xlabel("Frequency Band"); axes[0].set_ylabel("EEG Channel")

    sns.heatmap(contrast, ax=axes[1], center=0,
                xticklabels=list(BANDS.keys()),
                yticklabels=CH_NAMES, cmap="RdBu_r",
                cbar_kws={"label": "Log Ratio (PTSD/Ctrl)"})
    axes[1].set_title("PTSD vs Control: Log Contrast\n"
                       "(Red=PTSD elevated, Blue=PTSD suppressed)")
    axes[1].set_xlabel("Frequency Band"); axes[1].set_ylabel("EEG Channel")

    plt.tight_layout()
    plt.savefig(FIG_DIR / "06_topography_heatmap.png", bbox_inches="tight")
    plt.close()
    print("    ✓ 06_topography_heatmap.png")
    print(f"\n  All 6 figures saved → {FIG_DIR}/")


# ─────────────────────────────────────────────────────────────────────────────
# MAIN
# ─────────────────────────────────────────────────────────────────────────────

def run():
    print("=" * 60)
    print("P4: EEG EDUCATIONAL PTSD MARKERS")
    print("=" * 60 + "\n")

    print("STEP 1 ▶ Simulating EEG for 200 subjects (16ch × 5 tasks × 30s)...")
    all_feats = []
    for i in range(N_PTSD):
        if i % 20 == 0:
            print(f"    PTSD subjects: {i}/{N_PTSD}")
        data  = simulate_subject(ptsd=True)
        feats = extract_features(data, subject_id=i, ptsd_label=True)
        all_feats.append(feats)

    for i in range(N_CTRL):
        if i % 20 == 0:
            print(f"    Control subjects: {i}/{N_CTRL}")
        data  = simulate_subject(ptsd=False)
        feats = extract_features(data, subject_id=N_PTSD + i, ptsd_label=False)
        all_feats.append(feats)

    df = pd.DataFrame(all_feats)
    print(f"  Feature matrix: {df.shape[0]} subjects × {df.shape[1]-2} features")
    df.to_csv(RES_DIR / "eeg_features.csv", index=False)

    print("\nSTEP 2 ▶ Statistical group comparison...")
    feat_cols = [c for c in df.columns if c not in ("subject_id", "ptsd")]
    sig_feats = []
    for col in feat_cols:
        ptsd_vals = df[df["ptsd"]==1][col].dropna()
        ctrl_vals = df[df["ptsd"]==0][col].dropna()
        if len(ptsd_vals) < 5 or len(ctrl_vals) < 5:
            continue
        _, p = mannwhitneyu(ptsd_vals, ctrl_vals, alternative="two-sided")
        if p < 0.05:
            sig_feats.append(col)
    print(f"  Significant features (p<0.05, uncorrected): {len(sig_feats)} / {len(feat_cols)}")

    print("\nSTEP 3 ▶ Classification (5-fold CV)...")
    clf_res = classify(df)
    print(f"  Best final RF AUC: {clf_res['final_auc']:.4f}")

    print("\nSTEP 4 ▶ Plotting...")
    plot_all(df, clf_res)

    results = {
        "n_subjects": N_SUBJ,
        "n_features": len(feat_cols),
        "n_significant_features": len(sig_feats),
        "cv_results": clf_res["cv_results"],
        "final_auc": clf_res["final_auc"],
    }
    with open(RES_DIR / "results.json", "w") as f:
        json.dump(results, f, indent=2, default=float)

    print("\n" + "=" * 60)
    print("P4 COMPLETE  ✓")
    print(f"  Subjects:          {N_SUBJ} (PTSD={N_PTSD}, Ctrl={N_CTRL})")
    print(f"  Features:          {len(feat_cols)}")
    print(f"  Sig. features:     {len(sig_feats)}")
    print(f"  RF AUC:            {clf_res['final_auc']:.4f}")
    top3 = clf_res["feature_importances"].head(3)
    for name, imp in top3.items():
        print(f"  Top feature:       {name} ({imp:.4f})")
    print("=" * 60)


if __name__ == "__main__":
    run()
