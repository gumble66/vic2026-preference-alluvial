# Victorian 2026 lower house preference flows

This project builds one interactive Plotly HTML dashboard for the VEC's 2026 Victorian Legislative Assembly election. Choose a district from the menu to see first preferences and the vote movement after each candidate exclusion.

The chart distinguishes two kinds of bands:

- **Retained votes**: a continuing candidate's existing tally carried into the next stage.
- **Transferred preferences**: votes from the excluded candidate allocated to the next continuing candidate marked on the ballot.

Band colours identify the party of the candidate whose pile is being carried or transferred. Colours are the parties' own brand colours, taken from their websites: Labor red, Liberal blue, Greens green and One Nation orange. The Nationals use a lighter tint of the Liberal blue, and the legend groups both as the Coalition (they compete only in Ripon, where the two shades tell them apart). Other parties and independents are grey. Candidate tallies and source details are available on hover.

**Live dashboard:** https://gumble66.github.io/vic2026-preference-alluvial/ (link straight to a seat with `#District-Name`, e.g. `#Albert-Park`). It works on phones: pick a district from the native list and swipe sideways through the count stages.

## Run it

Needs [uv](https://docs.astral.sh/uv/) (Python 3.10 or later is fetched automatically).

```bash
make scrape   # fresh live scrape of every district (uv sync happens on first run)
make dev      # serve output/ on the first free port from 8080 and print the URL
make help     # list all targets
```

`make` targets wrap these commands:

| Target | Command |
|---|---|
| `make install` | `uv sync` |
| `make scrape` | `uv run python vic2026_preference_alluvial.py` |
| `make rebuild` | `uv run python vic2026_preference_alluvial.py --from-csv output/victoria_2026_preference_flows.csv` |
| `make pages` | copy the dashboard to `github-pages/index.html`; pushing it to `main` redeploys GitHub Pages (`.github/workflows/pages.yml`) |
| `make test` | `uv run pytest -q` |
| `make lint` / `make fix` | `uv run ruff check .` and `uv run ruff format` |

The script writes these files into `output/`:

- `victoria_2026_preference_flows.html`: interactive district selector and plots.
- `victoria_2026_preference_flows.csv`: tidy stage-by-stage transfer and retained-vote links.
- `retrieval_notes.txt`: retrieval time, districts read and any pages skipped.

Open the HTML file in a browser. To generate a single district while inspecting the output, use:

```bash
make scrape DISTRICT="Albert Park"
# or: uv run python vic2026_preference_alluvial.py --district "Albert Park"
```

## Data and interpretation

The script discovers district pages from the [VEC 2026 district results](https://www.vec.vic.gov.au/results/2026-results/district-election-page) and follows each page's full preference distribution link. It records the VEC source URL in the CSV and retrieval time in the notes and dashboard. The VEC may revise results while counts are being rechecked, so rerun the script to refresh the charts.

Each candidate's party comes from the Candidate/Party table on their district results page, joined to the distribution table by normalised name and cross-checked against the party shown in the distribution table header. A blank VEC party cell is recorded as Independent. Unmatched names and disagreements are listed as party warnings in `retrieval_notes.txt`. Only the exact party names for Labor, Liberal, Nationals, Greens and One Nation get their colours, so look-alikes such as Labour DLP stay grey.

These plots show the transfers reported at each exclusion stage. They do not reconstruct every voter's complete ranked list. The visualisation is based on the VEC's published transfer totals, and the CSV retains the underlying links for review.

## Dependencies

Dependencies are declared in `pyproject.toml` with exact versions pinned in `uv.lock`. Add one with `uv add <pkg>` (`uv add --dev <pkg>` for dev tools).
