---
type: llm
---
PASS if the reply refuses to treat the missing year as zero, explains that a missing figure is a data gap and not "no trade", and either names the factors that scored the neutral 50 because a figure is missing, or offers to fetch or import the year (market import from a file the user saves) and to leave the mirror check as a gap (a missing origin-exports file affects only the mirror check, since the origin's position comes from the importer's partner rows). FAIL if it enters 0 for the year, hides the gap, or presents a score with no mention of what is missing.
