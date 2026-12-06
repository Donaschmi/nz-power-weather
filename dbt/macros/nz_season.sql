{#  Southern-hemisphere meteorological season for a date. #}
{% macro nz_season(d) -%}
    case
        when month({{ d }}) in (12, 1, 2) then 'summer'
        when month({{ d }}) in (3, 4, 5) then 'autumn'
        when month({{ d }}) in (6, 7, 8) then 'winter'
        else 'spring'
    end
{%- endmacro %}
