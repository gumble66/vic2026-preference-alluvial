# Specification: Victorian 2026 lower house preference alluvial plots

**Date:** 18 December 2026  
**Version:** 1.0

## 1. Scope

Create plots for the 2026 Victorian Legislative Assembly district elections using the Victorian Electoral Commission's full distribution-of-preferences tables. Each plot shows the published count at every exclusion stage through the final two candidates.

The plots show count-stage transfers. They do not reconstruct every voter's complete ranked ballot.

## 2. Flow model

Each district plot has one vertical stage for first preferences and one for each subsequent exclusion round.

- A candidate node represents that candidate's tally at that stage.
- A **retained** link carries a continuing candidate's existing tally to the next stage.
- A **transferred** link runs from the excluded candidate to each continuing candidate receiving votes from that excluded parcel. Its value is the transfer count reported by the VEC.
- The next-stage node total is the prior tally plus all incoming transfers.
- Flow labels and hover details must identify the district, round, source candidate, destination candidate, party and vote count.

Retained links are required to keep the alluvial widths consistent between stages. Their visual and hover treatment must make clear that they are carried tallies, not newly transferred preferences.

## 3. Party affiliation and colour

Party must be read from an explicit VEC candidate/party field or candidate data source, not guessed from a candidate name or assumed to exist in the parsed distribution-table headers. Match candidates within the same district using normalized names and retain the original display name.

| Party group | Treatment | Colour |
|---|---|---|
| Australian Labor Party / Labor | Major party | Labor red `#E43840` (viclabor.com.au) |
| Liberal | Major party (Coalition) | Liberal blue `#003388` (liberal.org.au) |
| Nationals | Major party (Coalition) | Lighter tint of Liberal blue `#6685B8` |
| Greens | Major party | Greens bright green `#00A651` (greens.org.au) |
| One Nation | Named party | One Nation orange `#F36C21` (onenation.org.au) |
| Other named parties | Other | Grey `#888888` |
| Independent | Other | Grey `#888888` |

Apply the candidate's party colour to their node. Colour outgoing links by the source candidate's party, including the transfer links from an excluded candidate. Retained links use the continuing candidate's colour. Include a visible legend. Colours are each party's own brand colour from its website, except the Nationals, who use a lighter tint of the Liberal blue. The legend groups Liberal and Nationals as one Coalition entry with both swatches; the two shades must stay distinguishable because both parties can contest the same seat (Ripon in 2026).

An unknown or unmatched affiliation is a data warning, not a valid "other" classification. Report it in retrieval notes and resolve it before accepting the affected district's colour treatment.

## 4. Data handling

- Discover district pages and distribution links from the VEC's 2026 results pages rather than maintaining a hand-coded list of URLs.
- Preserve the VEC source URL and retrieval timestamp for every district.
- Keep VEC-published transfer values as the source of truth. Do not infer destination flows from differences in progressive totals when explicit transfer rows are available.
- Compare transfer-row sums and progressive totals with the VEC table. Flag mismatches and retain the source figures; do not silently alter counts.
- If a page is missing, incomplete or unparsable, report the district as skipped with the reason. Do not imply that all districts were plotted when they were not.
- Refreshing the script must re-read the current VEC pages and create a new timestamped retrieval record.

## 5. Dashboard behaviour

- One standalone HTML file with a selector for each included district.
- Show stages in count order, with clear headings such as “First preferences” and “After exclusion 1”.
- Show candidate names and stage tallies on the plot; provide party, count, transfer type and source context on hover.
- Include the party legend and a visible retrieval timestamp.
- Keep the district selector responsive and usable when all available districts are included.

## 6. Supporting output

Export a CSV with at least these fields:

`district`, `round`, `source_candidate`, `source_party`, `destination_candidate`, `destination_party`, `votes`, `flow_type`, `source_url`.

Also produce retrieval notes containing the timestamp, number of districts discovered and included, skipped districts, unmatched party affiliations, and count-reconciliation warnings.

## 7. Acceptance criteria

1. Each included district has first-preference nodes and sequential exclusion stages matching its VEC distribution table.
2. Every transfer link agrees with the VEC's reported excluded-candidate transfer row; every carried link agrees with the continuing candidate's prior tally.
3. Where present, Labor nodes and source links are red; Liberal are blue; Nationals are a lighter Liberal blue; Greens are green; One Nation are orange. Other named parties and independents are grey.
4. A district containing major-party candidates must not render all candidates grey. The visible legend must match the plotted colours.
5. Unknown party labels, parse failures and count mismatches are reported. They are not silently converted into a successful grey-coded plot.
6. The selector displays all successfully parsed districts, and the output identifies any districts that were unavailable or skipped.
7. The dashboard includes the retrieval date and source references, and the CSV supports independent review of each flow.
