# MongoDB-ObjectID-Guesser
An advanced Python CLI tool for analyzing MongoDB ObjectIds, generating candidate IDs, examining timestamp and counter patterns, and supporting authorized security research and IDOR testing.

<div align="center">

# MongoDB ObjectId Guesser

### Offline ObjectId analysis & candidate generation for authorized security research

**A lightweight Python CLI tool by Maloy Roy Orko**

<br>

![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)
![Dependencies](https://img.shields.io/badge/Dependencies-None-success)
![Mode](https://img.shields.io/badge/Operation-Offline-blue)
![Version](https://img.shields.io/badge/Version-2.0-orange)

</div>

---

## Overview

**MongoDB ObjectId Guesser** is an offline command-line utility that analyzes user-provided MongoDB ObjectIds and generates nearby *candidate* ObjectIds using configurable timestamp and counter windows.

It is designed for learning, controlled lab exercises, and authorized security research. It can help researchers understand the structure and generation patterns of ObjectIds—but it does **not** establish that a generated ID exists.

> [!IMPORTANT]
> This tool only generates candidate strings. It does not connect to MongoDB, send HTTP requests, check whether records exist, or bypass application authorization.

## Features

| Feature | Description |
|---|---|
| Sample analysis | Parse one or more 24-character hexadecimal ObjectIds |
| Timestamp decoding | Display the embedded Unix timestamp in UTC |
| Component inspection | Extract the 5-byte random component and 3-byte counter |
| Sample comparison | Group samples by random component and compare adjacent samples |
| Candidate generation | Vary timestamp and counter within configurable windows |
| Deduplication | Remove duplicate candidates produced by overlapping sample windows |
| Multiple input methods | Accept command-line samples or a text file |
| Multiple output formats | Export TXT, CSV, JSON, or JSONL |
| Generation safeguards | Estimate work and enforce a configurable candidate limit |
| Analysis-only mode | Inspect samples without generating candidates |

## How an ObjectId is structured

A standard MongoDB ObjectId is 12 bytes long (24 hexadecimal characters).

| Component | Size | Description |
|---|---:|---|
| Timestamp | 4 bytes | Unix timestamp in seconds |
| Random value | 5 bytes | Random value associated with the generating client/process |
| Counter | 3 bytes | Incrementing counter |

For example:

```text
6b1191e0 a3a4d9f4ce 1e03ae
└── timestamp ──┘ └ random ┘ └counter┘
```

The generator preserves the 5-byte random component from each supplied sample while varying the timestamp and counter.

## Requirements

- Python 3.10 or newer recommended
- No third-party Python packages required

## Installation

Clone your repository:

```bash
git clone https://github.com/<YOUR-GITHUB-USERNAME>/MongoDB-ObjectID-Guesser.git
cd MongoDB-ObjectID-Guesser
```

Make the script executable (optional):

```bash
chmod +x oid.py
```

If your script has a different filename, replace `oid.py` in the commands below with that filename.

## Quick start

Generate candidates from a sample and save them as a plain-text file:

```bash
python3 oid.py 6b1191e0a3a4d9f4ce1e03ae \
  --format txt \
  --output oid_candidates.txt
```

The TXT output contains **one ObjectId per line**, with no CSV header.

## Usage examples

### 1. Generate a TXT candidate list

```bash
python3 oid.py 6b1191e0a3a4d9f4ce1e03ae \
  --format txt \
  --output oid_candidates.txt \
  --preview 451
```

With the default windows, one sample produces up to **451 candidates**:

- 11 timestamp values: 5 seconds before through 5 seconds after
- 41 counter values: 20 below through 20 above

`--preview` controls how many candidates are printed in the terminal. It does **not** limit how many candidates are saved.

### 2. Customize the generation windows

```bash
python3 oid.py 6b1191e0a3a4d9f4ce1e03ae \
  --time-window 10 \
  --counter-window 50 \
  --format txt \
  --output candidates.txt
```

### 3. Analyze multiple samples

```bash
python3 oid.py \
  6b1191e0a3a4d9f4ce1e03ae \
  6b1191e0a3a4d9f4ce1e03af \
  --format csv \
  --output candidates.csv
```

### 4. Load samples from a file

Create `samples.txt`, with one ObjectId per line:

```text
6b1191e0a3a4d9f4ce1e03ae
6b1191e0a3a4d9f4ce1e03af
```

Then run:

```bash
python3 oid.py \
  --samples-file samples.txt \
  --format txt \
  --output candidates.txt
```

Blank lines and lines beginning with `#` are ignored.

### 5. Export JSON or JSONL

JSON:

```bash
python3 oid.py 6b1191e0a3a4d9f4ce1e03ae \
  --format json \
  --output candidates.json
```

JSON Lines:

```bash
python3 oid.py 6b1191e0a3a4d9f4ce1e03ae \
  --format jsonl \
  --output candidates.jsonl
```

### 6. Analyze without generating candidates

```bash
python3 oid.py 6b1191e0a3a4d9f4ce1e03ae \
  --analyze-only
```

## Command-line reference

| Argument | Default | Purpose |
|---|---:|---|
| `samples` | — | One or more sample ObjectIds |
| `-f`, `--samples-file` | — | Read samples from a text file |
| `-t`, `--time-window` | `5` | Timestamp range on either side, in seconds |
| `-c`, `--counter-window` | `20` | Counter range on either side |
| `-o`, `--output` | `oid_candidates.csv` | Output filename |
| `--format` | `auto` | `auto`, `txt`, `csv`, `json`, or `jsonl` |
| `--max-candidates` | `250000` | Maximum estimated/unique candidate limit |
| `--preview` | `12` | Number of candidates shown in the terminal |
| `--analyze-only` | disabled | Analyze samples without generating candidates |

See all options:

```bash
python3 oid.py --help
```

## Verify your TXT output

Count the generated lines:

```bash
wc -l oid_candidates.txt
```

Display the first 20 candidates:

```bash
head -20 oid_candidates.txt
```

Check that every line is a 24-character hexadecimal ObjectId:

```bash
grep -nEv '^[0-9a-fA-F]{24}$' oid_candidates.txt
```

If the validation command prints nothing, every line matches the expected format.

## Important limitations

- Generated candidates are **not verified database records**.
- A single sample does not reveal the original generator's complete state.
- The 5-byte random component is preserved from the supplied sample; a different process, host, or client may use a different value.
- Counter values wrap within the 24-bit counter space.
- Multiple samples can provide more context, but do not guarantee prediction of other ObjectIds.
- ObjectId generation details can differ by driver, implementation, and version.
- Candidate generation is not a substitute for testing object-level authorization.

## AI usage statement

AI tools were used as development assistants during this project's implementation and documentation. They helped with code drafting, CLI design ideas, explanations, README structure, and refinement.

The project author remains responsible for reviewing the code, validating behavior, deciding what is included, and maintaining the project. AI-generated output should not be treated as a guarantee of correctness or security. Contributions and changes should be independently tested before use.

## Responsible use

Use this tool only with ObjectIds from systems you own or have explicit permission to assess.

Do not use generated candidates to access another person's data, enumerate records without authorization, or bypass application access controls. When testing an application, verify that the server enforces object-level authorization for every requested resource—regardless of whether its identifiers are predictable.

## Project author

<div align="center">

### Maloy Roy Orko

**Creator & Maintainer**

*Web Security Research · Cybersecurity · Python*

</div>

---

<div align="center">

**MongoDB ObjectId Guesser v2.0**

Made for learning, controlled testing, and responsible security research.

</div>

