{% macro parse_usda_value(column_name) %}
    CASE
        WHEN {{ column_name }} IN ('(D)', ' (D)') THEN NULL
        WHEN {{ column_name }} IN ('(Z)', ' (Z)') THEN 0
        WHEN {{ column_name }} IN ('(NA)', ' (NA)') THEN NULL
        WHEN {{ column_name }} IN ('(S)', ' (S)') THEN NULL
        ELSE REPLACE({{ column_name }}, ',', '')::NUMERIC
    END
{% endmacro %}

{% macro usda_special_value_flag(column_name) %}
    CASE
        WHEN {{ column_name }} IN ('(D)', ' (D)') THEN 'D'
        WHEN {{ column_name }} IN ('(Z)', ' (Z)') THEN 'Z'
        WHEN {{ column_name }} IN ('(NA)', ' (NA)') THEN 'NA'
        WHEN {{ column_name }} IN ('(S)', ' (S)') THEN 'S'
        ELSE NULL
    END
{% endmacro %}
