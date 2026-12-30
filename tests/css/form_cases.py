"""Static form and control fixtures shared by the independent browser probes."""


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


def radio_validation():
    documents = [
        '<form><input name=x type=radio required><input type=RADIO name=x></form>',
        '<form><fieldset><input type=radio name=x required></fieldset><input type=radio name=x checked></form>',
        '<input type=radio name=x required><input type=radio name=X checked><input type=radio name=x>',
        '<input type=radio required><input type=radio checked><input type=radio name="" required><input type=radio name="" checked>',
        '<input type=radio name=x required disabled><input type=radio name=x>',
        '<input type=radio name=x required><input type=radio name=x checked disabled>',
        '<input type=radio name=x required readonly><input type=radio name=x>',
        '<form><input type=radio name=x required></form><form><input type=radio name=x checked></form>',
        '<input type=radio name=x required form=f><form id=f><input type=radio name=x checked></form>',
        '<form id=f><input type=radio name=x required></form><input type=radio name=x form=f checked>',
        '<form><input type=radio name=x required form=no></form><input type=radio name=x checked>',
        '<form><fieldset><input type=radio name=x></fieldset><input type=radio name=x required></form>',
        '<input type=radio name=x required><template><input type=radio name=x checked></template>',
        '<input type=radio name=x required><svg><foreignObject><input type=radio name=x checked></foreignObject></svg>',
        '<form><input type=radio name=x required><input type=checkbox name=x checked></form>',
        '<input type=radio name=x required form=f checked><input type=radio name=x checked><form id=f></form>',
    ]
    selectors = ['*', ':valid', ':invalid', ':optional:invalid', ':required:invalid', 'form:invalid',
                 'fieldset:invalid', 'input:checked', 'input:checked:valid', ':enabled:invalid',
                 'form:has(input:invalid)', ':not(:valid,:invalid)']
    return [{"html": "<!doctype html>" + html, "selectors": selectors} for html in documents]


def placeholder_controls():
    types = ['text', 'search', 'tel', 'url', 'email', 'password', 'date', 'month', 'week',
             'time', 'datetime-local', 'number', 'checkbox', 'radio', 'file', 'hidden',
             'range', 'color', 'submit', 'image', 'reset', 'button', 'unknown', '', ' hidden ']
    documents = [
        ''.join(f'<input type="{kind.upper()}" placeholder=x>' for kind in types),
        '<form><input placeholder><input placeholder=""><input placeholder=" ">'
        '<input placeholder="&#10;"><input aria-placeholder=x><input title=x>'
        '<input disabled placeholder=x><input readonly placeholder=x><input hidden placeholder=x></form>',
        '<input placeholder=x value="&#13;&#10;"><input placeholder=x value=" ">'
        '<input placeholder=x value="&#9;"><input placeholder=x value="雪">'
        '<input placeholder=x value=" " type=url><input type=email placeholder=x value=" &#9;">'
        '<input type=email multiple placeholder=x value=","><input type=tel placeholder=x value=" ">',
        '<textarea placeholder=x></textarea><textarea placeholder=x>\n</textarea>'
        '<textarea placeholder=x>\n\n</textarea><textarea placeholder=x> </textarea>'
        '<textarea placeholder=x>&amp;</textarea><textarea placeholder value=abc></textarea>',
        '<svg><input placeholder="x"/><foreignObject><input placeholder=x></foreignObject></svg>'
        '<math><input placeholder="x"/><mtext><input placeholder=x></mtext></math>'
        '<template><input placeholder=x></template><div placeholder=x></div>',
        '<form><fieldset disabled><input placeholder=x required><input value=ok placeholder=x></fieldset>'
        '<input placeholder=x required><input type=checkbox placeholder=x checked></form>',
    ]
    selectors = [
        ':placeholder-shown', 'input:PLACEHOLDER-SHOWN', 'textarea:placeholder-shown',
        '[placeholder]:not(:placeholder-shown)', ':placeholder-shown:disabled',
        ':enabled:placeholder-shown', ':placeholder-shown:required', ':placeholder-shown:empty',
        'input + :placeholder-shown', 'form:has(:placeholder-shown)',
        ':is(form > :placeholder-shown)', 'body:has(> :is(input + :placeholder-shown))',
    ]
    return [{"html": "<!doctype html>" + html, "selectors": selectors} for html in documents]


def number_controls():
    midpoint = (1 << 1024) - (1 << 970)
    values = [
        '', ' ', '0', '-0', '+0', '2', '0.0', '.2', '-.4', '2.', '2.e2', '.', '..1', '-.', '+1', ' 1',
        '1 ', '1&#10;2', '&#13;1', '1&#13;', '0x2', '1e2', '1.e-2', '+.1', '0e+2', '-1E+03', '2e', 'e3',
        '3e.2', 'nan', '-Infinity', 'NaN', '∞', '０', '-', '1,000', '1_000', '01', '1e500', '1e-500',
        '1e309', '1e308', '1.7976931348623157e308', '1.7976931348623158e308',
        '1.7976931348623159e308', '1.8e308', '0e999', '1e99999999999999', '1e-99999999999999',
        '1e' + '0' * 80 + '1', '0.' + '0' * 500 + '1', '1' + '0' * 500 + 'e-300', str(midpoint - 1),
        str(midpoint), '2e-324', '4.94e-324', '1&#10;', '1&#13;&#10;.4', '1e&#9;3', '1.2.3',
        '1e18446744073709551615', '1e-18446744073709551616', '1e184467440737095516150',
        '0e18446744073709551616',
    ]
    html = ''.join(f'<input type=number id=n{i} placeholder=x value="{v}">' for i, v in enumerate(values))
    return [{"html": "<!doctype html>" + html, "selectors": [f'#n{i}:placeholder-shown' for i in range(len(values))]}]
