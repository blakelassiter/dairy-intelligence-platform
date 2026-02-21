{% macro generate_schema_name(custom_schema_name, node) -%}
    {#
        Use the custom schema name directly without prepending the default schema.
        This gives us clean schema names: staging, market, analytics
        instead of public_staging, public_market, public_analytics.
    #}
    {%- if custom_schema_name is none -%}
        {{ target.schema }}
    {%- else -%}
        {{ custom_schema_name | trim }}
    {%- endif -%}
{%- endmacro %}
