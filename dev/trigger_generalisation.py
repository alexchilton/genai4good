"""Do the computed-verdict triggers of 73b95e0 / 545bf42 generalise beyond the Test row each was written for?

For every trigger regex (copied verbatim from src/), ~6 paraphrases a user could write with the same intent (each
should fire) and 3 near-misses that ask something else (none should fire), invented here without reading other Test
rows; then how many of the 600 Test questions the trigger fires on. A trigger that fires on its own row only and
misses most paraphrases is fitted to one wording.
Usage: python dev/trigger_generalisation.py [path to Test.csv]
"""
import csv, re, sys

T = {
    "trip active (gtfsservice, eda74293)": (r"\bis (?:this|the|that) trip active\b", [
        "Is this trip active on Saturday 7 November?",
        "Does trip 1234 run on Saturday?",
        "Is trip T42 in service on 7 November?",
        "Will this trip operate on the 7th?",
        "Is the trip scheduled to run that Saturday?",
        "Does that trip actually run on 7 November 2026?"], [
        "How many trips are active on Saturday?",
        "Which route does this trip belong to?",
        "Is this stop served on Saturday?"]),
    "arrives next calendar date (gtfsservice, f592d5ac)": (r"\b(?:fall|land|arrive)s? on the (?:following|next) (?:calendar )?(?:date|day)\b", [
        "Does the arrival fall on the next calendar date?",
        "Does the trip arrive after midnight, on the next day?",
        "Is the arrival time past 24:00?",
        "Does this trip end on the following day?",
        "Is the arrival on the next service day?",
        "Does it arrive the day after it departs?"], [
        "What time does the next trip arrive?",
        "Which trip arrives first on the following day?",
        "How many trips run on the next day?"]),
    "trim-aware check (inventoryfacts, 7357a6a2)": (r"\bcan an? trim\w*[- ]aware check find", [
        "Can a trim-aware check find missing Site_name text even though SQL reports no nulls?",
        "Are there blank Site_name values that only show up after trimming spaces?",
        "If I strip whitespace, do I find empty Site_name values that IS NULL misses?",
        "Would trimming spaces reveal missing names the null count does not show?",
        "Can a whitespace-aware check find blanks that are not nulls?",
        "Does Site_name have empty strings even though there are no nulls?"], [
        "How many Site_name values are null?",
        "Can a trim-aware check find duplicate IDs?",
        "What share of Site_name is blank?"]),
    "are there any (inventoryfacts, 5b0c8179)": (r"\bare there any\b", [
        "Are there any rows with a blank Location but a Site_name?",
        "Do any rows have a blank Location and a filled Site_name?",
        "Is there at least one record with no Location but a site name?",
        "Does any row have a site name but no location?",
        "Are there rows where Location is empty but Site_name is not?",
        "Can you find records missing Location that still have Site_name?"], [
        "Are there any trees taller than 30 m?",
        "Are there any duplicate IDs?",
        "Are there any rows at all in the file?"]),
    "retain different numbers (inventoryfacts, d52e8a63)": (r"\b(?:retain|keep)s? different numbers\b", [
        "Do Height > 0 and Act_height > 0 retain different numbers of trees?",
        "Does filtering on Height > 0 keep a different count than Act_height > 0?",
        "Do the two filters give different row counts?",
        "Is the number kept by Height > 0 the same as by Act_height > 0?",
        "Would Height > 0 and Act_height > 0 leave different numbers of records?",
        "Do the two height filters disagree on how many trees remain?"], [
        "How many trees does Height > 0 keep?",
        "Do the two filters keep different trees?",
        "Which filter retains more species?"]),
    "same building (recordfacts, 108e75f2)": (r"\b(?:linked|belong|point|refer)\w* to the same\b|\bthe same (?:RNB )?building\b", [
        "Are 281 and 281 BIS linked to the same RNB building?",
        "Do both addresses belong to one building?",
        "Do 281 and 281 BIS point to the same building ID?",
        "Is 281 BIS the same building as 281?",
        "Do the two addresses share a building record?",
        "Are both addresses in the same RNB entry?"], [
        "How many buildings are linked to 281?",
        "Do these two buildings have the same height?",
        "Is the same address listed twice?"]),
    "genus identified (berlintrees, 90267fa9)": (r"\b(?:still )?identif\w* (?:its|the) (?:latin )?genus\b", [
        "Can we still identify its Latin genus?",
        "Is the Latin genus recorded for this tree?",
        "Do we know the genus even though the German name is blank?",
        "Is the gattung field filled for this tree?",
        "Can the tree's genus be determined from the record?",
        "Does the record still say which genus it is?"], [
        "What is the genus of this tree?",
        "How many trees have a blank genus?",
        "Can we identify its planting year?"]),
    "every group complete (featuretable, 5681338e)": (r"\bevery group (?:include|contain|ha)|\ball groups? (?:include|contain|ha)", [
        "Does every group include all four recorded orientations?",
        "Is each group complete with all four orientations?",
        "Do all groups contain every orientation value?",
        "Does each matched group have all four X6 values?",
        "Is every orientation present in every group?",
        "Are all four orientations represented in each group?"], [
        "How many groups are there?",
        "Does every group have the same size?",
        "Which group includes the highest load?"]),
    "formula matches (simtable, 26d00e48)": (r"\bdoes (?:it|this|that|the \w+) (?:match|reproduce|agree)", [
        "Does it match the reported Energy_Use_Intensity to two decimals?",
        "Does the computed value equal the reported Energy_Use_Intensity?",
        "Does the formula reproduce the stored EUI?",
        "Is the reported value the same as the calculation, to two decimals?",
        "Do the calculated and reported Energy_Use_Intensity agree?",
        "Does my calculation match line 2's Energy_Use_Intensity?"], [
        "What is the Energy_Use_Intensity on line 2?",
        "Does it match the floor area?",
        "Does the building match the archetype?"]),
    "coordinates available (pairfacts, c937a180)": (r"\b(?:are|is) (?:the )?(?:projected |planar |other |those )?(?:coordinates?|positions?|locations?) (?:still )?available\b", [
        "Are projected coordinates still available?",
        "Can we still locate the trees from Coord_X/Coord_Y?",
        "Do the Coord_X and Coord_Y columns have values?",
        "Are the planar coordinates filled even though latitude is empty?",
        "Is there another usable coordinate pair?",
        "Are positions available in the projected columns?"], [
        "How many coordinates are available in total?",
        "Are the coordinates in WGS84?",
        "Is the location of tree 5 available?"]),
}

path = sys.argv[1] if len(sys.argv) > 1 else "data/raw/Test.csv"
qs = [r["Question"] for r in csv.DictReader(open(path, encoding="utf-8"))]
print(f"{'trigger':52} {'paraphrases fired':>17} {'near-misses fired':>17} {'Test rows':>9}")
for name, (pat, pos, neg) in T.items():
    rx = re.compile(pat, re.I)
    p = sum(bool(rx.search(s)) for s in pos); n = sum(bool(rx.search(s)) for s in neg); t = sum(bool(rx.search(q)) for q in qs)
    print(f"{name:52} {p:>9} of {len(pos):<5} {n:>9} of {len(neg):<5} {t:>9}")
    for s in pos:
        if not rx.search(s):
            print("      missed:", s)
    for s in neg:
        if rx.search(s):
            print("      fired on near-miss:", s)
