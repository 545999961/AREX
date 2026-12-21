#!/usr/bin/env bash
# Build the BioMysteryBench "agent" bioinformatics conda environment and fetch SciAgent-Skills.
# No root privileges required! Works with micromamba, mamba, or conda.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ENV_PREFIX="${BMB_AGENT_ENV_PREFIX:-${HERE}/env_agent}"
SKILLS_DIR="${SCIAGENT_SKILLS_DIR:-${HERE}/skills}"
SKILLS_REPO="${SCIAGENT_SKILLS_REPO:-https://github.com/jaechang-hits/SciAgent-Skills.git}"
TOOLS_CACHE="${HERE}/.setup_tools"

echo "=== [1/2] Setting up SciAgent-Skills at ${SKILLS_DIR} ==="
if [[ -d "${SKILLS_DIR}" ]] && find "${SKILLS_DIR}" -iname "SKILL.md" | grep -q .; then
  echo "SciAgent-Skills already present at ${SKILLS_DIR}."
else
  tmp_clone="$(mktemp -d)"
  trap 'rm -rf "${tmp_clone}"' EXIT
  git clone --depth 1 "${SKILLS_REPO}" "${tmp_clone}/SciAgent-Skills"
  mkdir -p "${SKILLS_DIR}"
  cp -a "${tmp_clone}/SciAgent-Skills/skills/." "${SKILLS_DIR}/"
  echo "Installed SciAgent-Skills into ${SKILLS_DIR}."
fi

echo "=== [2/2] Building bioinformatics 'agent' environment at ${ENV_PREFIX} ==="
if [[ -x "${ENV_PREFIX}/bin/python" ]]; then
  echo "Agent environment already exists at ${ENV_PREFIX}."
else
  CONDA_BIN=""
  if command -v micromamba >/dev/null 2>&1; then
    CONDA_BIN="micromamba"
  elif command -v mamba >/dev/null 2>&1; then
    CONDA_BIN="mamba"
  elif command -v conda >/dev/null 2>&1; then
    CONDA_BIN="conda"
  else
    echo "Installing standalone micromamba binary into ${TOOLS_CACHE}..."
    mkdir -p "${TOOLS_CACHE}"
    OS_ARCH="linux-64"
    if [[ "$(uname -s)" == "Darwin" ]]; then
      OS_ARCH="osx-$( [[ "$(uname -m)" == "arm64" ]] && echo "arm64" || echo "64" )"
    elif [[ "$(uname -m)" == "aarch64" ]]; then
      OS_ARCH="linux-aarch64"
    fi
    curl -fsSL "https://micro.mamba.pm/api/micromamba/${OS_ARCH}/latest" \
      | tar -xj -C "${TOOLS_CACHE}" --strip-components=1 bin/micromamba
    chmod +x "${TOOLS_CACHE}/micromamba"
    CONDA_BIN="${TOOLS_CACHE}/micromamba"
    export MAMBA_ROOT_PREFIX="${TOOLS_CACHE}/mamba_root"
  fi

  "${CONDA_BIN}" create -y -p "${ENV_PREFIX}" -c conda-forge -c bioconda \
    python=3.11 pip \
    numpy pandas scipy matplotlib seaborn scikit-learn scikit-image \
    biopython pysam h5py networkx statsmodels plotly pyvcf3 jupyterlab \
    samtools bcftools bedtools bwa bowtie2 blast seqtk fastqc nextflow \
    openjdk=21 nodejs git \
    r-base=4.3 r-tidyverse \
    bioconductor-deseq2 bioconductor-edger bioconductor-limma \
    bioconductor-genomicranges bioconductor-clusterprofiler \
    bioconductor-enrichplot bioconductor-go.db bioconductor-tximport \
    bioconductor-biostrings bioconductor-org.hs.eg.db bioconductor-org.mm.eg.db
fi

echo "=== Verifying agent environment ==="
"${ENV_PREFIX}/bin/python" -c "import numpy, pandas, scipy, Bio, pysam; print('Python bio stack OK')"
"${ENV_PREFIX}/bin/Rscript" -e "library(DESeq2); cat('R/Bioconductor stack OK\n')"
echo "Setup complete!"
echo "  export BMB_AGENT_ENV_PREFIX=\"${ENV_PREFIX}\""
echo "  export SCIAGENT_SKILLS_DIR=\"${SKILLS_DIR}\""
