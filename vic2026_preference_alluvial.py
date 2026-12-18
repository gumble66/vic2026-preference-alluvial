#!/usr/bin/env python3
"""Build an interactive Plotly alluvial dashboard from VEC district results.

The dashboard reads the VEC's published preference-distribution tables for
the 2026 Victorian Legislative Assembly election. Each link represents either
votes retained by a continuing candidate or a transfer from an excluded
candidate at that count stage.
"""

from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass, field
from datetime import datetime, timezone
from io import StringIO
from pathlib import Path
from typing import Any
from urllib.parse import urljoin

import pandas as pd
import plotly.graph_objects as go
import requests
from bs4 import BeautifulSoup

BASE_URL = "https://www.vec.vic.gov.au"
DISTRICT_INDEX = f"{BASE_URL}/results/2026-results/district-election-page"
USER_AGENT = "VictorianPreferenceFlowCharts/1.0 (educational analysis)"

# Labor, Liberal, Nationals, Greens and One Nation get their own colours; all other
# parties and independents are grey.
# Brand colours taken from each party's own website CSS (checked 18 Dec 2026):
# Labor: viclabor.com.au --brand-colors---labor-red (alp.org.au uses the same red).
# Liberal: liberal.org.au, its most-used brand colour.
# Nationals: a lighter tint of the Liberal blue, so the Coalition reads as one bloc
#   while Liberal and Nationals candidates in the same seat (e.g. Ripon) stay apart.
# Greens: greens.org.au logo green.
# One Nation: onenation.org.au --gcid-secondary-color (orange).
PARTY_COLOURS = {
    "labor": "#E43840",
    "liberal": "#003388",
    "nationals": "#6685B8",
    "greens": "#00A651",
    "one_nation": "#F36C21",
    "other": "#888888",
}

# Legend entries: label and the party groups whose swatches it shows.
PARTY_LABELS = [
    ("Labor", ["labor"]),
    ("Coalition (Liberal, Nationals)", ["liberal", "nationals"]),
    ("Greens", ["greens"]),
    ("One Nation", ["one_nation"]),
    ("Other parties / independents", ["other"]),
]

# The downloaded flow CSV predates the party-header fix. In that file the VEC
# party text was accidentally attached to some candidate labels instead of the
# party columns. Recover those explicit labels when rebuilding from the CSV.
PARTY_SUFFIXES = [
    ("Australian Labor Party", "labor"),
    ("The Nationals", "nationals"),
    ("Nationals", "nationals"),
    ("The Greens", "greens"),
    ("One Nation Victoria", "one_nation"),
    ("Liberal", "liberal"),
]


@dataclass
class DistrictData:
    district: str
    distribution_url: str
    candidates: dict[str, dict[str, str]]
    first_preferences: dict[str, int]
    transfer_rounds: list[tuple[str, dict[str, int]]]
    snapshot_rows: list[dict[str, Any]]
    warnings: list[str] = field(default_factory=list)


INDEPENDENT = "Independent"
UNKNOWN_PARTY = "Unknown (unmatched)"


def clean_text(value: Any) -> str:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return ""
    text = re.sub(r"\s+", " ", str(value)).strip()
    return "" if text.lower().startswith("unnamed:") else text


# Exact party names, matched case-insensitively. Substring matching is unsafe:
# "Labour DLP" is not Labor and "Libertarian (formerly Liberal Democrats)" is not Liberal.
MAJOR_PARTY_NAMES = {
    "labor": {"australian labor party", "labor", "australian labor party (victorian branch)"},
    "liberal": {"liberal", "liberal party", "liberal party of australia", "liberal party of australia (victoria)"},
    "nationals": {"the nationals", "nationals", "national party", "national party of australia - victoria"},
    "greens": {"the greens", "greens", "australian greens", "the australian greens - victoria"},
    "one_nation": {"one nation victoria", "one nation", "pauline hanson's one nation"},
}


def party_group(party: str) -> str:
    value = re.sub(r"\s+", " ", party).strip().casefold()
    for group, names in MAJOR_PARTY_NAMES.items():
        if value in names:
            return group
    return "other"


def numeric(value: Any) -> int:
    text = clean_text(value).replace(",", "")
    if not text or text.casefold() in {"excluded", "-", "—", "nan"}:
        return 0
    match = re.search(r"-?\d+", text)
    return int(match.group()) if match else 0


def fetch_html(url: str, session: requests.Session) -> str:
    response = session.get(url, timeout=40)
    response.raise_for_status()
    response.encoding = response.apparent_encoding or response.encoding
    return response.text


def find_district_pages(session: requests.Session) -> list[tuple[str, str]]:
    """Discover all district result pages from the VEC's current index."""
    soup = BeautifulSoup(fetch_html(DISTRICT_INDEX, session), "html.parser")
    found: dict[str, str] = {}
    for anchor in soup.find_all("a", href=True):
        href = anchor["href"]
        label = clean_text(anchor.get_text(" ", strip=True))
        if "/results-by-district/" not in href:
            continue
        if "district" not in label.casefold() and "results" not in label.casefold():
            continue
        url = urljoin(DISTRICT_INDEX, href)
        district = district_name(clean_text(anchor.get("data-area-name")) or label)
        if district:
            found[url] = district
    return sorted(((name, url) for url, name in found.items()), key=lambda pair: pair[0].casefold())


def district_name(label: str) -> str:
    """Reduce a VEC link label such as 'Albert Park District Elected member: ...' to 'Albert Park'."""
    name = re.split(r"\s+Elected member", label, maxsplit=1, flags=re.IGNORECASE)[0]
    name = re.sub(r"\s+results?$", "", name, flags=re.IGNORECASE).strip()
    return re.sub(r"\s+District$", "", name, flags=re.IGNORECASE).strip()


def name_key(name: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", name.upper())


def extract_candidate_parties(html: str) -> dict[str, str]:
    """Read the explicit Candidate/Party columns of the district page's first-preference table.

    A blank Party cell means the VEC lists no registered party for that candidate; it is recorded
    as Independent. Keys are display names as the VEC prints them.
    """
    soup = BeautifulSoup(html, "html.parser")
    for table in soup.find_all("table"):
        headers = [clean_text(th.get_text(" ", strip=True)).casefold() for th in table.select("thead th")]
        if len(headers) < 2 or headers[0] != "candidate" or headers[1] != "party":
            continue
        parties: dict[str, str] = {}
        for row in table.select("tbody tr"):
            cells = [clean_text(td.get_text(" ", strip=True)) for td in row.find_all("td")]
            if len(cells) >= 2 and cells[0]:
                parties[cells[0]] = cells[1] or INDEPENDENT
        if parties:
            return parties
    raise ValueError("No Candidate/Party table found on the district results page")


def distribution_headers(html: str) -> list[tuple[str, str]]:
    """Return (candidate, party) from the distribution table's header cells, in column order.

    Each VEC header cell holds the candidate name in an <a> and, when there is one, the party
    in a nested <div>. 'Total' and the blank first cell are skipped.
    """
    soup = BeautifulSoup(html, "html.parser")
    for table in soup.find_all("table"):
        cells = table.select("thead tr th")
        if not cells or "first preference votes" not in table.get_text(" ", strip=True).casefold():
            continue
        headers: list[tuple[str, str]] = []
        for cell in cells[1:]:
            anchor = cell.find("a")
            name = clean_text(anchor.get_text(" ", strip=True)) if anchor else ""
            if not name or name.casefold().startswith("total"):
                continue
            party_div = cell.find("div")
            headers.append((name, clean_text(party_div.get_text(" ", strip=True)) if party_div else ""))
        if headers:
            return headers
    raise ValueError("Could not read candidate headers from the distribution table")


def find_distribution_url(district_url: str, html: str) -> str:
    soup = BeautifulSoup(html, "html.parser")
    for anchor in soup.find_all("a", href=True):
        href = anchor["href"]
        label = clean_text(anchor.get_text(" ", strip=True)).casefold()
        if "distribution" in href.casefold() or "full preference distribution" in label:
            return urljoin(district_url, href)
    raise ValueError("No full preference distribution link found")


def extract_distribution_table(html: str) -> tuple[pd.DataFrame, list[tuple[str, str]]]:
    """Return the VEC count table and its (candidate, header party) columns in order.

    pandas reads the counts; header names come from the HTML, because pandas
    flattens each header cell's name and party into one string.
    """
    headers = distribution_headers(html)
    for table in pd.read_html(StringIO(html), displayed_only=False):
        if table.empty:
            continue
        first_col = table.iloc[:, 0].map(clean_text)
        if not first_col.str.contains("First preference votes", case=False, regex=False).any():
            continue
        if table.shape[1] - 1 < len(headers):
            raise ValueError(f"Distribution table has {table.shape[1] - 1} count columns for {len(headers)} candidates")
        return table, headers
    raise ValueError("Could not identify a VEC preference-distribution table")


def assign_parties(
    district: str, headers: list[tuple[str, str]], listed: dict[str, str]
) -> tuple[dict[str, dict[str, str]], list[str]]:
    """Join each distribution column to the district page's explicit party, by normalised name."""
    by_key = {name_key(name): party for name, party in listed.items()}
    candidates: dict[str, dict[str, str]] = {}
    warnings: list[str] = []
    for name, header_party in headers:
        party = by_key.get(name_key(name))
        if party is None:
            warnings.append(f"{district}: {name} not found in the district page's Candidate/Party table")
            party = header_party or UNKNOWN_PARTY
        elif header_party and name_key(header_party) != name_key(party):
            warnings.append(f"{district}: {name} party differs: district page '{party}', distribution '{header_party}'")
        candidates[name] = {"party": party, "group": party_group(party)}
    unused = set(by_key) - {name_key(name) for name, _ in headers}
    for name, party in listed.items():
        if name_key(name) in unused:
            warnings.append(f"{district}: {name} ({party}) listed on district page but not in the distribution table")
    return candidates, warnings


def find_row(table: pd.DataFrame, pattern: str) -> int:
    labels = table.iloc[:, 0].map(clean_text)
    matches = labels.str.contains(pattern, case=False, regex=True)
    indices = list(table.index[matches])
    if not indices:
        raise ValueError(f"Required row not found: {pattern}")
    return indices[0]


def candidate_lookup(name: str, candidates: dict[str, dict[str, str]]) -> str:
    key = re.sub(r"[^A-Z0-9]", "", name.upper())
    for candidate in candidates:
        if re.sub(r"[^A-Z0-9]", "", candidate.upper()) == key:
            return candidate
    for candidate in candidates:
        candidate_key = re.sub(r"[^A-Z0-9]", "", candidate.upper())
        if candidate_key.startswith(key) or key.startswith(candidate_key):
            return candidate
    raise ValueError(f"Could not match excluded candidate '{name}' to a table column")


def parse_district(name: str, district_url: str, session: requests.Session) -> DistrictData:
    district_html = fetch_html(district_url, session)
    distribution_url = find_distribution_url(district_url, district_html)
    listed_parties = extract_candidate_parties(district_html)
    table, headers = extract_distribution_table(fetch_html(distribution_url, session))

    # Column i+1 of the count table belongs to headers[i]; column 0 holds the count-step label.
    candidate_names = [candidate for candidate, _ in headers]
    candidates, warnings = assign_parties(name, headers, listed_parties)
    first_row = find_row(table, r"^First preference votes$")
    first_preferences = {
        candidate: numeric(table.iloc[first_row, column_index])
        for candidate, column_index in zip(candidate_names, range(1, len(candidate_names) + 1))
    }
    if sum(first_preferences.values()) == 0:
        raise ValueError("First-preference row contains no candidate totals")

    transfer_rounds: list[tuple[str, dict[str, int]]] = []
    snapshot_rows: list[dict[str, Any]] = []
    for row_index, raw_label in enumerate(table.iloc[:, 0].map(clean_text)):
        match = re.search(
            r"transferred from\s+\d+(?:st|nd|rd|th) excluded candidate,\s*(.+)$",
            raw_label,
            flags=re.IGNORECASE,
        )
        if not match:
            continue
        excluded = candidate_lookup(match.group(1), candidates)
        amounts = {
            candidate: numeric(table.iloc[row_index, column_index])
            for candidate, column_index in zip(candidate_names, range(1, len(candidate_names) + 1))
            if candidate != excluded
        }
        transfer_rounds.append((excluded, amounts))
        snapshot_rows.append(
            {
                "district": name,
                "distribution_url": distribution_url,
                "excluded_candidate": excluded,
                "transferred_votes": sum(amounts.values()),
                "round": len(transfer_rounds),
            }
        )

    if not transfer_rounds:
        raise ValueError("No candidate transfer rows found")
    return DistrictData(
        district=name,
        distribution_url=distribution_url,
        candidates=candidates,
        first_preferences=first_preferences,
        transfer_rounds=transfer_rounds,
        snapshot_rows=snapshot_rows,
        warnings=warnings,
    )


# Figure geometry. Node positions are computed from these so that each node gets
# its true pixel height and nodes in a column never overlap.
FIGURE_HEIGHT = 1000
MARGIN_TOP = 60
MARGIN_BOTTOM = 55
SANKEY_DOMAIN_Y = (0.04, 0.93)
NODE_PAD_PX = 12


def sankey_height_px() -> float:
    return (FIGURE_HEIGHT - MARGIN_TOP - MARGIN_BOTTOM) * (SANKEY_DOMAIN_Y[1] - SANKEY_DOMAIN_Y[0])


def stacked_node_centres(
    columns: list[list[int]], height: float | None = None, pad: float = NODE_PAD_PX
) -> list[list[float]]:
    """Return each node's normalised vertical centre (0 = top) for Plotly's fixed arrangement.

    Plotly scales every node by one factor, set by the column that has the least room:
    (height - (nodes - 1) * pad) / column total. Nodes are stacked top to bottom at that
    scale, and each column's spare height is shared out as equal gaps, so no node can
    overflow into its neighbour however large it is.
    """
    height = sankey_height_px() if height is None else height
    scale = min((height - (len(column) - 1) * pad) / sum(column) for column in columns if column and sum(column) > 0)
    centres: list[list[float]] = []
    for column in columns:
        heights = [value * scale for value in column]
        gap = (height - sum(heights)) / (len(column) - 1) if len(column) > 1 else 0.0
        top = 0.0 if len(column) > 1 else (height - heights[0]) / 2
        column_centres = []
        for node_height in heights:
            column_centres.append(min(max((top + node_height / 2) / height, 0.001), 0.999))
            top += node_height + gap
        centres.append(column_centres)
    return centres


def rgba(hex_colour: str, alpha: float = 0.42) -> str:
    value = hex_colour.lstrip("#")
    red, green, blue = (int(value[i : i + 2], 16) for i in (0, 2, 4))
    return f"rgba({red},{green},{blue},{alpha})"


def make_sankey(district: DistrictData) -> go.Sankey:
    """Create one district's stage-by-stage candidate tally flow."""
    active = list(district.first_preferences)
    tallies = dict(district.first_preferences)
    stages: list[list[str]] = [active.copy()]
    links: list[dict[str, Any]] = []

    for stage, (excluded, amounts) in enumerate(district.transfer_rounds):
        if excluded not in active:
            raise ValueError(f"{district.district}: {excluded} is excluded more than once")
        if len(active) <= 2:
            break
        next_active = [candidate for candidate in active if candidate != excluded]
        next_tallies = {candidate: tallies[candidate] for candidate in next_active}

        # Carry each continuing candidate's existing pile forward.
        for candidate in next_active:
            links.append(
                {
                    "source": (stage, candidate),
                    "target": (stage + 1, candidate),
                    "value": tallies[candidate],
                    "candidate": candidate,
                    "carried": True,
                }
            )

        # Show the excluded candidate's ballots splitting to their next live preferences.
        for target, count in amounts.items():
            if target not in next_tallies or count <= 0:
                continue
            links.append(
                {
                    "source": (stage, excluded),
                    "target": (stage + 1, target),
                    "value": count,
                    "candidate": excluded,
                    "carried": False,
                }
            )
            next_tallies[target] += count

        stages.append(next_active)
        active = next_active
        tallies = next_tallies
        if len(active) <= 2:
            break

    node_index: dict[tuple[int, str], int] = {}
    labels: list[str] = []
    colours: list[str] = []
    customdata: list[list[Any]] = []
    x: list[float] = []
    y: list[float] = []
    values_by_stage: list[dict[str, int]] = [dict(district.first_preferences)]

    running = dict(district.first_preferences)
    for excluded, amounts in district.transfer_rounds[: len(stages) - 1]:
        next_running = {candidate: value for candidate, value in running.items() if candidate != excluded}
        for candidate, count in amounts.items():
            if candidate in next_running:
                next_running[candidate] += count
        values_by_stage.append(next_running)
        running = next_running

    # Keep candidate ordering stable from column to column. This reduces
    # unnecessary crossings as candidates are eliminated.
    original_order = list(district.first_preferences)
    ordered_stages = [sorted(stage, key=original_order.index) for stage in stages]
    stage_tallies = [
        [values_by_stage[number].get(candidate, 0) for candidate in stage]
        for number, stage in enumerate(ordered_stages)
    ]
    stage_y = stacked_node_centres(stage_tallies)

    for stage_number, stage_candidates in enumerate(ordered_stages):
        for position, candidate in enumerate(stage_candidates):
            node_index[(stage_number, candidate)] = len(labels)
            party = district.candidates[candidate]["party"]
            group = district.candidates[candidate]["group"]
            tally = values_by_stage[stage_number].get(candidate, 0)
            labels.append(f"{candidate}<br>{tally:,}")
            colours.append(PARTY_COLOURS[group])
            customdata.append([candidate, party or "Independent / not stated", tally, stage_number])
            x.append(stage_number / max(1, len(stages) - 1))
            y.append(stage_y[stage_number][position])

    source_indices: list[int] = []
    target_indices: list[int] = []
    link_values: list[int] = []
    link_colours: list[str] = []
    link_hover: list[str] = []
    for link in links:
        if link["source"] not in node_index or link["target"] not in node_index:
            continue
        source_indices.append(node_index[link["source"]])
        target_indices.append(node_index[link["target"]])
        link_values.append(link["value"])
        group = district.candidates[link["candidate"]]["group"]
        link_colours.append(rgba(PARTY_COLOURS[group]))
        flow_type = "Votes retained" if link["carried"] else "Preferences transferred"
        link_hover.append(f"{flow_type}<br>{link['candidate']}<br>Votes: {link['value']:,}")

    rounds = len(stages) - 1
    stage_labels = ["1st preferences"] + [f"After exclusion {i}" for i in range(1, rounds + 1)]
    return go.Sankey(
        arrangement="fixed",
        domain={"x": [0.02, 0.98], "y": list(SANKEY_DOMAIN_Y)},
        node={
            "label": labels,
            "color": colours,
            "customdata": customdata,
            "x": x,
            "y": y,
            "pad": NODE_PAD_PX,
            "thickness": 14,
            "line": {"color": "rgba(45,45,45,0.45)", "width": 0.5},
            "hovertemplate": "%{customdata[0]}<br>%{customdata[1]}<br>Stage tally: %{customdata[2]:,}<extra></extra>",
        },
        link={
            "source": source_indices,
            "target": target_indices,
            "value": link_values,
            "color": link_colours,
            "customdata": link_hover,
            "hovertemplate": "%{customdata}<extra></extra>",
        },
        textfont={"size": 10},
        meta={"stage_labels": stage_labels},
    )


def make_annotations(trace: go.Sankey, retrieved: str) -> list[dict[str, Any]]:
    annotations: list[dict[str, Any]] = []
    for index, (label, groups) in enumerate(PARTY_LABELS):
        swatches = "".join(f'<span style="color:{PARTY_COLOURS[group]}">●</span>' for group in groups)
        annotations.append(
            {
                "text": f"{swatches} {label}",
                "xref": "paper",
                "yref": "paper",
                "x": 0.02 + index * 0.19,
                "y": 0.975,
                "showarrow": False,
                "font": {"size": 11, "color": PARTY_COLOURS[groups[0]]},
                "xanchor": "left",
            }
        )

    stages = sorted({round(float(value), 6) for value in (trace.node.x or [])})
    stage_labels = ["First preferences"] + [f"After exclusion {number}" for number in range(1, len(stages))]
    for position, (x_value, label) in enumerate(zip(stages, stage_labels)):
        annotations.append(
            {
                "text": label,
                "xref": "paper",
                "yref": "paper",
                "x": 0.02 + 0.96 * x_value,
                "y": 0.945,
                "showarrow": False,
                "font": {"size": 9, "color": "#333"},
                "xanchor": "center",
            }
        )
    annotations.append(
        {
            "text": f"Bands retain the originating party's colour. Candidate counts are shown on nodes. VEC data retrieved {retrieved}.",
            "xref": "paper",
            "yref": "paper",
            "x": 0.02,
            "y": -0.015,
            "showarrow": False,
            "font": {"size": 10, "color": "#444"},
            "xanchor": "left",
        }
    )
    return annotations


def build_dashboard(data: list[DistrictData], output: Path, retrieved: str) -> None:
    if not data:
        raise ValueError("No districts were parsed successfully")
    figure = go.Figure()
    traces: list[go.Sankey] = []
    for index, district in enumerate(data):
        trace = make_sankey(district)
        trace.visible = index == 0
        figure.add_trace(trace)
        traces.append(trace)

    buttons = []
    for selected, district in enumerate(data):
        visible = [False] * len(data)
        visible[selected] = True
        buttons.append(
            {
                "label": district.district,
                "method": "update",
                "args": [
                    {"visible": visible},
                    {
                        "annotations": make_annotations(traces[selected], retrieved),
                    },
                ],
            }
        )

    figure.update_layout(
        font={"family": "Arial, sans-serif", "size": 11},
        height=FIGURE_HEIGHT,
        margin={"l": 20, "r": 20, "t": MARGIN_TOP, "b": MARGIN_BOTTOM},
        paper_bgcolor="white",
        annotations=make_annotations(traces[0], retrieved),
        updatemenus=[
            {
                "buttons": buttons,
                "direction": "down",
                "showactive": True,
                "x": 0.02,
                "xanchor": "left",
                "y": 1.06,
                "yanchor": "top",
                "active": 0,
            }
        ],
        meta={"retrieved_utc": retrieved},
    )

    output.parent.mkdir(parents=True, exist_ok=True)
    figure.write_html(output, include_plotlyjs=True, full_html=True, auto_open=False)


def load_districts_from_csv(path: Path) -> tuple[list[DistrictData], list[str]]:
    """Rebuild stage data from the already downloaded tidy flow CSV."""
    frame = pd.read_csv(path, dtype=str).fillna("")
    required = {"district", "round", "source_candidate", "destination_candidate", "votes", "flow_type", "source_url"}
    missing = required - set(frame.columns)
    if missing:
        raise ValueError(f"CSV is missing required columns: {', '.join(sorted(missing))}")
    districts: list[DistrictData] = []
    warnings: list[str] = []
    for raw_district, rows in frame.groupby("district", sort=True):
        district = district_name(str(raw_district))
        candidate_meta: dict[str, dict[str, str]] = {}

        def candidate_info(raw: str, party_field: str = "") -> tuple[str, str]:
            label = clean_text(raw)
            explicit = clean_text(party_field)
            if explicit:
                party = explicit
                for suffix, _ in PARTY_SUFFIXES:
                    if label.casefold().endswith((" " + suffix).casefold()):
                        label = label[: -(len(suffix) + 1)].strip()
                        break
            else:
                party = ""
                for suffix, _ in PARTY_SUFFIXES:
                    if label.casefold().endswith((" " + suffix).casefold()):
                        label = label[: -(len(suffix) + 1)].strip()
                        party = suffix
                        break
                if not party:
                    party = UNKNOWN_PARTY
            return label, party

        for _, row in rows.iterrows():
            for name_col, party_col in (
                ("source_candidate", "source_party"),
                ("destination_candidate", "destination_party"),
            ):
                label, party = candidate_info(row[name_col], row.get(party_col, ""))
                if label:
                    candidate_meta[label] = {"party": party, "group": party_group(party)}
        if not candidate_meta:
            continue
        first_preferences = {}
        retained = rows[(rows.flow_type == "retained") & (pd.to_numeric(rows["round"], errors="coerce") == 1)]
        for _, row in retained.iterrows():
            candidate, _party = candidate_info(row.source_candidate, row.get("source_party", ""))
            first_preferences[candidate] = int(row.votes)
        rounds: list[tuple[str, dict[str, int]]] = []
        for round_number, round_rows in rows.groupby(pd.to_numeric(rows["round"]), sort=True):
            transferred = round_rows[round_rows.flow_type == "transferred"]
            if transferred.empty:
                continue
            excluded, _ = candidate_info(
                transferred.iloc[0].source_candidate, transferred.iloc[0].get("source_party", "")
            )
            amounts: dict[str, int] = {}
            for _, row in transferred.iterrows():
                destination, _ = candidate_info(row.destination_candidate, row.get("destination_party", ""))
                amounts[destination] = amounts.get(destination, 0) + int(row.votes)
            rounds.append((excluded, amounts))
            if round_number == 1:
                # The excluded candidate has no retained row at round one;
                # their published first-preference parcel is the transfer sum.
                first_preferences.setdefault(excluded, sum(amounts.values()))
        for candidate, info in candidate_meta.items():
            if info["party"] == UNKNOWN_PARTY:
                warnings.append(f"{district}: {candidate} has no party text in CSV; shown as other")
        if first_preferences and rounds:
            districts.append(
                DistrictData(district, str(rows.iloc[0].source_url), candidate_meta, first_preferences, rounds, [])
            )
    return districts, warnings


def write_flow_csv(data: list[DistrictData], output: Path) -> None:
    rows: list[dict[str, Any]] = []
    for district in data:
        active = list(district.first_preferences)
        tallies = dict(district.first_preferences)
        for round_number, (excluded, amounts) in enumerate(district.transfer_rounds, start=1):
            if excluded not in active or len(active) <= 2:
                break
            for candidate in active:
                if candidate == excluded:
                    continue
                rows.append(
                    {
                        "district": district.district,
                        "round": round_number,
                        "source_candidate": candidate,
                        "source_party": district.candidates[candidate]["party"],
                        "destination_candidate": candidate,
                        "destination_party": district.candidates[candidate]["party"],
                        "votes": tallies[candidate],
                        "flow_type": "retained",
                        "source_url": district.distribution_url,
                    }
                )
            for destination, count in amounts.items():
                if destination not in active or destination == excluded or count <= 0:
                    continue
                rows.append(
                    {
                        "district": district.district,
                        "round": round_number,
                        "source_candidate": excluded,
                        "source_party": district.candidates[excluded]["party"],
                        "destination_candidate": destination,
                        "destination_party": district.candidates[destination]["party"],
                        "votes": count,
                        "flow_type": "transferred",
                        "source_url": district.distribution_url,
                    }
                )
            for destination, count in amounts.items():
                if destination in active and destination != excluded:
                    tallies[destination] += count
            active.remove(excluded)
    pd.DataFrame(rows).to_csv(output, index=False)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=Path("output"))
    parser.add_argument("--district", help="Only build one district, e.g. Albert Park")
    parser.add_argument("--from-csv", type=Path, help="Rebuild from an existing flow CSV without contacting the VEC")
    args = parser.parse_args()

    if args.from_csv:
        parsed, warnings = load_districts_from_csv(args.from_csv)
        if args.district:
            parsed = [d for d in parsed if args.district.casefold() in d.district.casefold()]
        if not parsed:
            parser.error("No districts were found in the CSV (or matched --district)")
        retrieved = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        args.output_dir.mkdir(parents=True, exist_ok=True)
        dashboard = args.output_dir / "victoria_2026_preference_flows.html"
        build_dashboard(parsed, dashboard, retrieved)
        notes = args.output_dir / "retrieval_notes.txt"
        notes.write_text(
            "Victorian Legislative Assembly preference-flow dashboard rebuild\n"
            f"Rebuilt: {retrieved}\n"
            f"Source CSV: {args.from_csv}\n"
            f"Districts rebuilt: {len(parsed)}\n"
            "VEC results were not downloaded during this rebuild.\n"
            + "\n".join(f"Unmatched affiliation: {warning}" for warning in warnings)
            + "\n",
            encoding="utf-8",
        )
        print(f"Wrote {dashboard}")
        print(f"Wrote {notes}")
        print(f"Rebuilt {len(parsed)} districts from {args.from_csv}; CSV left unchanged")
        return 0

    session = requests.Session()
    session.headers.update({"User-Agent": USER_AGENT})
    pages = find_district_pages(session)
    if args.district:
        needle = args.district.casefold()
        pages = [item for item in pages if needle in item[0].casefold()]
        if not pages:
            parser.error(f"No district matched: {args.district}")

    retrieved = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    parsed: list[DistrictData] = []
    skipped: list[tuple[str, str]] = []
    for district, url in pages:
        try:
            parsed.append(parse_district(district, url, session))
            print(f"Read {district}")
        except Exception as error:  # noqa: BLE001 - keep a usable dashboard if one VEC page is unavailable
            skipped.append((district, str(error)))
            print(f"Skipped {district}: {error}", file=sys.stderr)

    if not parsed:
        raise SystemExit("No preference-distribution tables could be read from the VEC site")

    args.output_dir.mkdir(parents=True, exist_ok=True)
    dashboard = args.output_dir / "victoria_2026_preference_flows.html"
    flow_csv = args.output_dir / "victoria_2026_preference_flows.csv"
    notes = args.output_dir / "retrieval_notes.txt"
    party_warnings = [warning for district in parsed for warning in district.warnings]
    build_dashboard(parsed, dashboard, retrieved)
    write_flow_csv(parsed, flow_csv)
    notes.write_text(
        "Victorian Legislative Assembly preference-flow extraction\n"
        f"Retrieved: {retrieved}\n"
        f"Districts with a parsed distribution: {len(parsed)} of {len(pages)} discovered\n"
        "Party source: Candidate/Party table on each district results page, "
        "cross-checked against the distribution table headers\n"
        f"Party warnings: {len(party_warnings)}\n"
        + "".join(f"Skipped {name}: {reason}\n" for name, reason in skipped)
        + "".join(f"Party warning: {warning}\n" for warning in party_warnings),
        encoding="utf-8",
    )
    for warning in party_warnings:
        print(f"Party warning: {warning}", file=sys.stderr)
    print(f"\nWrote {dashboard}")
    print(f"Wrote {flow_csv}")
    print(f"Wrote {notes}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
