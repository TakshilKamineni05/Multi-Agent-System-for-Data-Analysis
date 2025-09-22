from src.schemas.models import InsightSpec

def outstanding_no1():
    return {
        "id": "1",
        "name": "Outstanding No. 1",
        "category": "SinglePointInsight",
        "short_description": "Detects when the leading value in a group is significantly higher than all others.",
        "instructions": [
            "Sort values in descending order.",
            "Ignore the largest value and fit a power-law model to the rest.",
            "Predict what the largest should have been.",
            "Compare actual largest vs predicted.",
            "If it’s much bigger than expected, flag as Outstanding No. 1."
        ]
    }


def outstanding_last():
    return {
        "id": "2",
        "name": "Outstanding Last",
        "category": "SinglePointInsight",
        "short_description": "Detects when the lowest value is significantly smaller than all others.",
        "instructions": [
            "Sort values in ascending order.",
            "Ignore the smallest and fit a long-tail model to the rest.",
            "Predict what the smallest should have been.",
            "Compare actual smallest vs predicted.",
            "If it’s much smaller, flag as Outstanding Last."
        ]
    }


def attribution():
    return {
        "id": "3",
        "name": "Attribution",
        "category": "SinglePointInsight",
        "short_description": "Identifies when a single value accounts for at least 50% of the total in a group.",
        "instructions": [
            "Compute share of each value relative to the group total.",
            "Check if the top value >= 50%.",
            "If yes, classify as Attribution."
        ]
    }


def outstanding_top2():
    return {
        "id": "4",
        "name": "Outstanding Top 2",
        "category": "SinglePointInsight",
        "short_description": "Detects when the two largest values are significantly larger than the remaining values.",
        "instructions": [
            "Sort values in descending order.",
            "Take top two values and compare them to the rest.",
            "If both stand out far above expected, flag as Outstanding Top 2."
        ]
    }


def evenness():
    return {
        "id": "5",
        "name": "Evenness",
        "category": "SinglePointInsight",
        "short_description": "Detects when all values in a group are very similar to each other.",
        "instructions": [
            "Check how spread out the values are.",
            "If all are very close together, mark as Evenness."
        ]
    }


def change_point():
    return {
        "id": "6",
        "name": "Change Point",
        "category": "SingleShapeInsight",
        "short_description": "Detects significant changes in a time series, either in mean value, slope, or both.",
        "instructions": [
            "For each point, compare values before vs after.",
            "If a sharp change in average or slope occurs, mark as Change Point."
        ]
    }


def outlier():
    return {
        "id": "7",
        "name": "Outlier",
        "category": "SingleShapeInsight",
        "short_description": "Detects unusual or extreme values in a time series.",
        "instructions": [
            "Compare each point against expected normal behaviour.",
            "If one point is unusually high/low, mark as Outlier."
        ]
    }


def trend():
    return {
        "id": "8",
        "name": "Trend",
        "category": "SingleShapeInsight",
        "short_description": "Detects an increasing or decreasing trend across a time series.",
        "instructions": [
            "Fit a line across the time series.",
            "If slope is positive, call it upward trend.",
            "If slope is negative, call it downward trend."
        ]
    }


def seasonality():
    return {
        "id": "9",
        "name": "Seasonality",
        "category": "SingleShapeInsight",
        "short_description": "Detects repeating cycles or periodic patterns in a time series.",
        "instructions": [
            "Look for repeating cycles or periodic patterns.",
            "If a cycle repeats consistently, mark as Seasonality."
        ]
    }


def clustering_2d():
    return {
        "id": "10",
        "name": "2D Clustering",
        "category": "CompoundInsight",
        "short_description": "Groups data points into clusters in a 2D space defined by two measures.",
        "instructions": [
            "Place points on a 2D plot with X and Y.",
            "Try to group them into clusters.",
            "If clusters appear, mark as 2D Clustering."
        ]
    }


def correlation():
    return {
        "id": "11",
        "name": "Correlation",
        "category": "CompoundInsight",
        "short_description": "Detects correlation between two time series.",
        "instructions": [
            "Compare two time series.",
            "If they move together, flag as Correlation."
        ]
    }


def cross_measure_correlation():
    return {
        "id": "12",
        "name": "Cross-Measure Correlation",
        "category": "CompoundInsight",
        "short_description": "Detects correlation between two different measures across a dataset.",
        "instructions": [
            "Compare two different measures across a dataset.",
            "If they are related, flag as Cross-Measure Correlation."
        ]
    }


# ─────────────────────────────
# Registry for dynamic lookup
# ─────────────────────────────

INSIGHT_FUNCTIONS = {
    "Outstanding No. 1": outstanding_no1,
    "Outstanding Last": outstanding_last,
    "Attribution": attribution,
    "Outstanding Top 2": outstanding_top2,
    "Evenness": evenness,
    "Change Point": change_point,
    "Outlier": outlier,
    "Trend": trend,
    "Seasonality": seasonality,
    "2D Clustering": clustering_2d,
    "Correlation": correlation,
    "Cross-Measure Correlation": cross_measure_correlation,
}
