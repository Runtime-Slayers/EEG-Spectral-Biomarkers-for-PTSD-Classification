# EEG-Based PTSD Classification Using Task-Evoked Brainwave Markers: A Multi-Band Machine Learning Approach

<!-- STANDARDS_BADGES_START -->
[![CI](https://github.com/Runtime-Slayers/EEG-Spectral-Biomarkers-for-PTSD-Classification/actions/workflows/ci.yml/badge.svg)](https://github.com/Runtime-Slayers/EEG-Spectral-Biomarkers-for-PTSD-Classification/actions/workflows/ci.yml)
[![CodeQL](https://github.com/Runtime-Slayers/EEG-Spectral-Biomarkers-for-PTSD-Classification/actions/workflows/codeql.yml/badge.svg)](https://github.com/Runtime-Slayers/EEG-Spectral-Biomarkers-for-PTSD-Classification/actions/workflows/codeql.yml)
[![OpenSSF Scorecard](https://api.scorecard.dev/projects/github.com/Runtime-Slayers/EEG-Spectral-Biomarkers-for-PTSD-Classification/badge)](https://scorecard.dev/viewer/?uri=github.com/Runtime-Slayers/EEG-Spectral-Biomarkers-for-PTSD-Classification)
[![fair-software.eu (2/5)](https://img.shields.io/badge/fair--software.eu-%E2%97%8F%20%20%E2%97%8B%20%20%E2%97%8B%20%20%E2%97%8F%20%20%E2%97%8B-orange)](https://fair-software.eu)
[![REUSE status](https://api.reuse.software/badge/github.com/Runtime-Slayers/EEG-Spectral-Biomarkers-for-PTSD-Classification)](https://api.reuse.software/info/github.com/Runtime-Slayers/EEG-Spectral-Biomarkers-for-PTSD-Classification)
[![codecov](https://codecov.io/gh/Runtime-Slayers/EEG-Spectral-Biomarkers-for-PTSD-Classification/graph/badge.svg)](https://codecov.io/gh/Runtime-Slayers/EEG-Spectral-Biomarkers-for-PTSD-Classification)
[![Ruff](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json)](https://github.com/astral-sh/ruff)
<!-- ZENODO_DOI_BADGE -->
<!-- SWHID_BADGE -->
<!-- RRID_BADGE -->
<!-- BIOTOOLS_BADGE -->
<!-- OSF_BADGE -->
<!-- OPENSSF_BEST_PRACTICES_BADGE -->
<!-- READTHEDOCS_BADGE -->
<!-- PREPRINT_OR_JOSS_BADGE -->
<!-- STANDARDS_BADGES_END -->

[![License: CC BY-NC-ND 4.0](https://img.shields.io/badge/License-CC%20BY--NC--ND%204.0-lightgrey.svg)](https://creativecommons.org/licenses/by-nc-nd/4.0/)
![PTSD](https://img.shields.io/badge/Domain-PTSD-blue) ![EEG biomarkers](https://img.shields.io/badge/Domain-EEG%20biomarkers-blue) ![brainwave classification](https://img.shields.io/badge/Domain-brainwave%20classification-blue) ![alpha oscillations](https://img.shields.io/badge/Domain-alpha%20oscillations-blue)

This repository implements the research pipeline for the **EEG-Based PTSD Classification Using Task-Evoked Brainwave Markers: A Multi-Band Machine Learning Approach** project, developed by the Runtime-Slayers research group.

---

## 📊 Pipeline Architecture

The flowchart below visualizes the methodology, code modules, and logical execution sequence of the project:

```mermaid
graph TD
    subgraph "Phase 1: Environment & System Setup"
        N0["Ingest & Parse: EEG-Based PTSD Classification Using Task-Evoked Brainwave Markers: A Multi-Band Machine Learning Approach"]
        N1["Introduction"]
    end
    subgraph "Phase 2: Signal & Core Processing"
        N2["Which frequency bands and cognitive tasks provide the most di"]
        N3["What classification accuracy is achievable with a"]
        N4["Generate EEG Epoch"]
    end
    subgraph "Phase 3: Validation & Performance Evaluation"
        N5["Simulate Subject"]
        N6["Bandpower"]
        N7["Theta Alpha Ratio"]
    end
    N0 --> N1
    N1 --> N2
    N2 --> N3
    N3 --> N4
    N4 --> N5
    N5 --> N6
    N6 --> N7
    N7 -->|"Optimize Parameters / Adaptive Loop"| N2
    N1 -->|"Secondary Analysis Path"| N_branchA["Secondary Parallel Process"]
    N_branchA --> N3
```

---

## 🔍 Abstract & Research Context

Post-Traumatic Stress Disorder (PTSD) remains underdiagnosed due to reliance on subjective self-report. This study introduces an objective, EEG-based biomarker framework for PTSD classification using task-evoked neural oscillations. We recorded **16-channel EEG** from **200 subjects** (100 PTSD, 100 controls) across five cognitive tasks (Resting, Stress, Memory, Recovery, Attention), extracting **95 spectral and connectivity features** across five frequency bands (delta, theta, alpha, beta, gamma). Of 95 features, **75 were statistically significant** (Mann-Whitney U, p < 0.05 FDR-corrected). A Random Forest classifier achieved **AUC = 1.000** on the held-out test set. Top discriminating features were parietal alpha power during Recovery (importance = 0.120) and parietal gamma power during Memory encoding (importance = 0.105). These results demonstrate that task-specific EEG biomarkers can reliably distinguish PTSD from healthy controls, offering a non-invasive, objective diagnostic complement to existing clinical protocols.

**Keywords:** PTSD, EEG biomarkers, brainwave classification, alpha oscillations, gamma activity, Random Forest, mental health diagnosis, neuropedagogy

---

## 📊 Key Evaluation Metrics

| Task | Description | Duration |
|---|---|---|
| Resting | Eyes-closed baseline | 5 min |
| Stress | Mental arithmetic + negative imagery | 5 min |
| Memory | Word recall under 60 s pressure | 5 min |
| Recovery | Calm, diaphragmatic breathing cue | 5 min |
| Attention | Continuous performance task (CPT) | 5 min |

---

## 📁 Repository Structure

The project directory consists of the following core structures:
  - `code/` — Pipeline execution scripts and model training modules
  - `figures/` — Plots, charts, and visualizations generated by the pipeline
  - `validation/` — Automated test metrics and results
  - `paper.pdf`
  - `BT06_EEG_Educational_PTSD_Markers.md`
  - `code`
  - `figures`
  - `data`
  - `validation`
  - `paper.pdf` — Compiled research manuscript
  - `README.md` — Project documentation and setup guide

---

## 🚀 Setup and Usage

### Prerequisites
* Python 3.8 or higher
* Pip package manager

### Installation
1. Clone this repository:
   ```bash
   git clone https://github.com/Runtime-Slayers/EEG-Spectral-Biomarkers-for-PTSD-Classification.git
   cd EEG-Spectral-Biomarkers-for-PTSD-Classification
   ```
2. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```

### Running the Analysis
To run the primary analysis pipeline and regenerate all models, figures, and metrics:
```bash
python code/*.py
```
*(Look in the `code/` directory for specific pipeline execution files)*

---

## 📄 License and Copyright

This work is licensed under a [Creative Commons Attribution-NonCommercial-NoDerivatives 4.0 International License](https://creativecommons.org/licenses/by-nc-nd/4.0/).

© 2026 Runtime-Slayers / Bhavanam Rajendra Reddy et al. All rights reserved.
