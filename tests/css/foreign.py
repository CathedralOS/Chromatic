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


def mixed_attributes():
    html = ('<!doctype html><a xlink:href="html" type="ABC" id="one"></a>'
            '<svg viewBox="1" type="ABC" xmlns="http://www.w3.org/2000/svg">'
            '<a xlink:href="XL" href="plain" xlink:title="hello" xml:lang="EN"></a>'
            '<a href="plain" xlink:href="XL"></a><a xlink:href="XL" foo:bar="x" xlink:type="ABC"></a>'
            '</svg><math type="ABC" definitionurl="test"><mi xml:lang="EN"></mi></math>')
    selectors = [
        '*', '[viewBox]', '[VIEWBOX]', '[type=abc]', '[type=abc i]', '[xmlns]', '[|xmlns]', '[*|xmlns]',
        '[href]', '[|href]', '[*|href]', '[*|href="plain"]', '[*|href="XL"]', '[*|HREF="xl" i]',
        '[href="XL"]', r'[xlink\:href]', r'[*|xlink\:href]', r'[foo\:bar]', '[*|bar]', '[lang]',
        '[*|lang=en]', '[*|lang=EN]', '[title]', '[*|title]', '[*|type=abc]', '[*|type=ABC]',
        '[definitionURL]', '[definitionurl]', '[definitionUrl]', '[|type=abc]', '[|lang=en]',
        'svg > a:is([*|href]):not([href])', r'[*|href="\58 L"]', 'a[*|href$=L]', 'a[*|href^=pl]',
        'svg > [*|href*=ai] + [*|type]', 'math > [*|lang|=en i]',
    ]
    return [{"html": html, "selectors": selectors}]
