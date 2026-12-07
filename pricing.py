"""按纸型、单双面和颜色匹配单价，兼容2.0通用价格。"""
RATE_OPTIONS = [(f'{paper}_{side}_{color}', f'{paper} {side_label} {color_label}')
                for paper in ('A4', 'A3')
                for side, side_label in (('simplex', '单面'), ('duplex', '双面'))
                for color, color_label in (('mono', '黑白'), ('color', '彩印'))]


def rate_key(preset):
    paper = str(preset.get('paper', 'A4')).upper()
    side = 'duplex' if preset.get('duplex') in ('duplex', 'duplexlong', 'duplexshort') else 'simplex'
    color = 'color' if preset.get('color') == 'color' else 'mono'
    return f'{paper}_{side}_{color}'


def rate_value(pricing, preset):
    rates = pricing.get('rates', {})
    key = rate_key(preset)
    if isinstance(rates, dict) and key in rates:
        return rates[key]
    return pricing.get('color' if preset.get('color') == 'color' else 'mono', '1.00' if preset.get('color') == 'color' else '0.20')


def initial_rates(pricing):
    return {key: rate_value(pricing, dict(zip(('paper', 'duplex', 'color'), key.split('_'))))
            for key, label in RATE_OPTIONS}
