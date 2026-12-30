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


def mixed_language():
    documents = [
        ('<!doctype html><html lang=en><body xml:lang=it><svg lang="fr">'
         '<g xml:lang="es" lang="de"><a/><text lang="">x</text>'
         '<foreignObject><p xml:lang="it">hi</p></foreignObject></g></svg>'
         '<math lang=ja><mi>y</mi><mi xml:lang=zh>z</mi><mi lang=de xml:lang=fr>a</mi></math>'),
        ('<!doctype html><meta http-equiv=content-language content="EN-us">'
         '<svg><g lang="de" xml:lang=""><text>x</text></g><g lang=es><a/></g>'
         '<foreignObject lang=it><p lang=fr>hi</p></foreignObject></svg>'
         '<math lang=ja><mi>y</mi><mi lang=en xml:lang="">z</mi><mi xml:lang=fr lang=de>a</mi></math>'),
    ]
    selectors = [
        ':lang(en)', ':lang(EN-us)', ':lang(it)', ':lang(fr)', ':lang(es)', ':lang(de)',
        ':lang(ja)', ':lang(zh)', 'svg :lang(es)', 'math:lang(en) > mi:lang(en)',
        'foreignObject:lang(es) p:lang(es)', ':is(:lang(it),:lang(fr))', 'mi:lang(fr)[lang]',
        '[*|lang]:not(:lang(en))', 'g:lang(es) > a:lang(es)', 'mi:lang(zh) + mi:lang(fr)',
    ]
    return [{"html": html, "selectors": selectors} for html in documents]


def mixed_links():
    html = ('<!doctype html><a href></a><area href><link href="#target"><a xlink:href></a>'
            '<svg><a/><a href=""/><a xlink:href="#x"/><a xlink:href="" href="#d"/>'
            '<image href="#x"/><foreignObject><a href></a><a xlink:href></a></foreignObject></svg>'
            '<math href=""><mi href="#">a</mi><mrow xlink:href=""><mo xlink:href="">y</mo></mrow>'
            '<a href="#math">a</a><a xlink:href="#math">b</a><mtext><a href="#html">c</a></mtext></math>')
    selectors = [
        '*', '[href]', '[*|href]', ':link', ':any-link', ':visited', 'svg :link',
        'math:link', 'math :link', 'area:link', 'svg a:any-link:empty', 'svg a:link:not([href])',
        ':link + :any-link', 'math > a', 'math > a:link', 'a:link:last-child',
        'a:link:not([*|href])', 'svg > image:any-link', 'svg a:where(:any-link)',
        'foreignObject > a:link', 'svg :not(:link)', 'math > [*|href]:not([href]):any-link',
    ]
    return [{"html": html, "selectors": selectors}]


def mixed_controls():
    documents = [
        ('<input type=checkbox checked><svg><input type="checkbox" checked=""/>'
         '<select><option selected=""/></select><foreignObject>'
         '<input disabled checked type=checkbox><select><option></select></foreignObject></svg>'
         '<math><mtext><input type=checkbox checked></mtext></math>'),
        ('<fieldset disabled><legend><svg><foreignObject><input type=checkbox checked></foreignObject>'
         '</svg></legend><svg><foreignObject><input type=checkbox checked></foreignObject>'
         '<fieldset disabled=""><input type="checkbox" checked=""/></fieldset></svg></fieldset>'),
        ('<form><input type=radio name=x checked><svg><foreignObject>'
         '<input type=radio name=x checked></foreignObject></svg></form><input type=radio name=x checked>'),
        ('<svg><form id=f><input type="radio" name="a" checked=""/></form></svg>'
         '<input type=radio name=x checked form=f><input type=radio name=x checked>'),
    ]
    selectors = [
        '*', ':checked', ':disabled', ':enabled', 'input:checked', 'option:checked', 'svg :checked',
        'math :checked', ':disabled:checked', 'input:enabled:checked', ':not(:disabled):checked',
        'svg :is(:disabled,:enabled)', 'fieldset :checked', 'foreignObject > input:checked',
        'input:checked + svg', 'mtext input:enabled',
    ]
    return [{"html": "<!doctype html>" + html, "selectors": selectors} for html in documents]


def required_controls():
    kinds = ['text', 'search', 'tel', 'url', 'email', 'password', 'date', 'month', 'week',
             'time', 'datetime-local', 'number', 'checkbox', 'radio', 'file', 'hidden',
             'range', 'color', 'submit', 'image', 'reset', 'button', 'unknown', '']
    documents = [
        ''.join(f'<input type="{kind.upper()}"{attr}>' for kind in kinds for attr in ('', ' required')),
        ('<form><input type=radio name=x required><input type=radio name=x>'
         '<fieldset disabled><input required readonly><textarea readonly></textarea>'
         '<select required><option></option></select></fieldset><button required></button>'
         '<input type=" hidden " required=false><input type=hidden required><select></select>'
         '<textarea required></textarea><output required></output></form>'),
        ('<input><svg><input required=""/><select/><foreignObject><input required>'
         '<textarea></textarea></foreignObject></svg><math><input required=""/>'
         '<mtext><select required></select></mtext></math><div required></div>'
         '<template><input required></template>'),
    ]
    selectors = [
        '*', ':required', ':optional', 'input:REQUIRED', ':is(:optional, :required)',
        '[required]:not(:required)', 'input:not(:optional)', ':disabled:required',
        ':enabled:optional', 'input:required + input:optional', 'select:required',
        'textarea:optional', 'svg :required', 'math :optional', 'form:has(:required)',
        ':required:not(:optional)',
    ]
    return [{"html": "<!doctype html>" + html, "selectors": selectors} for html in documents]


def constraint_validation():
    documents = [
        '<form><fieldset><input required><input value=ok required></fieldset></form>',
        '<form novalidate><fieldset disabled><legend><input required></legend><input required></fieldset></form>',
        '<fieldset><input required disabled><textarea required readonly></textarea><input required readonly></fieldset>',
        '<form><input type=checkbox required><input type=checkbox checked required><input type=hidden required></form>',
        '<form><select required><option value="">pick<option>ok</select><select required><option>ok</select></form>',
        '<select required><optgroup><option value="">pick</optgroup></select><select required><option>  </select>',
        '<select required multiple><option></select><select required multiple><option selected value=""></select>',
        '<select required size=2><option selected value=""></select><select required></select>',
        '<input required form=f><form id=f></form><form><fieldset><input form=none required></fieldset></form>',
        '<form><textarea required> </textarea><textarea required></textarea><input type=text required value="&#13;&#10;"></form>',
        '<form><button></button><button type=button></button><input type=submit><input type=reset><input type=image></form>',
        '<form><svg><input required=""/><foreignObject><fieldset><input required></fieldset></foreignObject></svg></form>',
        '<form><datalist><input required></datalist><input required value=ok><template><input required></template></form>',
        '<form><fieldset><fieldset><input required></fieldset></fieldset><fieldset></fieldset></form>',
    ]
    selectors = ['*', ':valid', ':invalid', 'form:invalid', 'fieldset:invalid',
                 'input:required:invalid', ':valid:disabled', 'select:valid', ':enabled:invalid',
                 ':not(:valid,:invalid)', 'form:has(:invalid)', 'fieldset > :invalid']
    return [{"html": "<!doctype html>" + html, "selectors": selectors} for html in documents]
