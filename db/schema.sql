--
-- PostgreSQL database dump
--

\restrict yGtx4JBjyK3KKJgxPxZGtByMgFrAbxQzxTQDycKEqTTZBKzUakrtFza5obBdkvU

-- Dumped from database version 15.19 (Homebrew)
-- Dumped by pg_dump version 15.19 (Homebrew)

SET statement_timeout = 0;
SET lock_timeout = 0;
SET idle_in_transaction_session_timeout = 0;
SET client_encoding = 'UTF8';
SET standard_conforming_strings = on;
SELECT pg_catalog.set_config('search_path', '', false);
SET check_function_bodies = false;
SET xmloption = content;
SET client_min_messages = warning;
SET row_security = off;

--
-- Name: touch_updated_at(); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.touch_updated_at() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
BEGIN
    NEW.updated_at = now();
    RETURN NEW;
END;
$$;


SET default_tablespace = '';

SET default_table_access_method = heap;

--
-- Name: annual_financials; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.annual_financials (
    security_id bigint NOT NULL,
    fiscal_year_end date NOT NULL,
    revenue_cr numeric(16,2),
    ebit_cr numeric(16,2),
    net_income_cr numeric(16,2),
    total_equity_cr numeric(16,2),
    total_assets_cr numeric(16,2),
    current_liabilities_cr numeric(16,2),
    operating_cf_cr numeric(16,2),
    capex_cr numeric(16,2),
    fcf_cr numeric(16,2),
    roe numeric(8,4),
    roce numeric(8,4),
    raw_payload_id bigint,
    fetched_at timestamp with time zone DEFAULT now() NOT NULL,
    total_debt_cr numeric(16,2),
    CONSTRAINT annual_financials_roce_check CHECK (((roce >= ('-50'::integer)::numeric) AND (roce <= (50)::numeric))),
    CONSTRAINT annual_financials_roe_check CHECK (((roe >= ('-50'::integer)::numeric) AND (roe <= (50)::numeric)))
);


--
-- Name: annual_history_screener; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.annual_history_screener (
    security_id bigint NOT NULL,
    fiscal_year_end date NOT NULL,
    sales_cr numeric(16,2),
    net_profit_cr numeric(16,2),
    equity_capital_cr numeric(16,2),
    reserves_cr numeric(16,2),
    eps numeric(12,2),
    face_value numeric(10,2),
    source_as_of date NOT NULL,
    operating_profit_cr numeric(16,2),
    opm_pct numeric(10,2),
    interest_cr numeric(16,2),
    depreciation_cr numeric(16,2),
    pbt_cr numeric(16,2),
    borrowings_cr numeric(16,2),
    total_assets_cr numeric(16,2),
    cfo_cr numeric(16,2),
    fcf_cr numeric(16,2),
    roce_pct numeric(10,2),
    debtor_days numeric(10,2),
    ccc_days numeric(10,2)
);


--
-- Name: backtest_prices_extra; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.backtest_prices_extra (
    symbol text NOT NULL,
    trade_date date NOT NULL,
    close numeric(14,4) NOT NULL,
    volume bigint
);


--
-- Name: business_tests; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.business_tests (
    security_id bigint NOT NULL,
    as_of_date date NOT NULL,
    years_of_history integer,
    growth_3y boolean,
    margins_steady boolean,
    cash_and_debt_ok boolean,
    pressure_temporary boolean,
    rule_id text NOT NULL,
    computed_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: company_documents; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.company_documents (
    security_id bigint NOT NULL,
    doc_type text NOT NULL,
    title text NOT NULL,
    doc_year integer,
    url text NOT NULL,
    source text,
    source_as_of date NOT NULL
);


--
-- Name: company_events; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.company_events (
    security_id bigint NOT NULL,
    event_time timestamp with time zone NOT NULL,
    title text NOT NULL,
    detail text,
    link text,
    source_as_of date NOT NULL
);


--
-- Name: company_peer_summary; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.company_peer_summary (
    security_id bigint NOT NULL,
    peer_count integer,
    peer_median_pe numeric(10,2),
    pe numeric(10,2),
    pe_vs_peer_median_pct numeric(10,2),
    pe_rank integer,
    roe_pct numeric(10,2),
    roe_rank integer,
    mcap_cr numeric(16,2),
    mcap_rank integer,
    group_size integer,
    refreshed_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: company_peers; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.company_peers (
    security_id bigint NOT NULL,
    peer_rank integer NOT NULL,
    peer_name text NOT NULL,
    peer_screener_id text,
    cmp numeric(14,2),
    mcap_cr numeric(16,2),
    ind_pe numeric(10,2),
    pe numeric(10,2),
    roe_pct numeric(10,2),
    peg numeric(10,2),
    profit_growth_pct numeric(10,2),
    eps_12m numeric(12,2),
    eps_var_3y_pct numeric(10,2),
    profit_var_3y_pct numeric(10,2),
    source_as_of date NOT NULL
);


--
-- Name: company_profile; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.company_profile (
    security_id bigint NOT NULL,
    about_text text,
    about_as_of date,
    business_segment text,
    segment_method text,
    updated_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: conviction_runs; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.conviction_runs (
    id bigint NOT NULL,
    security_id bigint NOT NULL,
    run_at timestamp with time zone DEFAULT now() NOT NULL,
    model text NOT NULL,
    prompt_version text NOT NULL,
    quality_score_id bigint,
    status text NOT NULL,
    raw_conviction numeric(5,2),
    final_conviction numeric(5,2),
    cap_applied boolean DEFAULT false NOT NULL,
    cap_reason text,
    verdict text,
    trend text,
    reasoning text,
    error text,
    latency_ms integer,
    CONSTRAINT conviction_runs_check CHECK (((status = 'success'::text) = (final_conviction IS NOT NULL))),
    CONSTRAINT conviction_runs_check1 CHECK (((NOT cap_applied) OR ((cap_reason IS NOT NULL) AND (final_conviction < raw_conviction)))),
    CONSTRAINT conviction_runs_check2 CHECK (((status = 'success'::text) OR (error IS NOT NULL))),
    CONSTRAINT conviction_runs_final_conviction_check CHECK (((final_conviction >= (0)::numeric) AND (final_conviction <= (100)::numeric))),
    CONSTRAINT conviction_runs_latency_ms_check CHECK ((latency_ms >= 0)),
    CONSTRAINT conviction_runs_raw_conviction_check CHECK (((raw_conviction >= (0)::numeric) AND (raw_conviction <= (100)::numeric))),
    CONSTRAINT conviction_runs_status_check CHECK ((status = ANY (ARRAY['success'::text, 'timeout'::text, 'api_error'::text, 'parse_error'::text, 'error'::text]))),
    CONSTRAINT conviction_runs_trend_check CHECK ((trend = ANY (ARRAY['uptrend'::text, 'downtrend'::text, 'sideways'::text]))),
    CONSTRAINT conviction_runs_verdict_check CHECK ((verdict = ANY (ARRAY['BUY'::text, 'HOLD'::text, 'SELL'::text])))
);


--
-- Name: conviction_latest; Type: VIEW; Schema: public; Owner: -
--

CREATE VIEW public.conviction_latest AS
 SELECT DISTINCT ON (conviction_runs.security_id) conviction_runs.id,
    conviction_runs.security_id,
    conviction_runs.run_at,
    conviction_runs.model,
    conviction_runs.prompt_version,
    conviction_runs.quality_score_id,
    conviction_runs.status,
    conviction_runs.raw_conviction,
    conviction_runs.final_conviction,
    conviction_runs.cap_applied,
    conviction_runs.cap_reason,
    conviction_runs.verdict,
    conviction_runs.trend,
    conviction_runs.reasoning,
    conviction_runs.error,
    conviction_runs.latency_ms
   FROM public.conviction_runs
  WHERE (conviction_runs.status = 'success'::text)
  ORDER BY conviction_runs.security_id, conviction_runs.run_at DESC;


--
-- Name: conviction_runs_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.conviction_runs ALTER COLUMN id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.conviction_runs_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: data_quality_checks; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.data_quality_checks (
    id bigint NOT NULL,
    checked_at timestamp with time zone DEFAULT now() NOT NULL,
    check_name text NOT NULL,
    entity_type text NOT NULL,
    security_id bigint,
    status text NOT NULL,
    detail jsonb DEFAULT '{}'::jsonb NOT NULL,
    CONSTRAINT data_quality_checks_status_check CHECK ((status = ANY (ARRAY['pass'::text, 'warn'::text, 'fail'::text])))
);


--
-- Name: data_quality_checks_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.data_quality_checks ALTER COLUMN id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.data_quality_checks_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: data_quarantine; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.data_quarantine (
    id bigint NOT NULL,
    symbol text NOT NULL,
    security_id bigint,
    source text NOT NULL,
    reason text NOT NULL,
    payload jsonb,
    quarantined_at timestamp with time zone DEFAULT now() NOT NULL,
    reviewed boolean DEFAULT false NOT NULL,
    reviewed_at timestamp with time zone
);


--
-- Name: data_quarantine_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.data_quarantine_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: data_quarantine_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.data_quarantine_id_seq OWNED BY public.data_quarantine.id;


--
-- Name: earnings_data; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.earnings_data (
    security_id bigint NOT NULL,
    quarter_end date NOT NULL,
    revenue numeric(18,2),
    profit numeric(18,2),
    earnings_per_share numeric(14,4),
    margin numeric(10,4),
    source text,
    fetched_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: event_summaries; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.event_summaries (
    security_id bigint NOT NULL,
    event_time timestamp with time zone NOT NULL,
    title text NOT NULL,
    summary text,
    llm_category text,
    direction text,
    model text NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: filing_facts; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.filing_facts (
    id bigint NOT NULL,
    symbol text NOT NULL,
    filing text NOT NULL,
    fact_type text NOT NULL,
    value text,
    period text,
    quote text,
    char_offset integer,
    verified boolean NOT NULL,
    reason text,
    model text NOT NULL,
    extracted_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: filing_facts_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.filing_facts_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: filing_facts_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.filing_facts_id_seq OWNED BY public.filing_facts.id;


--
-- Name: filing_texts; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.filing_texts (
    id bigint NOT NULL,
    symbol text NOT NULL,
    filing text NOT NULL,
    entity text,
    doc_type text,
    source_url text,
    pdf_path text,
    text text NOT NULL,
    text_sha256 text NOT NULL,
    loaded_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: filing_texts_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.filing_texts_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: filing_texts_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.filing_texts_id_seq OWNED BY public.filing_texts.id;


--
-- Name: fundamental_snapshots; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.fundamental_snapshots (
    id bigint NOT NULL,
    security_id bigint NOT NULL,
    as_of_date date NOT NULL,
    market_cap_cr numeric(16,2),
    pe_ratio numeric(10,2),
    pb_ratio numeric(10,2),
    eps_inr numeric(12,4),
    revenue_cr numeric(16,2),
    operating_cf_cr numeric(16,2),
    fcf_cr numeric(16,2),
    total_debt_cr numeric(16,2),
    total_cash_cr numeric(16,2),
    roe numeric(8,4),
    roa numeric(8,4),
    operating_margin numeric(8,4),
    profit_margin numeric(8,4),
    revenue_growth numeric(8,4),
    earnings_growth numeric(8,4),
    debt_to_equity numeric(10,4),
    insider_holding_pct numeric(6,3),
    avg_volume bigint,
    built_at timestamp with time zone DEFAULT now() NOT NULL,
    roce numeric(8,4),
    CONSTRAINT final_earnings_growth_range CHECK (((earnings_growth >= ('-50'::integer)::numeric) AND (earnings_growth <= (50)::numeric))),
    CONSTRAINT final_operating_margin_range CHECK (((operating_margin >= ('-50'::integer)::numeric) AND (operating_margin <= (50)::numeric))),
    CONSTRAINT final_profit_margin_range CHECK (((profit_margin >= ('-50'::integer)::numeric) AND (profit_margin <= (50)::numeric))),
    CONSTRAINT final_revenue_growth_range CHECK (((revenue_growth >= ('-50'::integer)::numeric) AND (revenue_growth <= (50)::numeric))),
    CONSTRAINT final_roa_range CHECK (((roa >= ('-50'::integer)::numeric) AND (roa <= (50)::numeric))),
    CONSTRAINT final_roe_range CHECK (((roe >= ('-50'::integer)::numeric) AND (roe <= (50)::numeric))),
    CONSTRAINT fundamental_snapshots_avg_volume_check1 CHECK ((avg_volume >= 0)),
    CONSTRAINT fundamental_snapshots_debt_to_equity_check1 CHECK ((debt_to_equity >= (0)::numeric)),
    CONSTRAINT fundamental_snapshots_insider_holding_pct_check1 CHECK (((insider_holding_pct >= (0)::numeric) AND (insider_holding_pct <= (100)::numeric))),
    CONSTRAINT fundamental_snapshots_market_cap_cr_check1 CHECK ((market_cap_cr > (0)::numeric)),
    CONSTRAINT fundamental_snapshots_roce_check CHECK (((roce >= ('-5'::integer)::numeric) AND (roce <= (5)::numeric))),
    CONSTRAINT fundamental_snapshots_total_cash_cr_check1 CHECK ((total_cash_cr >= (0)::numeric)),
    CONSTRAINT fundamental_snapshots_total_debt_cr_check1 CHECK ((total_debt_cr >= (0)::numeric))
);


--
-- Name: fundamental_source_snapshots; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.fundamental_source_snapshots (
    id bigint NOT NULL,
    security_id bigint NOT NULL,
    as_of_date date NOT NULL,
    source text NOT NULL,
    raw_payload_id bigint,
    market_cap_cr numeric(16,2),
    pe_ratio numeric(10,2),
    pb_ratio numeric(10,2),
    eps_inr numeric(12,4),
    revenue_cr numeric(16,2),
    operating_cf_cr numeric(16,2),
    fcf_cr numeric(16,2),
    total_debt_cr numeric(16,2),
    total_cash_cr numeric(16,2),
    roe numeric(8,4),
    roa numeric(8,4),
    operating_margin numeric(8,4),
    profit_margin numeric(8,4),
    revenue_growth numeric(8,4),
    earnings_growth numeric(8,4),
    debt_to_equity numeric(10,4),
    insider_holding_pct numeric(6,3),
    avg_volume bigint,
    roce numeric(8,4),
    CONSTRAINT fundamental_snapshots_avg_volume_check CHECK ((avg_volume >= 0)),
    CONSTRAINT fundamental_snapshots_debt_to_equity_check CHECK ((debt_to_equity >= (0)::numeric)),
    CONSTRAINT fundamental_snapshots_insider_holding_pct_check CHECK (((insider_holding_pct >= (0)::numeric) AND (insider_holding_pct <= (100)::numeric))),
    CONSTRAINT fundamental_snapshots_market_cap_cr_check CHECK ((market_cap_cr > (0)::numeric)),
    CONSTRAINT fundamental_snapshots_total_cash_cr_check CHECK ((total_cash_cr >= (0)::numeric)),
    CONSTRAINT fundamental_snapshots_total_debt_cr_check CHECK ((total_debt_cr >= (0)::numeric)),
    CONSTRAINT fundamental_source_earnings_growth_range CHECK (((earnings_growth >= ('-50'::integer)::numeric) AND (earnings_growth <= (50)::numeric))),
    CONSTRAINT fundamental_source_operating_margin_range CHECK (((operating_margin >= ('-50'::integer)::numeric) AND (operating_margin <= (50)::numeric))),
    CONSTRAINT fundamental_source_profit_margin_range CHECK (((profit_margin >= ('-50'::integer)::numeric) AND (profit_margin <= (50)::numeric))),
    CONSTRAINT fundamental_source_revenue_growth_range CHECK (((revenue_growth >= ('-50'::integer)::numeric) AND (revenue_growth <= (50)::numeric))),
    CONSTRAINT fundamental_source_roa_range CHECK (((roa >= ('-50'::integer)::numeric) AND (roa <= (50)::numeric))),
    CONSTRAINT fundamental_source_roe_range CHECK (((roe >= ('-50'::integer)::numeric) AND (roe <= (50)::numeric))),
    CONSTRAINT fundamental_source_snapshots_roce_check CHECK (((roce >= ('-5'::integer)::numeric) AND (roce <= (5)::numeric)))
);


--
-- Name: fundamental_snapshots_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.fundamental_source_snapshots ALTER COLUMN id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.fundamental_snapshots_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: fundamental_snapshots_id_seq1; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.fundamental_snapshots ALTER COLUMN id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.fundamental_snapshots_id_seq1
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: gsec_yields; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.gsec_yields (
    tenor_years integer NOT NULL,
    yield_date date NOT NULL,
    yield_pct numeric(8,4) NOT NULL,
    source text NOT NULL,
    loaded_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT gsec_yields_yield_pct_check CHECK ((yield_pct > (0)::numeric))
);


--
-- Name: hpe_screen_daily; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.hpe_screen_daily (
    as_of_date date NOT NULL,
    rule_id text DEFAULT 'hpe_v1'::text NOT NULL,
    security_id bigint NOT NULL,
    rank integer NOT NULL,
    current_pe numeric,
    hist_median_pe numeric,
    peg_ratio numeric,
    opm_pct numeric,
    eps_cagr_3y_pct numeric,
    profit_growth_pct numeric,
    roce_latest_pct numeric,
    roce_3y_ago_pct numeric,
    pe_history jsonb NOT NULL,
    computed_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: indicators_daily; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.indicators_daily (
    security_id bigint NOT NULL,
    trade_date date NOT NULL,
    rsi numeric(8,4),
    macd_line numeric(14,4),
    macd_signal numeric(14,4),
    bb_upper numeric(14,4),
    bb_middle numeric(14,4),
    bb_lower numeric(14,4),
    sma20 numeric(14,4),
    sma50 numeric(14,4),
    ema12 numeric(14,4),
    CONSTRAINT indicators_daily_check CHECK (((bb_upper IS NULL) OR (bb_lower IS NULL) OR (bb_upper >= bb_lower))),
    CONSTRAINT indicators_daily_rsi_check CHECK (((rsi >= (0)::numeric) AND (rsi <= (100)::numeric)))
);


--
-- Name: ingest_runs; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ingest_runs (
    id bigint NOT NULL,
    source text NOT NULL,
    started_at timestamp with time zone DEFAULT now() NOT NULL,
    finished_at timestamp with time zone,
    status text DEFAULT 'running'::text NOT NULL,
    rows_received integer DEFAULT 0 NOT NULL,
    rows_accepted integer DEFAULT 0 NOT NULL,
    error text,
    CONSTRAINT ingest_runs_check CHECK ((rows_accepted <= rows_received)),
    CONSTRAINT ingest_runs_check1 CHECK (((finished_at IS NULL) OR (finished_at >= started_at))),
    CONSTRAINT ingest_runs_rows_accepted_check CHECK ((rows_accepted >= 0)),
    CONSTRAINT ingest_runs_rows_received_check CHECK ((rows_received >= 0)),
    CONSTRAINT ingest_runs_status_check CHECK ((status = ANY (ARRAY['running'::text, 'ok'::text, 'partial'::text, 'failed'::text])))
);


--
-- Name: ingest_runs_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.ingest_runs ALTER COLUMN id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.ingest_runs_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: manual_inputs; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.manual_inputs (
    id bigint NOT NULL,
    security_id bigint NOT NULL,
    field_name text NOT NULL,
    value numeric(18,4) NOT NULL,
    source text NOT NULL,
    as_of_text text,
    note text,
    entered_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT manual_inputs_field_name_check CHECK ((field_name = ANY (ARRAY['roe'::text, 'market_cap_cr'::text])))
);


--
-- Name: manual_inputs_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.manual_inputs ALTER COLUMN id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.manual_inputs_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: market_movers_snapshots; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.market_movers_snapshots (
    captured_at timestamp with time zone NOT NULL,
    list_type text NOT NULL,
    rank integer NOT NULL,
    sid text,
    ticker text,
    name text,
    sector text,
    price numeric,
    change_pct numeric,
    away_pct numeric,
    turnover numeric
);


--
-- Name: model_picks; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.model_picks (
    source text NOT NULL,
    pick_date date NOT NULL,
    rank integer NOT NULL,
    symbol text NOT NULL,
    conviction numeric(6,2),
    price_at_pick numeric(14,4),
    ret_3m numeric(10,4),
    ret_6m numeric(10,4),
    ret_12m numeric(10,4),
    bench_3m numeric(10,4),
    bench_6m numeric(10,4),
    bench_12m numeric(10,4)
);


--
-- Name: nuwama_legacy; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.nuwama_legacy (
    security_id bigint NOT NULL,
    added_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: ollama_conviction; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ollama_conviction (
    security_id bigint NOT NULL,
    conviction_score numeric(6,2) NOT NULL,
    previous_score numeric(6,2),
    quality_passed boolean NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    trend text,
    recommendation text,
    insight text,
    conviction_a numeric(6,2),
    conviction_b numeric(6,2),
    model_a text,
    model_b text,
    agreement_gap numeric(6,2),
    confident boolean
);


--
-- Name: ollama_model_compare; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ollama_model_compare (
    symbol text NOT NULL,
    model text NOT NULL,
    run_at timestamp with time zone DEFAULT now() NOT NULL,
    conviction numeric(6,2),
    trend text,
    verdict text,
    status text,
    live_conviction numeric(6,2)
);


--
-- Name: pledge_disclosures; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.pledge_disclosures (
    security_id bigint NOT NULL,
    as_of_date date NOT NULL,
    pledged_pct numeric(6,2),
    filing_url text NOT NULL,
    raw_payload_id bigint,
    fetched_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT pledge_disclosures_pledged_pct_check CHECK (((pledged_pct >= (0)::numeric) AND (pledged_pct <= (100)::numeric)))
);


--
-- Name: price_quotes; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.price_quotes (
    security_id bigint NOT NULL,
    quoted_at timestamp with time zone NOT NULL,
    price numeric(14,4) NOT NULL,
    day_change_pct numeric(8,4),
    volume bigint,
    source text NOT NULL,
    CONSTRAINT price_quotes_price_check CHECK ((price > (0)::numeric)),
    CONSTRAINT price_quotes_volume_check CHECK ((volume >= 0))
);


--
-- Name: price_ranges_52w; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.price_ranges_52w (
    security_id bigint NOT NULL,
    high_52w numeric(14,4) NOT NULL,
    low_52w numeric(14,4) NOT NULL,
    as_of date NOT NULL,
    source text NOT NULL,
    CONSTRAINT price_ranges_52w_check CHECK ((high_52w >= low_52w)),
    CONSTRAINT price_ranges_52w_high_52w_check CHECK ((high_52w > (0)::numeric)),
    CONSTRAINT price_ranges_52w_low_52w_check CHECK ((low_52w > (0)::numeric))
);


--
-- Name: prices_daily; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.prices_daily (
    security_id bigint NOT NULL,
    trade_date date NOT NULL,
    open_price numeric(14,4),
    high_price numeric(14,4),
    low_price numeric(14,4),
    close_price numeric(14,4) NOT NULL,
    volume bigint,
    source text NOT NULL,
    CONSTRAINT prices_daily_check CHECK (((high_price IS NULL) OR (low_price IS NULL) OR (high_price >= low_price))),
    CONSTRAINT prices_daily_close_price_check CHECK ((close_price > (0)::numeric)),
    CONSTRAINT prices_daily_high_price_check CHECK ((high_price > (0)::numeric)),
    CONSTRAINT prices_daily_low_price_check CHECK ((low_price > (0)::numeric)),
    CONSTRAINT prices_daily_open_price_check CHECK ((open_price > (0)::numeric)),
    CONSTRAINT prices_daily_volume_check CHECK ((volume >= 0))
);


--
-- Name: quality_score_snapshots; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.quality_score_snapshots (
    model_version text NOT NULL,
    as_of_date date NOT NULL,
    security_id bigint NOT NULL,
    status text NOT NULL,
    score numeric(6,2),
    components jsonb NOT NULL
);


--
-- Name: quality_scores; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.quality_scores (
    id bigint NOT NULL,
    security_id bigint NOT NULL,
    computed_at timestamp with time zone DEFAULT now() NOT NULL,
    model_version text NOT NULL,
    fundamental_snapshot_id bigint,
    status text NOT NULL,
    score numeric(5,2),
    components jsonb DEFAULT '{}'::jsonb NOT NULL,
    missing_inputs text[] DEFAULT '{}'::text[] NOT NULL,
    CONSTRAINT quality_scores_check CHECK (((status = 'scored'::text) = (score IS NOT NULL))),
    CONSTRAINT quality_scores_score_check CHECK (((score >= (0)::numeric) AND (score <= (100)::numeric))),
    CONSTRAINT quality_scores_status_check CHECK ((status = ANY (ARRAY['scored'::text, 'insufficient_data'::text, 'not_applicable'::text])))
);


--
-- Name: quality_scores_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.quality_scores ALTER COLUMN id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.quality_scores_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: raw_payloads; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.raw_payloads (
    id bigint NOT NULL,
    ingest_run_id bigint NOT NULL,
    security_id bigint,
    source text NOT NULL,
    fetched_at timestamp with time zone DEFAULT now() NOT NULL,
    payload jsonb NOT NULL,
    payload_sha256 character(64) NOT NULL,
    CONSTRAINT raw_payloads_payload_sha256_check CHECK ((payload_sha256 ~ '^[0-9a-f]{64}$'::text))
);


--
-- Name: raw_payloads_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.raw_payloads ALTER COLUMN id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.raw_payloads_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: schema_migrations; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.schema_migrations (
    version text NOT NULL,
    applied_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: screener_company_summary; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.screener_company_summary (
    security_id bigint NOT NULL,
    as_of_date date NOT NULL,
    profit_cagr_3y_pct numeric(10,2),
    sales_cagr_3y_pct numeric(10,2),
    roe_3y_pct numeric(10,2),
    raw_payload_id bigint,
    built_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: screener_fundamentals_yearly; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.screener_fundamentals_yearly (
    security_id bigint NOT NULL,
    fiscal_year_end date NOT NULL,
    free_cash_flow_cr numeric(16,2),
    roce_pct numeric(10,2),
    raw_payload_id bigint
);


--
-- Name: screener_metrics; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.screener_metrics (
    security_id bigint NOT NULL,
    as_of_date date NOT NULL,
    cmp_inr numeric(14,4),
    market_cap_cr numeric(16,2),
    industry_pe numeric(10,2),
    pe numeric(10,2),
    peg numeric(10,2),
    roe_pct numeric(8,2),
    roe_3y_pct numeric(8,2),
    roce_pct numeric(8,2),
    profit_growth_pct numeric(10,2),
    profit_var_3y_pct numeric(10,2),
    eps_12m_inr numeric(12,4),
    eps_var_3y_pct numeric(10,2),
    return_3y_pct numeric(10,2),
    promoter_holding_pct numeric(6,2),
    pledged_pct numeric(6,2),
    dma50_inr numeric(14,4),
    current_ratio numeric(10,2),
    opm_pct numeric(8,2),
    sheet_company_name text NOT NULL,
    raw_payload_id bigint,
    built_at timestamp with time zone DEFAULT now() NOT NULL,
    strict_rule_followed boolean,
    strict_rule_checked_at timestamp with time zone,
    strict_rule_detail jsonb DEFAULT '{}'::jsonb NOT NULL,
    source_tab text DEFAULT 'tab500'::text NOT NULL,
    CONSTRAINT screener_metrics_cmp_inr_check CHECK ((cmp_inr > (0)::numeric)),
    CONSTRAINT screener_metrics_market_cap_cr_check CHECK ((market_cap_cr > (0)::numeric)),
    CONSTRAINT screener_metrics_pledged_pct_check CHECK (((pledged_pct >= (0)::numeric) AND (pledged_pct <= (100)::numeric))),
    CONSTRAINT screener_metrics_promoter_holding_pct_check CHECK (((promoter_holding_pct >= (0)::numeric) AND (promoter_holding_pct <= (100)::numeric))),
    CONSTRAINT screener_metrics_source_tab_check CHECK ((source_tab = ANY (ARRAY['tab500'::text, 'tab130'::text])))
);


--
-- Name: screener_pages; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.screener_pages (
    security_id bigint NOT NULL,
    as_of_date date NOT NULL,
    url text NOT NULL,
    page_html text NOT NULL,
    fetched_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: screener_top_ratios; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.screener_top_ratios (
    security_id bigint NOT NULL,
    as_of_date date NOT NULL,
    market_cap_cr numeric(16,2),
    current_price numeric(14,4),
    stock_pe numeric(10,2),
    industry_pe numeric(10,2),
    book_value numeric(14,4),
    price_to_book numeric(10,2),
    roe_pct numeric(8,2),
    roce_pct numeric(8,2),
    roic_pct numeric(8,2),
    debt_cr numeric(16,2),
    promoter_pct numeric(6,2),
    url text NOT NULL,
    fetched_at timestamp with time zone DEFAULT now() NOT NULL,
    debt_to_equity numeric(10,4),
    eps_inr numeric(14,4),
    peg_ratio numeric(10,4)
);


--
-- Name: securities; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.securities (
    id bigint NOT NULL,
    symbol text NOT NULL,
    yahoo_ticker text,
    company_name text,
    sector text,
    industry text,
    segment text DEFAULT 'corporate'::text NOT NULL,
    is_active boolean DEFAULT true NOT NULL,
    validation_status text,
    validated_at timestamp with time zone,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    screener_id integer,
    CONSTRAINT securities_segment_check CHECK ((segment = ANY (ARRAY['corporate'::text, 'bank_nbfc'::text, 'other'::text]))),
    CONSTRAINT securities_symbol_check CHECK ((symbol = upper(symbol))),
    CONSTRAINT securities_validation_status_check CHECK ((validation_status = ANY (ARRAY['accepted'::text, 'quarantined'::text, 'pending'::text])))
);


--
-- Name: securities_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.securities ALTER COLUMN id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.securities_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: signal_forward_log; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.signal_forward_log (
    id bigint NOT NULL,
    rule_id text NOT NULL,
    rule_text text NOT NULL,
    as_of_date date NOT NULL,
    security_id integer NOT NULL,
    symbol text NOT NULL,
    call text NOT NULL,
    pb_ratio numeric(10,3),
    roe_pct numeric(10,3),
    rank_score numeric(10,3),
    price_at_call numeric(14,4) NOT NULL,
    ret_3m numeric(10,4),
    ret_6m numeric(10,4),
    ret_12m numeric(10,4),
    bench_3m numeric(10,4),
    bench_6m numeric(10,4),
    bench_12m numeric(10,4),
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    scored_at timestamp with time zone,
    CONSTRAINT signal_forward_log_call_check CHECK ((call = ANY (ARRAY['BUY'::text, 'HOLD'::text, 'SELL'::text])))
);


--
-- Name: signal_forward_log_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.signal_forward_log_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: signal_forward_log_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.signal_forward_log_id_seq OWNED BY public.signal_forward_log.id;


--
-- Name: stock_analysis; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.stock_analysis (
    security_id bigint NOT NULL,
    analyzed_at timestamp with time zone DEFAULT now() NOT NULL,
    cycle_id text,
    trend text,
    volatility numeric(8,4),
    insight text,
    model text,
    recommendation text,
    CONSTRAINT stock_analysis_recommendation_check CHECK ((recommendation = ANY (ARRAY['BUY'::text, 'HOLD'::text, 'SELL'::text]))),
    CONSTRAINT stock_analysis_trend_check CHECK ((trend = ANY (ARRAY['uptrend'::text, 'downtrend'::text, 'sideways'::text]))),
    CONSTRAINT stock_analysis_volatility_check CHECK ((volatility >= (0)::numeric))
);


--
-- Name: stock_final; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.stock_final (
    security_id bigint NOT NULL,
    symbol text NOT NULL,
    company_name text,
    sector text,
    industry text,
    segment text,
    yahoo_ticker text,
    price numeric(14,4),
    day_change_pct numeric(8,4),
    volume bigint,
    high_52w numeric(14,4),
    low_52w numeric(14,4),
    market_cap_cr numeric(16,2),
    pe_ratio numeric(10,2),
    pb_ratio numeric(10,2),
    eps_inr numeric(12,4),
    revenue_cr numeric(16,2),
    operating_cf_cr numeric(16,2),
    fcf_cr numeric(16,2),
    total_debt_cr numeric(16,2),
    total_cash_cr numeric(16,2),
    roe numeric(8,4),
    roa numeric(8,4),
    operating_margin numeric(8,4),
    profit_margin numeric(8,4),
    revenue_growth numeric(8,4),
    earnings_growth numeric(8,4),
    debt_to_equity numeric(10,4),
    insider_holding_pct numeric(6,3),
    avg_volume bigint,
    field_sources jsonb DEFAULT '{}'::jsonb NOT NULL,
    built_at timestamp with time zone DEFAULT now() NOT NULL,
    roce numeric(8,4),
    data_status text,
    missing_fields text[] DEFAULT '{}'::text[] NOT NULL,
    cap_tier text,
    CONSTRAINT stock_final_data_status_check CHECK ((data_status = ANY (ARRAY['complete'::text, 'incomplete'::text]))),
    CONSTRAINT stock_final_high_52w_check CHECK ((high_52w > (0)::numeric)),
    CONSTRAINT stock_final_low_52w_check CHECK ((low_52w > (0)::numeric)),
    CONSTRAINT stock_final_market_cap_cr_check CHECK ((market_cap_cr > (0)::numeric)),
    CONSTRAINT stock_final_price_check CHECK ((price > (0)::numeric)),
    CONSTRAINT stock_final_roce_check CHECK (((roce >= ('-5'::integer)::numeric) AND (roce <= (5)::numeric))),
    CONSTRAINT stock_final_volume_check CHECK ((volume >= 0))
);


--
-- Name: stock_ratings; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.stock_ratings (
    security_id bigint NOT NULL,
    as_of_date date NOT NULL,
    quality_score numeric,
    rating text,
    rule_id text NOT NULL,
    reason text,
    rated_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: stock_themes; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.stock_themes (
    security_id bigint NOT NULL,
    theme text NOT NULL,
    needs_review boolean DEFAULT false NOT NULL
);


--
-- Name: strict_rule_all; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.strict_rule_all (
    security_id bigint NOT NULL,
    checked_at timestamp with time zone DEFAULT now() NOT NULL,
    strict_rule boolean,
    failed_criteria text[] DEFAULT '{}'::text[] NOT NULL,
    unknown_criteria text[] DEFAULT '{}'::text[] NOT NULL,
    detail jsonb DEFAULT '{}'::jsonb NOT NULL
);


--
-- Name: top15_daily; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.top15_daily (
    snapshot_date date NOT NULL,
    rank integer NOT NULL,
    symbol text NOT NULL,
    conviction_score numeric(6,2),
    quality_score numeric(6,2),
    ollama_conviction numeric(6,2),
    price numeric(14,4),
    captured_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: trendlyne_snapshots; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.trendlyne_snapshots (
    id bigint NOT NULL,
    symbol text NOT NULL,
    trendlyne_id integer NOT NULL,
    page_url text NOT NULL,
    snapshot_date date NOT NULL,
    captured_at timestamp with time zone DEFAULT now() NOT NULL,
    page_symbol text,
    page_price numeric(14,2),
    page_price_as_of text,
    market_cap_cr numeric(14,2),
    roe_pct numeric(10,2),
    pb_ratio numeric(10,2),
    pe_ttm numeric(10,2),
    promoter_pct numeric(6,2),
    fii_pct numeric(6,2),
    dii_pct numeric(6,2),
    eps_estimate numeric(12,2),
    analyst_target numeric(14,2),
    analyst_count integer,
    buy_vote_pct numeric(6,2),
    technical_score numeric(6,2),
    raw_fields jsonb DEFAULT '{}'::jsonb NOT NULL
);


--
-- Name: trendlyne_snapshots_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.trendlyne_snapshots_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: trendlyne_snapshots_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.trendlyne_snapshots_id_seq OWNED BY public.trendlyne_snapshots.id;


--
-- Name: universe_lists; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.universe_lists (
    list_code text NOT NULL,
    description text NOT NULL
);


--
-- Name: upcoming_events; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.upcoming_events (
    security_id bigint NOT NULL,
    event_type text NOT NULL,
    event_date date NOT NULL,
    source_title text,
    source_time timestamp with time zone,
    link text,
    amount_text text,
    CONSTRAINT upcoming_events_event_type_check CHECK ((event_type = ANY (ARRAY['results'::text, 'dividend_record'::text])))
);


--
-- Name: us_fundamentals; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.us_fundamentals (
    ticker text NOT NULL,
    as_of_date date NOT NULL,
    company text,
    sector text,
    exchange text,
    price numeric,
    market_cap_usd numeric,
    pe_ttm numeric,
    eps_ttm numeric,
    dividend_yield_pct numeric,
    source text NOT NULL,
    fetched_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: us_pages_raw; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.us_pages_raw (
    ticker text NOT NULL,
    as_of_date date NOT NULL,
    source text NOT NULL,
    url text,
    page_html text,
    fetched_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: v_latest_quote; Type: VIEW; Schema: public; Owner: -
--

CREATE VIEW public.v_latest_quote AS
 SELECT DISTINCT ON (price_quotes.security_id) price_quotes.security_id,
    price_quotes.quoted_at,
    price_quotes.price,
    price_quotes.day_change_pct,
    price_quotes.source,
    price_quotes.volume
   FROM public.price_quotes
  ORDER BY price_quotes.security_id, price_quotes.quoted_at DESC;


--
-- Name: v_52w_analysis; Type: VIEW; Schema: public; Owner: -
--

CREATE VIEW public.v_52w_analysis AS
 SELECT r.security_id,
    s.symbol,
    s.company_name,
    q.price AS current_price,
    r.high_52w,
    r.low_52w,
    round((((r.high_52w - q.price) / r.high_52w) * (100)::numeric), 2) AS pct_below_52w,
    round((((q.price - r.low_52w) / r.low_52w) * (100)::numeric), 2) AS pct_from_low
   FROM ((public.price_ranges_52w r
     JOIN public.securities s ON ((s.id = r.security_id)))
     JOIN public.v_latest_quote q ON ((q.security_id = r.security_id)));


--
-- Name: v_business_review; Type: VIEW; Schema: public; Owner: -
--

CREATE VIEW public.v_business_review AS
 WITH b AS (
         SELECT DISTINCT ON (business_tests.security_id) business_tests.security_id,
            business_tests.as_of_date,
            business_tests.years_of_history,
            business_tests.growth_3y,
            business_tests.margins_steady,
            business_tests.cash_and_debt_ok,
            business_tests.pressure_temporary,
            business_tests.rule_id,
            business_tests.computed_at
           FROM public.business_tests
          ORDER BY business_tests.security_id, business_tests.as_of_date DESC, business_tests.computed_at DESC
        )
 SELECT s.id AS security_id,
    s.symbol,
    b.years_of_history,
    b.growth_3y,
    b.margins_steady,
    b.cash_and_debt_ok,
    ((b.growth_3y = false) AND (b.margins_steady = false) AND (b.cash_and_debt_ok = false)) AS fails_all_business_tests
   FROM (public.securities s
     JOIN b ON ((b.security_id = s.id)))
  WHERE COALESCE(s.is_active, true);


--
-- Name: v_screen_primary; Type: VIEW; Schema: public; Owner: -
--

CREATE VIEW public.v_screen_primary AS
 SELECT screener_metrics.security_id,
    screener_metrics.as_of_date,
    screener_metrics.cmp_inr,
    screener_metrics.market_cap_cr,
    screener_metrics.industry_pe,
    screener_metrics.pe,
    screener_metrics.peg,
    screener_metrics.roe_pct,
    screener_metrics.roe_3y_pct,
    screener_metrics.roce_pct,
    screener_metrics.profit_growth_pct,
    screener_metrics.profit_var_3y_pct,
    screener_metrics.eps_12m_inr,
    screener_metrics.eps_var_3y_pct,
    screener_metrics.return_3y_pct,
    screener_metrics.promoter_holding_pct,
    screener_metrics.pledged_pct,
    screener_metrics.dma50_inr,
    screener_metrics.current_ratio,
    screener_metrics.opm_pct,
    screener_metrics.sheet_company_name,
    screener_metrics.raw_payload_id,
    screener_metrics.built_at,
    screener_metrics.strict_rule_followed,
    screener_metrics.strict_rule_checked_at,
    screener_metrics.strict_rule_detail,
    screener_metrics.source_tab
   FROM public.screener_metrics
  WHERE (screener_metrics.source_tab = 'tab130'::text);


--
-- Name: data_quarantine id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.data_quarantine ALTER COLUMN id SET DEFAULT nextval('public.data_quarantine_id_seq'::regclass);


--
-- Name: filing_facts id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.filing_facts ALTER COLUMN id SET DEFAULT nextval('public.filing_facts_id_seq'::regclass);


--
-- Name: filing_texts id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.filing_texts ALTER COLUMN id SET DEFAULT nextval('public.filing_texts_id_seq'::regclass);


--
-- Name: signal_forward_log id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.signal_forward_log ALTER COLUMN id SET DEFAULT nextval('public.signal_forward_log_id_seq'::regclass);


--
-- Name: trendlyne_snapshots id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.trendlyne_snapshots ALTER COLUMN id SET DEFAULT nextval('public.trendlyne_snapshots_id_seq'::regclass);


--
-- Name: annual_financials annual_financials_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.annual_financials
    ADD CONSTRAINT annual_financials_pkey PRIMARY KEY (security_id, fiscal_year_end);


--
-- Name: annual_history_screener annual_history_screener_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.annual_history_screener
    ADD CONSTRAINT annual_history_screener_pkey PRIMARY KEY (security_id, fiscal_year_end);


--
-- Name: backtest_prices_extra backtest_prices_extra_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.backtest_prices_extra
    ADD CONSTRAINT backtest_prices_extra_pkey PRIMARY KEY (symbol, trade_date);


--
-- Name: business_tests business_tests_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.business_tests
    ADD CONSTRAINT business_tests_pkey PRIMARY KEY (security_id, as_of_date);


--
-- Name: company_documents company_documents_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.company_documents
    ADD CONSTRAINT company_documents_pkey PRIMARY KEY (security_id, url);


--
-- Name: company_events company_events_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.company_events
    ADD CONSTRAINT company_events_pkey PRIMARY KEY (security_id, event_time, title);


--
-- Name: company_peer_summary company_peer_summary_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.company_peer_summary
    ADD CONSTRAINT company_peer_summary_pkey PRIMARY KEY (security_id);


--
-- Name: company_peers company_peers_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.company_peers
    ADD CONSTRAINT company_peers_pkey PRIMARY KEY (security_id, peer_rank);


--
-- Name: company_profile company_profile_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.company_profile
    ADD CONSTRAINT company_profile_pkey PRIMARY KEY (security_id);


--
-- Name: conviction_runs conviction_runs_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.conviction_runs
    ADD CONSTRAINT conviction_runs_pkey PRIMARY KEY (id);


--
-- Name: data_quality_checks data_quality_checks_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.data_quality_checks
    ADD CONSTRAINT data_quality_checks_pkey PRIMARY KEY (id);


--
-- Name: data_quarantine data_quarantine_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.data_quarantine
    ADD CONSTRAINT data_quarantine_pkey PRIMARY KEY (id);


--
-- Name: earnings_data earnings_data_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.earnings_data
    ADD CONSTRAINT earnings_data_pkey PRIMARY KEY (security_id, quarter_end);


--
-- Name: event_summaries event_summaries_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.event_summaries
    ADD CONSTRAINT event_summaries_pkey PRIMARY KEY (security_id, event_time, title);


--
-- Name: filing_facts filing_facts_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.filing_facts
    ADD CONSTRAINT filing_facts_pkey PRIMARY KEY (id);


--
-- Name: filing_texts filing_texts_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.filing_texts
    ADD CONSTRAINT filing_texts_pkey PRIMARY KEY (id);


--
-- Name: filing_texts filing_texts_symbol_filing_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.filing_texts
    ADD CONSTRAINT filing_texts_symbol_filing_key UNIQUE (symbol, filing);


--
-- Name: fundamental_source_snapshots fundamental_snapshots_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.fundamental_source_snapshots
    ADD CONSTRAINT fundamental_snapshots_pkey PRIMARY KEY (id);


--
-- Name: fundamental_snapshots fundamental_snapshots_pkey1; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.fundamental_snapshots
    ADD CONSTRAINT fundamental_snapshots_pkey1 PRIMARY KEY (id);


--
-- Name: fundamental_source_snapshots fundamental_snapshots_security_id_as_of_date_source_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.fundamental_source_snapshots
    ADD CONSTRAINT fundamental_snapshots_security_id_as_of_date_source_key UNIQUE (security_id, as_of_date, source);


--
-- Name: fundamental_snapshots fundamental_snapshots_security_id_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.fundamental_snapshots
    ADD CONSTRAINT fundamental_snapshots_security_id_key UNIQUE (security_id);


--
-- Name: gsec_yields gsec_yields_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.gsec_yields
    ADD CONSTRAINT gsec_yields_pkey PRIMARY KEY (tenor_years, yield_date);


--
-- Name: hpe_screen_daily hpe_screen_daily_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.hpe_screen_daily
    ADD CONSTRAINT hpe_screen_daily_pkey PRIMARY KEY (as_of_date, rule_id, security_id);


--
-- Name: indicators_daily indicators_daily_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.indicators_daily
    ADD CONSTRAINT indicators_daily_pkey PRIMARY KEY (security_id, trade_date);


--
-- Name: ingest_runs ingest_runs_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ingest_runs
    ADD CONSTRAINT ingest_runs_pkey PRIMARY KEY (id);


--
-- Name: manual_inputs manual_inputs_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.manual_inputs
    ADD CONSTRAINT manual_inputs_pkey PRIMARY KEY (id);


--
-- Name: manual_inputs manual_inputs_security_id_field_name_source_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.manual_inputs
    ADD CONSTRAINT manual_inputs_security_id_field_name_source_key UNIQUE (security_id, field_name, source);


--
-- Name: market_movers_snapshots market_movers_snapshots_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.market_movers_snapshots
    ADD CONSTRAINT market_movers_snapshots_pkey PRIMARY KEY (captured_at, list_type, rank);


--
-- Name: model_picks model_picks_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.model_picks
    ADD CONSTRAINT model_picks_pkey PRIMARY KEY (source, pick_date, rank);


--
-- Name: nuwama_legacy nuwama_legacy_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.nuwama_legacy
    ADD CONSTRAINT nuwama_legacy_pkey PRIMARY KEY (security_id);


--
-- Name: ollama_conviction ollama_conviction_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ollama_conviction
    ADD CONSTRAINT ollama_conviction_pkey PRIMARY KEY (security_id);


--
-- Name: ollama_model_compare ollama_model_compare_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ollama_model_compare
    ADD CONSTRAINT ollama_model_compare_pkey PRIMARY KEY (symbol, model, run_at);


--
-- Name: pledge_disclosures pledge_disclosures_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.pledge_disclosures
    ADD CONSTRAINT pledge_disclosures_pkey PRIMARY KEY (security_id, as_of_date);


--
-- Name: price_quotes price_quotes_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_quotes
    ADD CONSTRAINT price_quotes_pkey PRIMARY KEY (security_id, quoted_at);


--
-- Name: price_ranges_52w price_ranges_52w_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_ranges_52w
    ADD CONSTRAINT price_ranges_52w_pkey PRIMARY KEY (security_id);


--
-- Name: prices_daily prices_daily_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.prices_daily
    ADD CONSTRAINT prices_daily_pkey PRIMARY KEY (security_id, trade_date);


--
-- Name: quality_score_snapshots quality_score_snapshots_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.quality_score_snapshots
    ADD CONSTRAINT quality_score_snapshots_pkey PRIMARY KEY (model_version, as_of_date, security_id);


--
-- Name: quality_scores quality_scores_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.quality_scores
    ADD CONSTRAINT quality_scores_pkey PRIMARY KEY (id);


--
-- Name: raw_payloads raw_payloads_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.raw_payloads
    ADD CONSTRAINT raw_payloads_pkey PRIMARY KEY (id);


--
-- Name: schema_migrations schema_migrations_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.schema_migrations
    ADD CONSTRAINT schema_migrations_pkey PRIMARY KEY (version);


--
-- Name: screener_company_summary screener_company_summary_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.screener_company_summary
    ADD CONSTRAINT screener_company_summary_pkey PRIMARY KEY (security_id, as_of_date);


--
-- Name: screener_fundamentals_yearly screener_fundamentals_yearly_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.screener_fundamentals_yearly
    ADD CONSTRAINT screener_fundamentals_yearly_pkey PRIMARY KEY (security_id, fiscal_year_end);


--
-- Name: screener_metrics screener_metrics_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.screener_metrics
    ADD CONSTRAINT screener_metrics_pkey PRIMARY KEY (security_id, as_of_date, source_tab);


--
-- Name: screener_pages screener_pages_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.screener_pages
    ADD CONSTRAINT screener_pages_pkey PRIMARY KEY (security_id, as_of_date);


--
-- Name: screener_top_ratios screener_top_ratios_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.screener_top_ratios
    ADD CONSTRAINT screener_top_ratios_pkey PRIMARY KEY (security_id, as_of_date);


--
-- Name: securities securities_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.securities
    ADD CONSTRAINT securities_pkey PRIMARY KEY (id);


--
-- Name: securities securities_symbol_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.securities
    ADD CONSTRAINT securities_symbol_key UNIQUE (symbol);


--
-- Name: securities securities_yahoo_ticker_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.securities
    ADD CONSTRAINT securities_yahoo_ticker_key UNIQUE (yahoo_ticker);


--
-- Name: signal_forward_log signal_forward_log_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.signal_forward_log
    ADD CONSTRAINT signal_forward_log_pkey PRIMARY KEY (id);


--
-- Name: signal_forward_log signal_forward_log_rule_id_as_of_date_security_id_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.signal_forward_log
    ADD CONSTRAINT signal_forward_log_rule_id_as_of_date_security_id_key UNIQUE (rule_id, as_of_date, security_id);


--
-- Name: stock_analysis stock_analysis_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.stock_analysis
    ADD CONSTRAINT stock_analysis_pkey PRIMARY KEY (security_id, analyzed_at);


--
-- Name: stock_final stock_final_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.stock_final
    ADD CONSTRAINT stock_final_pkey PRIMARY KEY (security_id);


--
-- Name: stock_ratings stock_ratings_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.stock_ratings
    ADD CONSTRAINT stock_ratings_pkey PRIMARY KEY (security_id, as_of_date);


--
-- Name: stock_themes stock_themes_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.stock_themes
    ADD CONSTRAINT stock_themes_pkey PRIMARY KEY (security_id, theme);


--
-- Name: strict_rule_all strict_rule_all_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.strict_rule_all
    ADD CONSTRAINT strict_rule_all_pkey PRIMARY KEY (security_id);


--
-- Name: top15_daily top15_daily_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.top15_daily
    ADD CONSTRAINT top15_daily_pkey PRIMARY KEY (snapshot_date, rank);


--
-- Name: trendlyne_snapshots trendlyne_snapshots_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.trendlyne_snapshots
    ADD CONSTRAINT trendlyne_snapshots_pkey PRIMARY KEY (id);


--
-- Name: trendlyne_snapshots trendlyne_snapshots_symbol_snapshot_date_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.trendlyne_snapshots
    ADD CONSTRAINT trendlyne_snapshots_symbol_snapshot_date_key UNIQUE (symbol, snapshot_date);


--
-- Name: universe_lists universe_lists_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.universe_lists
    ADD CONSTRAINT universe_lists_pkey PRIMARY KEY (list_code);


--
-- Name: upcoming_events upcoming_events_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.upcoming_events
    ADD CONSTRAINT upcoming_events_pkey PRIMARY KEY (security_id, event_type, event_date);


--
-- Name: us_fundamentals us_fundamentals_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.us_fundamentals
    ADD CONSTRAINT us_fundamentals_pkey PRIMARY KEY (ticker, as_of_date);


--
-- Name: us_pages_raw us_pages_raw_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.us_pages_raw
    ADD CONSTRAINT us_pages_raw_pkey PRIMARY KEY (ticker, as_of_date, source);


--
-- Name: annual_financials_security; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX annual_financials_security ON public.annual_financials USING btree (security_id, fiscal_year_end DESC);


--
-- Name: conviction_runs_latest; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX conviction_runs_latest ON public.conviction_runs USING btree (security_id, run_at DESC);


--
-- Name: data_quality_checks_latest; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX data_quality_checks_latest ON public.data_quality_checks USING btree (check_name, checked_at DESC);


--
-- Name: filing_facts_symbol_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX filing_facts_symbol_idx ON public.filing_facts USING btree (symbol, fact_type);


--
-- Name: fundamental_source_snapshots_latest; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX fundamental_source_snapshots_latest ON public.fundamental_source_snapshots USING btree (security_id, as_of_date DESC);


--
-- Name: idx_annual_financials_raw_payload_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_annual_financials_raw_payload_id ON public.annual_financials USING btree (raw_payload_id);


--
-- Name: idx_company_events_time; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_company_events_time ON public.company_events USING btree (event_time DESC);


--
-- Name: idx_conviction_runs_quality_score_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_conviction_runs_quality_score_id ON public.conviction_runs USING btree (quality_score_id);


--
-- Name: idx_data_quality_checks_security_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_data_quality_checks_security_id ON public.data_quality_checks USING btree (security_id);


--
-- Name: idx_data_quarantine_open; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_data_quarantine_open ON public.data_quarantine USING btree (reviewed, quarantined_at DESC);


--
-- Name: idx_data_quarantine_security; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_data_quarantine_security ON public.data_quarantine USING btree (security_id);


--
-- Name: idx_fundamental_source_snapshots_raw_payload_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_fundamental_source_snapshots_raw_payload_id ON public.fundamental_source_snapshots USING btree (raw_payload_id);


--
-- Name: idx_hpe_screen_rank; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_hpe_screen_rank ON public.hpe_screen_daily USING btree (as_of_date, rule_id, rank);


--
-- Name: idx_pledge_disclosures_raw_payload_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_pledge_disclosures_raw_payload_id ON public.pledge_disclosures USING btree (raw_payload_id);


--
-- Name: idx_quality_scores_fundamental_snapshot_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_quality_scores_fundamental_snapshot_id ON public.quality_scores USING btree (fundamental_snapshot_id);


--
-- Name: idx_raw_payloads_ingest_run_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_raw_payloads_ingest_run_id ON public.raw_payloads USING btree (ingest_run_id);


--
-- Name: idx_screener_company_summary_raw_payload_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_screener_company_summary_raw_payload_id ON public.screener_company_summary USING btree (raw_payload_id);


--
-- Name: idx_screener_fundamentals_yearly_raw_payload_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_screener_fundamentals_yearly_raw_payload_id ON public.screener_fundamentals_yearly USING btree (raw_payload_id);


--
-- Name: idx_screener_metrics_raw_payload_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_screener_metrics_raw_payload_id ON public.screener_metrics USING btree (raw_payload_id);


--
-- Name: idx_signal_forward_log_rule_date; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_signal_forward_log_rule_date ON public.signal_forward_log USING btree (rule_id, as_of_date);


--
-- Name: idx_trendlyne_snapshots_symbol_date; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_trendlyne_snapshots_symbol_date ON public.trendlyne_snapshots USING btree (symbol, snapshot_date DESC);


--
-- Name: quality_scores_latest; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX quality_scores_latest ON public.quality_scores USING btree (security_id, computed_at DESC);


--
-- Name: raw_payloads_security_fetched; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX raw_payloads_security_fetched ON public.raw_payloads USING btree (security_id, source, fetched_at DESC);


--
-- Name: upcoming_events_date_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX upcoming_events_date_idx ON public.upcoming_events USING btree (event_date);


--
-- Name: securities securities_touch_updated_at; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER securities_touch_updated_at BEFORE UPDATE ON public.securities FOR EACH ROW EXECUTE FUNCTION public.touch_updated_at();


--
-- Name: annual_financials annual_financials_raw_payload_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.annual_financials
    ADD CONSTRAINT annual_financials_raw_payload_id_fkey FOREIGN KEY (raw_payload_id) REFERENCES public.raw_payloads(id);


--
-- Name: annual_financials annual_financials_security_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.annual_financials
    ADD CONSTRAINT annual_financials_security_id_fkey FOREIGN KEY (security_id) REFERENCES public.securities(id);


--
-- Name: business_tests business_tests_security_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.business_tests
    ADD CONSTRAINT business_tests_security_id_fkey FOREIGN KEY (security_id) REFERENCES public.securities(id);


--
-- Name: company_profile company_profile_security_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.company_profile
    ADD CONSTRAINT company_profile_security_id_fkey FOREIGN KEY (security_id) REFERENCES public.securities(id);


--
-- Name: conviction_runs conviction_runs_quality_score_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.conviction_runs
    ADD CONSTRAINT conviction_runs_quality_score_id_fkey FOREIGN KEY (quality_score_id) REFERENCES public.quality_scores(id);


--
-- Name: conviction_runs conviction_runs_security_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.conviction_runs
    ADD CONSTRAINT conviction_runs_security_id_fkey FOREIGN KEY (security_id) REFERENCES public.securities(id);


--
-- Name: data_quality_checks data_quality_checks_security_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.data_quality_checks
    ADD CONSTRAINT data_quality_checks_security_id_fkey FOREIGN KEY (security_id) REFERENCES public.securities(id);


--
-- Name: data_quarantine data_quarantine_security_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.data_quarantine
    ADD CONSTRAINT data_quarantine_security_id_fkey FOREIGN KEY (security_id) REFERENCES public.securities(id);


--
-- Name: earnings_data earnings_data_security_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.earnings_data
    ADD CONSTRAINT earnings_data_security_id_fkey FOREIGN KEY (security_id) REFERENCES public.securities(id);


--
-- Name: fundamental_source_snapshots fundamental_snapshots_raw_payload_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.fundamental_source_snapshots
    ADD CONSTRAINT fundamental_snapshots_raw_payload_id_fkey FOREIGN KEY (raw_payload_id) REFERENCES public.raw_payloads(id);


--
-- Name: fundamental_source_snapshots fundamental_snapshots_security_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.fundamental_source_snapshots
    ADD CONSTRAINT fundamental_snapshots_security_id_fkey FOREIGN KEY (security_id) REFERENCES public.securities(id);


--
-- Name: fundamental_snapshots fundamental_snapshots_security_id_fkey1; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.fundamental_snapshots
    ADD CONSTRAINT fundamental_snapshots_security_id_fkey1 FOREIGN KEY (security_id) REFERENCES public.securities(id);


--
-- Name: hpe_screen_daily hpe_screen_daily_security_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.hpe_screen_daily
    ADD CONSTRAINT hpe_screen_daily_security_id_fkey FOREIGN KEY (security_id) REFERENCES public.securities(id);


--
-- Name: indicators_daily indicators_daily_security_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.indicators_daily
    ADD CONSTRAINT indicators_daily_security_id_fkey FOREIGN KEY (security_id) REFERENCES public.securities(id);


--
-- Name: manual_inputs manual_inputs_security_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.manual_inputs
    ADD CONSTRAINT manual_inputs_security_id_fkey FOREIGN KEY (security_id) REFERENCES public.securities(id);


--
-- Name: nuwama_legacy nuwama_legacy_security_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.nuwama_legacy
    ADD CONSTRAINT nuwama_legacy_security_id_fkey FOREIGN KEY (security_id) REFERENCES public.securities(id);


--
-- Name: ollama_conviction ollama_conviction_security_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ollama_conviction
    ADD CONSTRAINT ollama_conviction_security_id_fkey FOREIGN KEY (security_id) REFERENCES public.securities(id);


--
-- Name: pledge_disclosures pledge_disclosures_raw_payload_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.pledge_disclosures
    ADD CONSTRAINT pledge_disclosures_raw_payload_id_fkey FOREIGN KEY (raw_payload_id) REFERENCES public.raw_payloads(id);


--
-- Name: pledge_disclosures pledge_disclosures_security_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.pledge_disclosures
    ADD CONSTRAINT pledge_disclosures_security_id_fkey FOREIGN KEY (security_id) REFERENCES public.securities(id);


--
-- Name: price_quotes price_quotes_security_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_quotes
    ADD CONSTRAINT price_quotes_security_id_fkey FOREIGN KEY (security_id) REFERENCES public.securities(id);


--
-- Name: price_ranges_52w price_ranges_52w_security_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_ranges_52w
    ADD CONSTRAINT price_ranges_52w_security_id_fkey FOREIGN KEY (security_id) REFERENCES public.securities(id);


--
-- Name: prices_daily prices_daily_security_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.prices_daily
    ADD CONSTRAINT prices_daily_security_id_fkey FOREIGN KEY (security_id) REFERENCES public.securities(id);


--
-- Name: quality_score_snapshots quality_score_snapshots_security_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.quality_score_snapshots
    ADD CONSTRAINT quality_score_snapshots_security_id_fkey FOREIGN KEY (security_id) REFERENCES public.securities(id);


--
-- Name: quality_scores quality_scores_fundamental_snapshot_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.quality_scores
    ADD CONSTRAINT quality_scores_fundamental_snapshot_id_fkey FOREIGN KEY (fundamental_snapshot_id) REFERENCES public.fundamental_source_snapshots(id);


--
-- Name: quality_scores quality_scores_security_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.quality_scores
    ADD CONSTRAINT quality_scores_security_id_fkey FOREIGN KEY (security_id) REFERENCES public.securities(id);


--
-- Name: raw_payloads raw_payloads_ingest_run_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.raw_payloads
    ADD CONSTRAINT raw_payloads_ingest_run_id_fkey FOREIGN KEY (ingest_run_id) REFERENCES public.ingest_runs(id);


--
-- Name: raw_payloads raw_payloads_security_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.raw_payloads
    ADD CONSTRAINT raw_payloads_security_id_fkey FOREIGN KEY (security_id) REFERENCES public.securities(id);


--
-- Name: screener_company_summary screener_company_summary_raw_payload_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.screener_company_summary
    ADD CONSTRAINT screener_company_summary_raw_payload_id_fkey FOREIGN KEY (raw_payload_id) REFERENCES public.raw_payloads(id);


--
-- Name: screener_company_summary screener_company_summary_security_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.screener_company_summary
    ADD CONSTRAINT screener_company_summary_security_id_fkey FOREIGN KEY (security_id) REFERENCES public.securities(id);


--
-- Name: screener_fundamentals_yearly screener_fundamentals_yearly_raw_payload_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.screener_fundamentals_yearly
    ADD CONSTRAINT screener_fundamentals_yearly_raw_payload_id_fkey FOREIGN KEY (raw_payload_id) REFERENCES public.raw_payloads(id);


--
-- Name: screener_fundamentals_yearly screener_fundamentals_yearly_security_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.screener_fundamentals_yearly
    ADD CONSTRAINT screener_fundamentals_yearly_security_id_fkey FOREIGN KEY (security_id) REFERENCES public.securities(id);


--
-- Name: screener_metrics screener_metrics_raw_payload_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.screener_metrics
    ADD CONSTRAINT screener_metrics_raw_payload_id_fkey FOREIGN KEY (raw_payload_id) REFERENCES public.raw_payloads(id);


--
-- Name: screener_metrics screener_metrics_security_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.screener_metrics
    ADD CONSTRAINT screener_metrics_security_id_fkey FOREIGN KEY (security_id) REFERENCES public.securities(id);


--
-- Name: screener_pages screener_pages_security_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.screener_pages
    ADD CONSTRAINT screener_pages_security_id_fkey FOREIGN KEY (security_id) REFERENCES public.securities(id);


--
-- Name: screener_top_ratios screener_top_ratios_security_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.screener_top_ratios
    ADD CONSTRAINT screener_top_ratios_security_id_fkey FOREIGN KEY (security_id) REFERENCES public.securities(id);


--
-- Name: stock_analysis stock_analysis_security_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.stock_analysis
    ADD CONSTRAINT stock_analysis_security_id_fkey FOREIGN KEY (security_id) REFERENCES public.securities(id);


--
-- Name: stock_final stock_final_security_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.stock_final
    ADD CONSTRAINT stock_final_security_id_fkey FOREIGN KEY (security_id) REFERENCES public.securities(id);


--
-- Name: stock_ratings stock_ratings_security_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.stock_ratings
    ADD CONSTRAINT stock_ratings_security_id_fkey FOREIGN KEY (security_id) REFERENCES public.securities(id);


--
-- Name: stock_themes stock_themes_security_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.stock_themes
    ADD CONSTRAINT stock_themes_security_id_fkey FOREIGN KEY (security_id) REFERENCES public.securities(id);


--
-- Name: strict_rule_all strict_rule_all_security_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.strict_rule_all
    ADD CONSTRAINT strict_rule_all_security_id_fkey FOREIGN KEY (security_id) REFERENCES public.securities(id);


--
-- PostgreSQL database dump complete
--

\unrestrict yGtx4JBjyK3KKJgxPxZGtByMgFrAbxQzxTQDycKEqTTZBKzUakrtFza5obBdkvU

