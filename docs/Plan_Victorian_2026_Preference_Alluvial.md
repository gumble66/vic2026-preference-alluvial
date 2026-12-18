# Plan: Victorian 2026 lower house preference alluvial plots

**Date:** 18 December 2026  
**Status:** Implementation plan

## Goal

Produce an auditable, refreshable set of alluvial plots showing how votes move through each Victorian Legislative Assembly district's preference distribution, from first preferences through the final two candidates.

## First issue to resolve: party colours

The current generator defines party colours, but derives party affiliation from multi-row column headers returned by `pandas.read_html`. If that parser does not preserve the party row, the affiliation is blank and the current fallback maps every candidate to `other` (grey). This is the likely cause of the greyscale appearance.

Before producing the full dashboard, obtain each candidate's party from an explicit VEC candidate/party field on the district results page or VEC candidate data. Join it to the distribution table by district and normalized candidate name. Log unmatched names and stop treating missing affiliation as a confirmed minor party.

## Work sequence

1. **Lock chart semantics and colours.** Use the palette in the specification. Distinguish each excluded candidate's transfers from continuing candidates' carried-forward tallies.
2. **Make VEC extraction reliable.** Discover all district results and preference-distribution pages. Parse first preferences, exclusion order, transfer destination counts and candidate party affiliations. Save retrieval time and source URLs.
3. **Normalize and reconcile.** Match candidate identities, retain the VEC's reported numbers, and flag any transfer or progressive-total mismatch for review. Do not silently repair or drop a district.
4. **Build the interactive output.** Generate one self-contained Plotly HTML dashboard with a district selector, stage labels, candidate tallies, party-coloured nodes and links, legend and hover details. Export the normalized flows to CSV.
5. **Validate representative districts.** Check districts containing Labor, Liberal, Nationals and Greens candidates, plus independents and minor parties. Confirm the colour on nodes, transfer bands and retained bands. Compare each plotted round with the corresponding VEC table.
6. **Run the full refresh.** Generate all districts, record the retrieval timestamp, and report any districts that could not be parsed or reconciled.

## Deliverables

- Interactive HTML dashboard covering all districts with available VEC preference distributions.
- Normalized CSV of retained and transferred vote flows, including party, round and source URL.
- Retrieval notes listing timestamp, districts included, and any warnings.
- Python generator and setup instructions.

## Completion conditions

The dashboard meets the specification's colour, data, interaction and reconciliation criteria. Any unavailable or inconsistent district is explicitly reported; it is not silently represented as a complete plot.
