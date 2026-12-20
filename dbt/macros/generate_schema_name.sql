{# Use the folder schema as-is (staging, marts, ...) instead of dbt's default
   "<target_schema>_<custom_schema>" naming, so table names stay readable. #}
{% macro generate_schema_name(custom_schema_name, node) -%}
    {%- if custom_schema_name is none -%}{{ target.schema }}
    {%- elif target.type in ('databricks', 'spark') -%}{{ target.schema }}_{{ custom_schema_name | trim }}
    {%- else -%}{{ custom_schema_name | trim }}
    {%- endif -%}
{%- endmacro %}
