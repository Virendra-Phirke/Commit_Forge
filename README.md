# Commit Forge

Generate randomized backdated Git commits for any calendar year and push them to a target GitHub repository — via either a **local Web UI** or **Terminal CLI**, with **zero third-party Python dependencies**.

## Prerequisites
- **Python 3.8+**
- **Git** (configured with credentials/SSH for pushing to GitHub)
- A verified GitHub email (or `ID+username@users.noreply.github.com`) set as your `git user.email`

---

## Quick Start

### 1. Clone this repository
```bash
git clone https://github.com/Virendra-Phirke/TEST001.git
cd TEST001
```

### 2. Run the Web UI (Recommended)
```bash
python app.py
# or: python generate.py --ui
```
Your browser opens automatically at `http://127.0.0.1:5000`:
1. Choose **Random Activity** or **Pixel Text** (e.g., `HELLO`).
2. Enter the **Target Year** (e.g., `2024`) and **Number of Commits** (or **Banner Text** + **Alignment** + **Commits / Pixel**).
3. Enter your **Target Repository URL** (e.g., `https://github.com/YOUR_USERNAME/my-history.git`) or a local path — your system Git user and public GitHub repos are detected automatically.
4. Preview the live 53-week contribution matrix and click **Generate & Commit**.

### Or Run the Terminal CLI
```bash
python generate.py
```
It prompts you interactively for:
- Target year
- Number of commits
- Repository URL or local directory path
- Git `user.name` / `user.email` (only if not already configured)
- Whether to push to `origin`

You can also pass flags directly:
```bash
python generate.py --year 2024 --count 150 --repo https://github.com/YOUR_USERNAME/my-history.git --push
# Render pixel banner text across the contribution graph:
python generate.py --year 2025 --mode text --text "HELLO" --intensity 4 --repo https://github.com/YOUR_USERNAME/my-history.git --push
```

---

## Notes for GitHub Contribution Graph
- Create an empty (public or private) repository on GitHub before pushing.
- If the target repo is **Private**, enable **Private contributions** under **Contribution settings** on your GitHub profile.
- Commits must use an email verified on your GitHub account (`GitHub Settings > Emails`) to appear on your graph.
