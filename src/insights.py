from src.models import newInsight, InsightSpec


class InsightList:
    outstanding_no1 = newInsight(
        "1",
        "Outstanding No. 1",
        "SinglePointInsight",
        "Detects when the leading value in a group is significantly higher than all others.",
        [
            "Input: a non-empty list of non-negative values for the same measure.",
            "Sort values in descending order; separate the largest value (x_max) from the rest.",
            "Model the rest of the values as a long-tail/power-like baseline (exclude x_max).",
            "Use the baseline pattern to estimate what the top value would reasonably be if it followed the same pattern.",
            "Compare x_max to this expectation and to the overall spread of the remaining values.",
            "Require that x_max exceeds expectation by a clear margin and is not caused by data errors or unit mix-ups.",
            "If the margin is clear and robust, flag as Outstanding No. 1 and report x_max, its expected value, and a short rationale."
        ]
    )

    outstanding_last = newInsight(
        "2",
        "Outstanding Last",
        "SinglePointInsight",
        "Detects when the lowest value is significantly smaller than all others.",
        [
            "Input: a list of values for the same measure.",
            "Sort values in ascending order; separate the smallest value (x_min) from the rest.",
            "Model the rest of the values as a baseline pattern (exclude x_min).",
            "Estimate what the smallest value would be if it followed the same pattern.",
            "Compare x_min to this expectation and to the spread of the remaining values.",
            "Confirm the result is not explained by missing data, zeros from division-by-zero, or different units.",
            "If x_min is clearly below expectation, flag as Outstanding Last and include a brief explanation."
        ]
    )

    attribution = newInsight(
        "3",
        "Attribution",
        "SinglePointInsight",
        "Identifies when a single value accounts for at least 50% of the total in a group.",
        [
            "Input: a list of non-negative values for the same measure.",
            "Compute each value’s share of the group total; identify the leading value and its share.",
            "If total is near zero, avoid dividing and declare the result inconclusive.",
            "If the leading share is at least half of the total, classify as Attribution.",
            "Report the leader’s share, the second-largest share for context, and the top contributor’s identifier."
        ]
    )

    outstanding_top2 = newInsight(
        "4",
        "Outstanding Top 2",
        "SinglePointInsight",
        "Detects when the two largest values are significantly larger than the remaining values.",
        [
            "Input: a list of values with at least three entries.",
            "Sort values in descending order; separate the top two values from the rest.",
            "Model the remaining values as a baseline; estimate what the top two would be under the same pattern.",
            "Check each of the top two against its expectation and also assess their combined dominance.",
            "Ensure both are individually exceptional and not just the first value alone.",
            "If both exceed expectations with a clear margin, flag as Outstanding Top 2 and summarize why."
        ]
    )

    evenness = newInsight(
        "5",
        "Evenness",
        "SinglePointInsight",
        "Detects when all values in a group are very similar to each other.",
        [
            "Input: a list of values for the same measure.",
            "Assess dispersion using simple, unit-appropriate checks (e.g., max/min ratio and distance from median).",
            "Confirm the values are not all rounded or capped at the same threshold unless that’s expected.",
            "If the spread is very small relative to the central value, classify as Evenness.",
            "Report the typical value (median) and a concise statement about low variability."
        ]
    )

    # ─────────────────────────────
    # Single Shape Insights
    # ─────────────────────────────

    change_point = newInsight(
        "6",
        "Change Point",
        "SingleShapeInsight",
        "Detects significant changes in a time series, either in mean value, slope, or both.",
        [
            "Input: a time-ordered series of numeric values with timestamps.",
            "Choose a reasonable window size based on sampling cadence (e.g., a few periods on each side).",
            "For each candidate index with enough neighbors, compare the segment before vs the segment after.",
            "Look for a persistent shift (level change) and/or a shift in direction (slope change).",
            "Prefer candidates where the change remains in the following segment, not just a one-off spike.",
            "Avoid labeling points at obvious seasonal boundaries as change points unless the pattern itself changes.",
            "Return the top change point(s) with a short rationale describing before/after behavior."
        ]
    )

    outlier = newInsight(
        "7",
        "Outlier",
        "SingleShapeInsight",
        "Detects unusual or extreme values in a time series.",
        [
            "Input: a time-ordered series.",
            "Estimate the normal range using the overall level or a rolling neighborhood around each point.",
            "Identify points that clearly deviate from their expected local range.",
            "Reduce false positives by checking that neighboring points are not showing the same level.",
            "Exclude known data issues (e.g., missing to zero, duplicated spikes) where possible.",
            "Return a list of outlier indices with short human-readable reasons (e.g., 'single-day spike')."
        ]
    )

    trend = newInsight(
        "8",
        "Trend",
        "SingleShapeInsight",
        "Detects an increasing or decreasing trend across a time series.",
        [
            "Input: a time-ordered series.",
            "Fit a simple line or smooth curve to represent the overall direction.",
            "Check that the direction (up or down) holds across most of the series, not just endpoints.",
            "Verify the direction is not dominated by a handful of extreme points.",
            "Classify as upward or downward trend and add a concise explanation referencing early vs late values."
        ]
    )

    seasonality = newInsight(
        "9",
        "Seasonality",
        "SingleShapeInsight",
        "Detects repeating cycles or periodic patterns in a time series.",
        [
            "Input: a time-ordered series with roughly regular cadence.",
            "Generate candidate period lengths that make sense for the data (e.g., 7, 30, 52 for daily/weekly/monthly contexts).",
            "For each candidate period, compare the series to itself shifted by that period and evaluate consistency across the whole span.",
            "Prefer periods that repeat over multiple cycles and are not explained by one-off events.",
            "Confirm that the repeating structure is stronger than random fluctuations.",
            "If a dominant repeating period is found, mark as Seasonality and report the period length and an example of repeated peaks/valleys."
        ]
    )

    # ─────────────────────────────
    # Compound Insights
    # ─────────────────────────────

    clustering_2d = newInsight("10",
                               "2D Clustering",
                               "CompoundInsight",
                               "Groups data points into clusters in a 2D space defined by two measures.",
                               [
                                   "Input: two equal-length numeric arrays X and Y representing the same items.",
                                   "Standardize scales if X and Y are in very different units to avoid dominance by one axis.",
                                   "Try a small range of cluster counts (e.g., k in (2,3,4)) and choose a value that yields compact, well-separated groups.",
                                   "Reject clusterings where one cluster captures almost all points or where groups obviously overlap.",
                                   "Return the chosen k, a cluster label per point, and a short summary of each cluster’s rough center."
                               ]
                               )

    correlation = newInsight(
        "11",
        "Correlation",
        "CompoundInsight",
        "Detects correlation between two time series.",
        [
            "Input: two time-ordered series X and Y aligned to the same timestamps.",
            "Handle missing timestamps by aligning both series to their intersection and dropping unmatched points.",
            "Optionally remove obvious trends or seasonality if they would mask co-movement.",
            "Assess whether X and Y move together overall (both up/down at similar times).",
            "Check basic robustness: ensure the relationship is not driven by only a few extreme points.",
            "If they co-move consistently, flag as Correlation and provide a brief description of the relationship (e.g., 'rise together')."
        ]
    )

    cross_measure_correlation = newInsight(
        "12",
        "Cross-Measure Correlation",
        "CompoundInsight",
        "Detects correlation between two different measures across a dataset.",
        [
            "Input: two equal-length arrays M1 and M2 measured for the same set of items.",
            "Confirm both arrays refer to the same items in the same order; if not, align by item keys before comparing.",
            "Scan for overall co-variation: do higher M1 values generally correspond to higher (or lower) M2 values?",
            "Check that any apparent relationship is not created by a few extremely large or small items.",
            "If a consistent relationship is present, flag as Cross-Measure Correlation and summarize the direction (positive/negative) and a plain English rationale."
        ]
    )

    all: list[InsightSpec] = [
        outstanding_no1,
        outstanding_last,
        attribution,
        outstanding_top2,
        evenness,
        change_point,
        outlier,
        trend,
        seasonality,
        clustering_2d,
        correlation,
        cross_measure_correlation
    ]
