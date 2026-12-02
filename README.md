# Commit Forge

> **Zero-dependency Web UI and CLI** for generating randomized backdated Git commits, rendering pixel-art text across GitHub contribution graphs, and pushing directly to your repository.

![Commit Forge Web UI](assets/preview.jpg)

---

## Key Features

- **Zero External Dependencies** — Built entirely on Python's standard library (`http.server`, `subprocess`, `urllib`, `argparse`). No `pip install` or virtual environment setup required.
- **Three Contribution Modes:**
  - **Random Activity** — Weekday-weighted randomized commit distribution across any calendar year (`1970–2100`) with reproducible pattern seeds.
  - **Pixel Text** — Render words and symbols (`A–Z`, `0–9`, space, `! ? - _ + . : / < >`) directly across full `Sun–Sat` weeks with live matrix preview, `left` / `center` / `right` alignment, and configurable commits per pixel.
    - **Classic (`classic`)**: 5-row compact bitmap framed across `Mon–Fri` (clean top/bottom spacing).
    - **Tall (`tall`)**: 7-row full-height bitmap spanning `Sun–Sat`.
  - **Custom Pixel Drawing (Web UI)** — Click or drag directly across squares in the contribution preview (or click **Clear graph**) to paint custom pixel art before committing.
- **Automatic System User & Repo Detection** — Automatically detects your system Git identity (`git config`), authenticated `gh` CLI account (when available), and public GitHub profile/repositories; flags email mismatches and warns if a target year predates your GitHub account creation year.
- **Target Repository Inspector & Live Telemetry** — Inspects branch, remote reachability, and per-year commit counts before running, then streams live commit and push progress.

---

## Prerequisites

- **Python 3.8+**
- **Git** (with push access configured via Git Credential Manager, HTTPS PAT, or SSH)
- A verified GitHub email (or `<id>+<username>@users.noreply.github.com`) so GitHub attributes commits to your contribution graph.

---

## Quick Start

### 1. Clone the Repository

```bash
git clone https://github.com/Virendra-Phirke/TEST001.git
cd TEST001
```

### 2. Launch the Web UI (Recommended)

```bash
python app.py
# or
python generate.py --ui
```

Your browser opens at **`http://127.0.0.1:5000`**:

1. Choose **Random Activity** or **Pixel Text**.
2. Set the **Target Year** and **Number of Commits** (or type a word such as `HELLO`, choose **Font**, **Alignment**, and **Commits / Pixel**, or draw directly on the matrix).
3. Enter your **Target Repository URL** (e.g., `https://github.com/YOUR_USERNAME/my-history.git`) or a local directory path.
4. Click **Inspect Repo** if you want to check existing commits first, then click **Generate & Commit**.

> Available `app.py` flags: `--host` (default `127.0.0.1`), `--port` (default `5000`), and `--no-browser`.

---

## Terminal CLI Usage

Run interactively with prompts for year, commit count, and target repository:

```bash
python generate.py
```

Or pass options directly for scripted runs:

```bash
# Generate 200 randomized commits in 2024 and push
python generate.py --year 2024 --count 200 --repo https://github.com/YOUR_USERNAME/my-history.git --push

# Render pixel banner text ("HELLO") across 2025 using the Classic Mon-Fri font
python generate.py --year 2025 --mode text --text "HELLO" --font classic --align center --intensity 4 --repo https://github.com/YOUR_USERNAME/my-history.git --push
```

### CLI Options

| Flag | Description | Default |
| :--- | :--- | :--- |
| `--year` | Target calendar year (`1970–2100`) | Prompted |
| `--mode` | Pattern mode: `random` or `text` | `random` |
| `--count` | Number of commits in `random` mode | Prompted |
| `--text` | Text to render in `text` mode | Prompted |
| `--font` | Pixel font style: `classic` (5-row) or `tall` (7-row) | `classic` |
| `--align` | Text alignment: `left`, `center`, or `right` | `left` |
| `--intensity` | Commits per lit pixel in `text` mode | `4` |
| `--repo` | Target Git remote URL or local directory path | Prompted |
| `--name` / `--email` | Override Git `user.name` / `user.email` | Detected config |
| `--push` / `--no-push` | Push commits to `origin` after generating | Prompted |
| `--ui` / `--port` | Start the local Web UI on the given port | `5000` |

---

## Project Structure

```text
.
├── app.py                  # Zero-dependency stdlib HTTP server & REST API
├── generate.py             # CLI, git wrapper, user detection & bitmap engine
├── templates/
│   └── index.html          # Commit Forge workbench UI
├── static/
│   ├── app.js              # Interactive heatmap, pixel drawing & job polling
│   └── styles.css          # Dark terminal-workbench styles
├── assets/
│   └── preview.jpg         # Web UI preview screenshot
├── .gitignore
└── README.md
```

---

## GitHub Contribution Graph Notes

- Create a new (empty) public or private repository on GitHub as your target before pushing.
- If the target repository is **Private**, enable **Private contributions** under **Contribution settings** on your GitHub profile.
- Commits appear only for years from your GitHub account's creation year onward and require a verified email on your GitHub account (**Settings → Emails**).
