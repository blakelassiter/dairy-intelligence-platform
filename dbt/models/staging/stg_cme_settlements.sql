-- Extract typed columns from raw JSONB staging data
-- JSONB keys match the field names written by the ingestion asset
--
-- Price normalization: Yahoo Finance returns CB, DY and GNF in cents/lb
-- while CME standard quoting and seed data use $/lb. Prices for $/lb
-- instruments that exceed 10.0 are assumed to be cents/lb and divided
-- by 100 to normalize. No dairy $/lb instrument trades above $10/lb,
-- so this threshold is safe for both live and seed data.
--
-- CME quoting conventions:
--   DC  (Class III Milk):      $/cwt
--   GDK (Class IV Milk):       $/cwt
--   CSC (Cash-Settled Cheese): $/lb
--   BLK (Block Cheese):        $/lb
--   CB  (Cash-Settled Butter): $/lb
--   GNF (Nonfat Dry Milk):     $/lb
--   DY  (Dry Whey):            $/lb

with source as (
    select * from {{ source('staging', 'raw_cme_settlements') }}
),

parsed as (
    select
        (raw_data->>'commodity_symbol')::varchar as commodity_symbol,
        (raw_data->>'contract_month')::date as contract_month,
        (raw_data->>'settlement_date')::date as settlement_date,
        (raw_data->>'settlement_price')::decimal(12,6) as raw_price,
        (raw_data->>'volume')::integer as volume,
        (raw_data->>'open_interest')::integer as open_interest,
        source,
        ingested_at
    from source
)

select
    commodity_symbol,
    contract_month,
    settlement_date,
    case
        -- $/lb instruments: normalize cents/lb to $/lb when price > 10
        when commodity_symbol in ('CSC', 'BLK', 'CB', 'GNF', 'DY')
             and raw_price > 10.0
        then raw_price / 100.0
        else raw_price
    end as settlement_price,
    volume,
    open_interest,
    source,
    ingested_at
from parsed
