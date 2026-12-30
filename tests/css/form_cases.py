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
