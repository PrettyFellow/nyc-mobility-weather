{# Small cross-database helpers so the same models run on DuckDB and Databricks (Spark SQL).
   adapter.dispatch picks `duckdb__x` or `databricks__x`/`spark__x`, falling back to `default__x`. #}

{% macro iso_day_of_week(d) %}{{ return(adapter.dispatch('iso_day_of_week', 'mobility')(d)) }}{% endmacro %}
{% macro default__iso_day_of_week(d) %}isodow({{ d }}){% endmacro %}
{% macro spark__iso_day_of_week(d) %}((dayofweek({{ d }}) + 5) % 7 + 1){% endmacro %}
{% macro databricks__iso_day_of_week(d) %}{{ spark__iso_day_of_week(d) }}{% endmacro %}

{% macro day_name(d) %}{{ return(adapter.dispatch('day_name', 'mobility')(d)) }}{% endmacro %}
{% macro default__day_name(d) %}dayname({{ d }}){% endmacro %}
{% macro spark__day_name(d) %}date_format({{ d }}, 'EEEE'){% endmacro %}
{% macro databricks__day_name(d) %}{{ spark__day_name(d) }}{% endmacro %}

{% macro month_name(d) %}{{ return(adapter.dispatch('month_name', 'mobility')(d)) }}{% endmacro %}
{% macro default__month_name(d) %}monthname({{ d }}){% endmacro %}
{% macro spark__month_name(d) %}date_format({{ d }}, 'MMMM'){% endmacro %}
{% macro databricks__month_name(d) %}{{ spark__month_name(d) }}{% endmacro %}

{# yyyymmdd integer surrogate key for a date #}
{% macro date_key(d) %}(year({{ d }}) * 10000 + month({{ d }}) * 100 + day({{ d }})){% endmacro %}

{% macro safe_divide(num, den) %}({{ num }}) / nullif({{ den }}, 0){% endmacro %}

{# Incremental strategy per adapter. `spark` is the local dbt-spark session target that CI
   uses only to check that the SQL also parses as Spark SQL (no Delta there, so append). #}
{% macro incremental_strategy() %}
  {%- if target.type == 'databricks' -%}merge
  {%- elif target.type == 'spark' -%}append
  {%- else -%}delete+insert{%- endif -%}
{% endmacro %}
