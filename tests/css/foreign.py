"""Static mixed namespace fixtures shared by independent reference browsers."""


def mixed_elements():
    html = ('<a>HTML</a><svg><a class=Blue></a><lineargradient/><a id=Two></a>'
            '<foreignObject><div></div></foreignObject></svg><math><mi>x</mi>'
            '<mi class=Blue>y</mi></math><template><svg/></template>')
    selectors = [
        '*', 'a', 'A', 'SVG', 'math', 'MI', 'lineargradient', 'linearGradient',
        'LINEARGRADIENT', r'linear\47 radient', 'foreignObject', 'FOREIGNOBJECT',
        'svg > A', '*|SVG', '|a', '*|a', '#two', '.blue', '.Blue', 'a#Two',
        'svg + math', 'svg ~ template', 'math > MI:only-of-type', 'svg > :nth-child(odd)',
        'a:nth-of-type(2)', 'a:nth-last-of-type(2)', 'svg:only-of-type', 'svg :is(a,div):empty',
        'svg > a + lineargradient', 'math > mi:first-of-type', 'svg > a ~ #Two',
        ':root > body > :where(SVG,MATH)', 'foreignobject > div:only-child', ':not(A, div)',
        ':scope > body > svg :last-child', 'svg > :first-child + *', 'svg + math mi + mi',
    ]
    return [{"html": prefix + html, "selectors": selectors} for prefix in ("<!doctype html>", "")]
