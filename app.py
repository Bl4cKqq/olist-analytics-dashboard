"""Olist E-Commerce: Revenue, Logistics & Customer Satisfaction Dashboard."""

from pathlib import Path
import numpy as np
import pandas as pd
import plotly.express as px
from scipy import stats
import streamlit as st

st.set_page_config(
    page_title="Olist E-Commerce Analytics",
    page_icon="📦",
    layout="wide",
    initial_sidebar_state="expanded",
)


@st.cache_data
def load_data() -> pd.DataFrame:
    """Load cleaned Olist dataset (prefer Parquet for speed, fallback to CSV)."""
    clean_dir = Path(__file__).resolve().parent / "data" / "cleaned"
    parquet_path = clean_dir / "olist_cleaned.parquet"
    csv_path = clean_dir / "olist_cleaned.csv"

    if parquet_path.exists():
        df = pd.read_parquet(parquet_path)
    elif csv_path.exists():
        df = pd.read_csv(
            csv_path,
            parse_dates=[
                "order_purchase_timestamp",
                "order_delivered_customer_date",
                "order_estimated_delivery_date",
            ],
        )
    else:
        st.error(
            "Cleaned dataset not found in `data/cleaned/`. "
            "Run `python clean_data.py` first."
        )
        st.stop()

    for col in (
        "order_purchase_timestamp",
        "order_delivered_customer_date",
        "order_estimated_delivery_date",
    ):
        df[col] = pd.to_datetime(df[col], errors="coerce")

    df["purchase_day"] = df["order_purchase_timestamp"].dt.date
    return df


def format_brl(value: float) -> str:
    """Format Brazilian Real values compactly."""
    if value >= 1_000_000:
        return f"R$ {value / 1_000_000:,.2f}M"
    if value >= 1_000:
        return f"R$ {value / 1_000:,.1f}K"
    return f"R$ {value:,.2f}"


def main() -> None:
    df = load_data()

    # -------------------------------------------------------------------------
    # SIDEBAR FILTERS
    # -------------------------------------------------------------------------
    st.sidebar.header("Dashboard Filters")

    min_date = df["purchase_day"].min()
    max_date = df["purchase_day"].max()
    date_selection = st.sidebar.date_input(
        "Purchase Date Range",
        value=(min_date, max_date),
        min_value=min_date,
        max_value=max_date,
    )
    if isinstance(date_selection, tuple):
        if len(date_selection) == 2:
            start_date, end_date = date_selection
        elif len(date_selection) == 1:
            start_date, end_date = date_selection[0], max_date
            st.sidebar.caption("Select an end date to apply a custom range.")
        else:
            start_date, end_date = min_date, max_date
    elif date_selection is None:
        start_date, end_date = min_date, max_date
    else:
        start_date = end_date = date_selection

    if start_date > end_date:
        start_date, end_date = end_date, start_date

    all_states = sorted(df["customer_state"].dropna().unique().tolist())
    selected_states = st.sidebar.multiselect(
        "Customer State (empty = All)",
        options=all_states,
        default=[],
    )

    all_categories = sorted(df["product_category"].dropna().unique().tolist())
    selected_categories = st.sidebar.multiselect(
        "Product Category (empty = All)",
        options=all_categories,
        default=[],
    )

    # Apply filters
    mask = (df["purchase_day"] >= start_date) & (df["purchase_day"] <= end_date)
    if selected_states:
        mask &= df["customer_state"].isin(selected_states)
    if selected_categories:
        mask &= df["product_category"].isin(selected_categories)

    filtered_df = df.loc[mask].copy()

    if filtered_df.empty:
        st.warning("No orders match the current filter selection. Try widening your filters.")
        st.stop()

    # Order-level view (1 row = 1 unique order) for delivery & review metrics
    orders_df = filtered_df.drop_duplicates(subset="order_id").copy()

    # -------------------------------------------------------------------------
    # HEADER & TOP KPI CARDS
    # -------------------------------------------------------------------------
    st.title("Olist E-Commerce: Revenue, Logistics & Customer Satisfaction")
    st.caption(
        f"Showing **{len(orders_df):,}** delivered orders (**{len(filtered_df):,}** items) "
        f"from **{start_date}** to **{end_date}**."
    )

    total_revenue = filtered_df["total_item_value"].sum()
    total_orders = len(orders_df)
    aov = total_revenue / total_orders if total_orders else 0.0
    late_order_count = int(orders_df["is_late"].sum())
    late_rate = orders_df["is_late"].mean() * 100
    avg_review = orders_df["review_score"].mean()
    on_time_review = orders_df.loc[~orders_df["is_late"], "review_score"].mean()
    late_review = orders_df.loc[orders_df["is_late"], "review_score"].mean()

    has_both_reviews = pd.notna(on_time_review) and pd.notna(late_review)
    review_delta = (
        f"-{on_time_review - late_review:.2f}★ when late"
        if has_both_reviews
        else None
    )
    review_help = (
        f"On-time: {on_time_review:.2f}★ vs. Late: {late_review:.2f}★"
        if has_both_reviews
        else "Order-level average customer review score (1–5 scale)."
    )

    k1, k2, k3, k4, k5 = st.columns(5)
    k1.metric(
        "Gross Revenue",
        format_brl(total_revenue),
        help="Sum of item price + freight across delivered orders (BRL).",
    )
    k2.metric(
        "Unique Orders",
        f"{total_orders:,}",
        delta=f"{len(filtered_df):,} items sold",
        delta_color="off",
    )
    k3.metric(
        "Avg Order Value",
        f"R$ {aov:,.2f}",
        help="Gross Revenue (price + freight) divided by unique delivered orders.",
    )
    k4.metric(
        "Late Delivery Rate",
        f"{late_rate:.2f}%",
        delta=f"{late_order_count:,} late orders",
        delta_color="off",
    )
    k5.metric(
        "Avg Review Score",
        f"{avg_review:.2f} / 5.00" if pd.notna(avg_review) else "N/A",
        delta=review_delta,
        delta_color="inverse",
        help=review_help,
    )

    st.divider()

    # -------------------------------------------------------------------------
    # MAIN TABS
    # -------------------------------------------------------------------------
    tab_rev, tab_ops, tab_sim = st.tabs(
        [
            "📈 Revenue & Categories",
            "🚚 Delivery & Ratings Impact",
            "🎯 What-If Impact Simulator",
        ]
    )

    # === TAB 1: REVENUE & CATEGORIES ===
    with tab_rev:
        monthly = (
            filtered_df.groupby("purchase_month", as_index=False)
            .agg(
                revenue=("total_item_value", "sum"),
                orders=("order_id", "nunique"),
            )
            .sort_values("purchase_month")
        )

        col_l, col_r = st.columns([3, 2])
        with col_l:
            peak_row = monthly.loc[monthly["revenue"].idxmax()]
            peak_month = str(peak_row["purchase_month"])
            peak_rev = float(peak_row["revenue"])
            monthly_title = (
                f"Monthly Revenue Peaked in {peak_month} at {format_brl(peak_rev)}"
            )
            peak_note = (
                f"Black Friday Peak ({peak_month}: {format_brl(peak_rev)})"
                if peak_month == "2017-11"
                else f"Peak: {peak_month} ({format_brl(peak_rev)})"
            )

            fig_monthly = px.line(
                monthly,
                x="purchase_month",
                y="revenue",
                markers=True,
                hover_data={"revenue": ":,.2f", "orders": ":,"},
                title=monthly_title,
                labels={
                    "purchase_month": "Month",
                    "revenue": "Gross Revenue (R$)",
                    "orders": "Unique Orders",
                },
            )
            fig_monthly.update_traces(
                hovertemplate=(
                    "<b>%{x}</b><br>"
                    "Gross Revenue: R$ %{y:,.2f}<br>"
                    "Unique Orders: %{customdata[0]:,}<extra></extra>"
                )
            )
            fig_monthly.update_layout(
                xaxis_tickangle=-45,
                hovermode="x unified",
                yaxis_tickprefix="R$ ",
                yaxis_separatethousands=True,
            )
            fig_monthly.add_annotation(
                x=peak_month,
                y=peak_rev,
                text=peak_note,
                showarrow=True,
                arrowhead=2,
                ay=-35,
            )
            st.plotly_chart(
                fig_monthly,
                width="stretch",
                alt=monthly_title,
            )

        with col_r:
            cat_sales = (
                filtered_df.groupby("product_category", as_index=False)
                .agg(
                    revenue=("total_item_value", "sum"),
                    items_sold=("order_item_id", "count"),
                    avg_review=("review_score", "mean"),
                )
                .sort_values(["revenue", "product_category"], ascending=[False, True])
                .reset_index(drop=True)
            )
            cat_sales["cum_share"] = (
                cat_sales["revenue"].cumsum() / cat_sales["revenue"].sum()
            )
            top_80_count = int((cat_sales["cum_share"] <= 0.80).sum()) + 1
            top_80_count = min(top_80_count, len(cat_sales))

            cat_title = (
                f"Top {top_80_count} of {len(cat_sales)} Categories Drive 80% of Filtered Revenue"
            )
            top10_cats = cat_sales.head(10).sort_values(
                ["revenue", "product_category"], ascending=[True, False]
            )
            fig_cats = px.bar(
                top10_cats,
                x="revenue",
                y="product_category",
                orientation="h",
                color="avg_review",
                color_continuous_scale="RdYlGn",
                range_color=[3.0, 5.0],
                hover_data={
                    "revenue": ":,.2f",
                    "items_sold": ":,",
                    "avg_review": ":.2f",
                },
                title=cat_title,
                labels={
                    "revenue": "Gross Revenue (R$)",
                    "product_category": "Category",
                    "items_sold": "Items Sold",
                    "avg_review": "Avg Rating",
                },
            )
            fig_cats.update_layout(
                xaxis_tickprefix="R$ ",
                xaxis_separatethousands=True,
            )
            st.plotly_chart(
                fig_cats,
                width="stretch",
                alt=cat_title,
            )

        st.info(
            f"**Pareto 80/20 Concentration:** The top **{top_80_count}** out of "
            f"**{len(cat_sales)}** categories ({top_80_count / len(cat_sales) * 100:.1f}%) "
            f"generate **80%** of filtered gross revenue."
        )

    # === TAB 2: DELIVERY & RATINGS IMPACT ===
    with tab_ops:
        bins = [-np.inf, -1, 0, 3, 7, np.inf]
        labels = ["Early", "On Time", "1–3 Days Late", "4–7 Days Late", "8+ Days Late"]
        orders_df["delay_bucket"] = pd.cut(
            orders_df["delay_days"], bins=bins, labels=labels
        )

        delay_impact = (
            orders_df.groupby("delay_bucket", observed=True, as_index=False)
            .agg(
                avg_review=("review_score", "mean"),
                order_count=("order_id", "count"),
            )
        )

        col_a, col_b = st.columns(2)
        with col_a:
            late_bucket_rows = delay_impact[
                delay_impact["delay_bucket"].isin(
                    ["1–3 Days Late", "4–7 Days Late", "8+ Days Late"]
                )
            ].dropna(subset=["avg_review"])

            if pd.notna(on_time_review) and not late_bucket_rows.empty:
                worst_row = late_bucket_rows.loc[
                    late_bucket_rows["avg_review"].idxmin()
                ]
                delay_title = (
                    f"Ratings Drop from {on_time_review:.2f}★ On-Time to "
                    f"{worst_row['avg_review']:.2f}★ When {worst_row['delay_bucket']}"
                )
            else:
                delay_title = "Customer Review Score by Delivery Punctuality"

            fig_delay = px.bar(
                delay_impact,
                x="delay_bucket",
                y="avg_review",
                text=delay_impact["avg_review"].round(2),
                color="avg_review",
                color_continuous_scale="RdYlGn",
                range_color=[1, 5],
                hover_data={"order_count": ":,", "avg_review": ":.2f"},
                title=delay_title,
                labels={
                    "delay_bucket": "Delivery Timing vs. Estimate",
                    "avg_review": "Average Review Score (1–5)",
                    "order_count": "Orders",
                },
            )
            fig_delay.update_traces(textposition="outside")
            fig_delay.update_layout(yaxis_range=[0, 5.3])
            fig_delay.update_coloraxes(showscale=False)
            st.plotly_chart(
                fig_delay,
                width="stretch",
                alt=delay_title,
            )

        with col_b:
            min_state_orders = st.slider(
                "Minimum orders per state",
                min_value=1,
                max_value=1000,
                value=min(500, max(1, int(total_orders * 0.01))),
                step=5,
            )
            state_rev = filtered_df.groupby("customer_state", as_index=False)[
                "total_item_value"
            ].sum()
            state_ops = (
                orders_df.groupby("customer_state", as_index=False)
                .agg(
                    orders=("order_id", "count"),
                    late_rate=("is_late", "mean"),
                    median_delivery_days=("delivery_days", "median"),
                )
            )
            state_summary = state_rev.merge(state_ops, on="customer_state")
            state_summary["late_rate_pct"] = state_summary["late_rate"] * 100
            major_states = state_summary[
                state_summary["orders"] >= min_state_orders
            ].sort_values(
                ["late_rate_pct", "orders", "customer_state"],
                ascending=[False, False, True],
            )

            if major_states.empty:
                st.info("Lower the minimum orders slider to display state bottlenecks.")
            else:
                worst_state = major_states.iloc[0]
                states_title = (
                    f"{worst_state['customer_state']} Leads State Bottlenecks at "
                    f"{worst_state['late_rate_pct']:.1f}% Late ({min_state_orders:,}+ Orders)"
                )
                fig_states = px.bar(
                    major_states,
                    x="customer_state",
                    y="late_rate_pct",
                    color="median_delivery_days",
                    color_continuous_scale="Reds",
                    hover_data={
                        "orders": ":,",
                        "total_item_value": ":,.2f",
                        "late_rate_pct": ":.2f",
                        "median_delivery_days": ":.1f",
                    },
                    title=states_title,
                    labels={
                        "customer_state": "State",
                        "late_rate_pct": "Late Rate (%)",
                        "median_delivery_days": "Median Delivery Days",
                        "orders": "Delivered Orders",
                        "total_item_value": "Gross Revenue (R$)",
                    },
                )
                st.plotly_chart(
                    fig_states,
                    width="stretch",
                    alt=states_title,
                )

        # Statistical significance card (Welch's t-test)
        on_time_scores = orders_df.loc[~orders_df["is_late"], "review_score"].dropna()
        late_scores = orders_df.loc[orders_df["is_late"], "review_score"].dropna()
        if len(on_time_scores) >= 2 and len(late_scores) >= 2:
            t_stat, p_val = stats.ttest_ind(on_time_scores, late_scores, equal_var=False)
            star_gap = on_time_scores.mean() - late_scores.mean()
            if p_val < 1e-4:
                st.success(
                    f"**Verified Business Impact:** On-time orders average "
                    f"**{on_time_scores.mean():.2f}★** (n = {len(on_time_scores):,}) vs. "
                    f"**{late_scores.mean():.2f}★** for late orders (n = {len(late_scores):,}) — "
                    f"a **{star_gap:.2f}-star penalty** confirmed at >99.99% confidence "
                    f"*(Welch's t-test: t = {t_stat:.2f}, p < 0.0001)*."
                )
            else:
                st.success(
                    f"**Verified Business Impact:** On-time orders average "
                    f"**{on_time_scores.mean():.2f}★** (n = {len(on_time_scores):,}) vs. "
                    f"**{late_scores.mean():.2f}★** for late orders (n = {len(late_scores):,}) — "
                    f"a **{star_gap:.2f}-star difference** "
                    f"*(Welch's t-test: t = {t_stat:.2f}, p = {p_val:.4f})*."
                )

    # === TAB 3: WHAT-IF IMPACT SIMULATOR ===
    with tab_sim:
        st.subheader("Logistics Improvement Simulator — Top Priority Cities")
        st.markdown(
            "Model how reducing late deliveries in the highest-impact cities lifts "
            "platform-wide customer satisfaction and eliminates preventable 1–3★ reviews."
        )

        reviewed = orders_df.dropna(subset=["review_score"]).copy()
        if reviewed.empty or reviewed["is_late"].sum() == 0:
            st.info("No reviewed late orders in the current filter selection.")
        elif (~reviewed["is_late"]).sum() == 0:
            st.info(
                "No on-time reviewed orders in the current filter selection "
                "to use as a recovery baseline."
            )
        else:
            reviewed["city_state"] = (
                reviewed["customer_city"] + ", " + reviewed["customer_state"]
            )
            reviewed["is_bad_review"] = reviewed["review_score"] <= 3

            min_city_floor = 1 if len(reviewed) < 500 else 20
            default_min_city = 300 if len(reviewed) >= 5000 else min_city_floor
            city_step = 1 if min_city_floor == 1 else 20

            c_ctrl1, c_ctrl2, c_ctrl3 = st.columns(3)
            with c_ctrl1:
                reduction_pct = st.slider(
                    "Delay Reduction Target in Priority Cities (%)",
                    min_value=0,
                    max_value=100,
                    value=50,
                    step=5,
                )
            with c_ctrl2:
                top_n = st.slider(
                    "Number of Priority Cities to Fix",
                    min_value=1,
                    max_value=20,
                    value=10,
                    step=1,
                )
            with c_ctrl3:
                min_city_orders = st.slider(
                    "Min Reviewed Orders per City",
                    min_value=min_city_floor,
                    max_value=1000,
                    value=default_min_city,
                    step=city_step,
                )

            total_rev_orders = len(reviewed)
            total_late = int(reviewed["is_late"].sum())
            cur_avg = reviewed["review_score"].mean()
            on_time_avg = reviewed.loc[~reviewed["is_late"], "review_score"].mean()
            on_time_bad_rate = reviewed.loc[~reviewed["is_late"], "is_bad_review"].mean()

            city_stats = (
                reviewed.groupby("city_state", as_index=False)
                .agg(
                    total_orders=("order_id", "count"),
                    late_orders=("is_late", "sum"),
                    late_rate_pct=("is_late", lambda x: x.mean() * 100),
                    median_delivery_days=("delivery_days", "median"),
                    avg_rating=("review_score", "mean"),
                    avg_rating_when_late=(
                        "review_score",
                        lambda s: s[reviewed.loc[s.index, "is_late"]].mean(),
                    ),
                    bad_reviews_when_late=(
                        "is_bad_review",
                        lambda s: s[reviewed.loc[s.index, "is_late"]].sum(),
                    ),
                )
            )

            big_cities = city_stats[city_stats["total_orders"] >= min_city_orders].copy()
            if big_cities.empty:
                st.warning("No cities meet the minimum order threshold. Lower the slider above.")
            else:
                big_cities["city_rating_gap"] = big_cities["late_orders"] * (
                    on_time_avg
                    - big_cities["avg_rating_when_late"].fillna(on_time_avg)
                )
                big_cities["share_of_all_delays_pct"] = (
                    big_cities["late_orders"] / total_late * 100
                )
                big_cities["platform_rating_lift"] = (
                    big_cities["city_rating_gap"] / total_rev_orders
                )

                top_cities = (
                    big_cities.sort_values(
                        ["late_orders", "total_orders", "city_state"],
                        ascending=[False, False, True],
                    )
                    .head(top_n)
                    .reset_index(drop=True)
                )

                frac = reduction_pct / 100.0
                sim_late_fixed = top_cities["late_orders"].sum() * frac
                sim_delay_share = sim_late_fixed / total_late * 100
                sim_rating_lift = top_cities["platform_rating_lift"].sum() * frac
                projected_rating = cur_avg + sim_rating_lift

                expected_bad_if_on_time = top_cities["late_orders"].sum() * on_time_bad_rate
                preventable_bad = max(
                    0.0,
                    (top_cities["bad_reviews_when_late"].sum() - expected_bad_if_on_time)
                    * frac,
                )

                s1, s2, s3, s4 = st.columns(4)
                s1.metric(
                    "Projected Avg Rating",
                    f"{projected_rating:.3f} / 5.00",
                    delta=f"+{sim_rating_lift:.3f}★",
                )
                s2.metric(
                    "Late Orders Eliminated",
                    f"{sim_late_fixed:,.0f}",
                    delta=f"{sim_delay_share:.1f}% of all delays",
                )
                s3.metric(
                    "Preventable 1–3★ Reviews Saved",
                    f"~{preventable_bad:,.0f}",
                )
                s4.metric(
                    "Target Cities",
                    f"Top {len(top_cities)} ({reduction_pct}% fix)",
                )

                chart_df = top_cities.sort_values(
                    ["late_orders", "total_orders", "city_state"],
                    ascending=[True, True, False],
                )
                cities_title = (
                    f"Top {len(top_cities)} Priority Cities Account for "
                    f"{top_cities['share_of_all_delays_pct'].sum():.1f}% of Filtered Delays"
                )
                fig_cities = px.bar(
                    chart_df,
                    x="late_orders",
                    y="city_state",
                    orientation="h",
                    color="late_rate_pct",
                    color_continuous_scale="Reds",
                    text=chart_df["late_rate_pct"].round(1).astype(str) + "% late",
                    hover_data={
                        "total_orders": ":,",
                        "late_orders": ":,",
                        "late_rate_pct": ":.2f",
                        "median_delivery_days": ":.1f",
                        "share_of_all_delays_pct": ":.2f",
                    },
                    title=cities_title,
                    labels={
                        "late_orders": "Late Orders",
                        "city_state": "City, State",
                        "late_rate_pct": "Late Rate (%)",
                        "total_orders": "Reviewed Orders",
                        "median_delivery_days": "Median Delivery (Days)",
                        "share_of_all_delays_pct": "Share of All Delays (%)",
                    },
                )
                fig_cities.update_traces(textposition="outside")
                max_late = float(top_cities["late_orders"].max())
                fig_cities.update_layout(
                    xaxis_range=[0, max(1.0, max_late * 1.24)]
                )
                st.plotly_chart(
                    fig_cities,
                    width="stretch",
                    alt=cities_title,
                )

                with st.expander("View Priority Cities Table"):
                    display_df = top_cities[
                        [
                            "city_state",
                            "total_orders",
                            "late_orders",
                            "late_rate_pct",
                            "median_delivery_days",
                            "avg_rating",
                            "share_of_all_delays_pct",
                            "platform_rating_lift",
                        ]
                    ].rename(
                        columns={
                            "city_state": "City, State",
                            "total_orders": "Reviewed Orders",
                            "late_orders": "Late Orders",
                            "late_rate_pct": "Late Rate (%)",
                            "median_delivery_days": "Median Delivery (Days)",
                            "avg_rating": "Avg Rating (★)",
                            "share_of_all_delays_pct": "Share of Delays (%)",
                            "platform_rating_lift": "Platform Rating Lift (★)",
                        }
                    )
                    st.dataframe(
                        display_df.round(3),
                        width="stretch",
                        hide_index=True,
                        alt="Top priority cities ranked by late orders, delay share, and rating lift",
                    )

                st.caption(
                    "Simulator assumptions: Upper-bound observational counterfactual assuming "
                    "eliminated late orders in target cities recover to the filtered on-time "
                    f"rating baseline ({on_time_avg:.2f}★). Does not isolate non-delivery factors "
                    "(such as product quality or seller defects)."
                )


if __name__ == "__main__":
    main()
