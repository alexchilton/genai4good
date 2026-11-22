"""The fact modules: each reads one family of source files and returns fact lines with their evidence, no model call.
raster_facts first (its lines are listed separately), then every other module in this order."""
import berlintrees
import budgetfacts
import cityjsonfacts
import featuretable
import graphtables
import gtfsroute
import gtfsservice
import ifctables
import inventoryfacts
import keyfacts
import lazfacts
import layerfacts
import loadseries
import grdffacts
import needfacts
import pairfacts
import panelfacts
import periodseries
import proxyfacts
import rangefacts
import raster
import recordfacts
import simtable
import stats19facts
import techfacts
import utilityseries
import xmltables
import zurichtrees


def computed_facts(row, sids, dec, log=print):
    """-> (rfacts, lfacts): [(fact line, sid, locator, quote[, verdict])] from the raster module and from the rest."""
    DECIMALS = {"n": dec} if dec is not None else {}
    try:
        rfacts = raster.raster_facts(row["Question"], sids, row["Context"])   # GeoTIFF zonal statistics, no model call (66 of 600 Test)
    except Exception as e:
        rfacts = []; log(f"  raster: failed {type(e).__name__}: {str(e)[:120]}")
    lfacts = []
    for what, fn in (("lazfacts", lambda: lazfacts.laz_facts(row["Question"], sids, DECIMALS.get("n", 2))),     # LAZ header, classes
                     ("ifcfacts", lambda: ifctables.ifc_facts(row["Question"], sids, DECIMALS.get("n", 2))),   # IfcSpace inventory
                     ("gtfsroute", lambda: gtfsroute.route_facts(row["Question"], row["Context"], sids)),     # pathways, timetables
                     ("layerfacts", lambda: layerfacts.layer_facts(row["Question"], row["Context"], sids, DECIMALS.get("n", 2))),   # both layers
                     ("graphfacts", lambda: graphtables.graph_facts(row["Question"], sids, DECIMALS.get("n", 2))),   # links, breakdowns
                     ("surfaces", lambda: graphtables.surface_facts(row["Question"], row["Context"], sids, DECIMALS.get("n", 2))),   # 3D roofs
                     ("bboxes", lambda: graphtables.bbox_facts(row["Question"], sids, DECIMALS.get("n", 2))),   # named records' rectangles
                     ("graphrecords", lambda: graphtables.record_facts(row["Question"], row["Context"], sids, DECIMALS.get("n", 2))),   # named records' cards
                     ("editions", lambda: xmltables.edition_facts(row["Question"], sids, DECIMALS.get("n", 2))),   # two XML editions
                     ("budget", lambda: budgetfacts.budget_facts(row["Question"], row["Context"], sids, DECIMALS.get("n", 2))),   # named costs
                     ("panel", lambda: panelfacts.panel_facts(row["Question"], sids, DECIMALS.get("n", 2))),   # daily + hourly series
                     ("records", lambda: recordfacts.record_facts(row["Question"], row["Context"], sids, DECIMALS.get("n", 2))),   # nested JSON records
                     ("gtfsservice", lambda: gtfsservice.service_facts(row["Question"], row["Context"], sids)),   # service days, named trips
                     ("simtable", lambda: simtable.sim_facts(row["Question"], row["Context"], sids, DECIMALS.get("n", 2))),   # simulation CSV + dictionary
                     ("featuretable", lambda: featuretable.feature_facts(row["Question"], sids, DECIMALS.get("n", 2))),   # numeric experiment sheet
                     ("periodseries", lambda: periodseries.period_facts(row["Question"], sids, DECIMALS.get("n", 2))),   # one row per period label
                     ("ranges", lambda: rangefacts.range_facts(row["Question"], row["Context"], sids, DECIMALS.get("n", 2))),   # period-range totals, any table
                     ("loadseries", lambda: loadseries.load_facts(row["Question"], row["Context"], sids, DECIMALS.get("n", 2))),   # interval load panel
                     ("inventory", lambda: inventoryfacts.inventory_facts(row["Question"], row["Context"], sids, DECIMALS.get("n", 2))),   # rule-noted inventories
                     ("cityjson", lambda: cityjsonfacts.cityjson_facts(row["Question"], row["Context"], sids)),   # 3DBAG pages
                     ("need", lambda: needfacts.need_facts(row["Question"], row["Context"], sids)),   # statistics workbooks
                     ("stats19", lambda: stats19facts.stats19_facts(row["Question"], row["Context"], sids, DECIMALS.get("n", 2))),   # coded collision tables
                     ("zurich", lambda: zurichtrees.zurich_facts(row["Question"], row["Context"], sids, DECIMALS.get("n", 2))),   # Zürich tree files
                     ("berlin", lambda: berlintrees.berlin_facts(row["Question"], row["Context"], sids, DECIMALS.get("n", 2))),   # Berlin tree layers
                     ("utility", lambda: utilityseries.utility_facts(row["Question"], row["Context"], sids, DECIMALS.get("n", 2))),   # eThekwini workbooks
                     ("pairs", lambda: pairfacts.pair_facts(row["Question"], sids, DECIMALS.get("n", 2))),   # complete column pairs
                     ("keys", lambda: keyfacts.key_facts(row["Question"], sids, DECIMALS.get("n", 2))),
                     ("keyoverlap", lambda: keyfacts.key_overlap(row["Question"], sids)),   # key sets of two or three tables
                     ("tech", lambda: techfacts.tech_facts(row["Question"], sids)),   # encoding and decimal mark
                     ("proxy", lambda: proxyfacts.proxy_facts(row["Question"], row["Context"], sids, DECIMALS.get("n", 2))),   # area x intensity proxies   # multi-column keys, blank vs zero
                     ("grdf", lambda: grdffacts.grdf_facts(row["Question"], row["Context"], sids, DECIMALS.get("n", 2)))):   # GRDF monthly + annual
        try:
            lfacts += fn()
        except Exception as e:
            log(f"  {what}: failed {type(e).__name__}: {str(e)[:120]}")
    return rfacts, lfacts
