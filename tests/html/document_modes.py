"""Ordinary HTML compatibility mode and the in-body table start rule."""
from subprocess import PIPE, run
import unittest

from .trees import tree
from ..corpus import ROOT, UPSTREAM, wpt_file


def mode(source):
    result = run([ROOT / 'build/chromatic', 'mode'], input=source.encode(),
                 env={'PATH': ''}, stdout=PIPE, check=True, timeout=5)
    return result.stdout.decode('ascii').removesuffix('\n')


class DocumentModes(unittest.TestCase):
    def test_legacy_system_id(self):
        # Project WPT's six static support documents onto the mode. The
        # original harness observes BackCompat versus CSS1Compat in iframes.
        fixtures = UPSTREAM['wpt']['document_modes']
        self.assertEqual(len(fixtures), 6)
        for fixture in fixtures:
            with self.subTest(path=fixture['path']):
                html = wpt_file(fixture).decode()
                self.assertEqual(mode(html), fixture['expected'])
                table = tree(html + '<p>x<table>').splitlines()[-1]
                expected = '|       <table>' if fixture['expected'] == 'quirks' else '|     <table>'
                self.assertEqual(table, expected)

    def test_initial_mode(self):
        for html, expected in (
            ('', 'quirks'),
            ('<!doctype>', 'quirks'),
            ('<!doctype svg>', 'quirks'),
            ('<!DOCTYPE HTML PUBLIC>', 'quirks'),
            ('<!doctype html SYSTEM "x', 'quirks'),
            ('<!doctype html SYSTEM "x" ignored>', 'no-quirks'),
            ('<!doctype html SYSTEM "about:legacy-compat">', 'no-quirks'),
            ('<!doctype html SYSTEM "HTTP://WWW.IBM.COM/data/dtd/v11/ibmxhtml1-transitional.dtd">', 'quirks'),
            ('<!doctype html SYSTEM "http://www.ibm.com/data/dtd/v11/ibmxhtml1-transitional.dtd?x">', 'no-quirks'),
            ('   <!--before--><!DoCtYpE HtMl>', 'no-quirks'),
            ('<!doctype html><!doctype other>', 'no-quirks'),
            ('<!doctype other><!doctype html>', 'quirks'),
            ('<html><!doctype html>', 'quirks'),
            ('x<!doctype html>', 'quirks'),
            ('</unknown><!doctype html>', 'quirks'),
            ('\0<!doctype html>', 'quirks'),
            ('<?sample?><!doctype html>', 'no-quirks'),
        ):
            with self.subTest(html=html):
                self.assertEqual(mode(html), expected)

    def test_public_identifier_matching(self):
        for identifier, expected in (
            ('hTmL', 'quirks'),
            ('html5', 'no-quirks'),
            ('-//W3O//DTD W3 HTML Strict 3.0//EN//', 'quirks'),
            ('-//W3O//DTD W3 HTML Strict 3.0//EN//suffix', 'no-quirks'),
            ('-/W3C/DTD HTML 4.0 Transitional/EN', 'quirks'),
            ('+//Silmaril//dtd html Pro v0r11 19970101//x', 'quirks'),
            ('-//IETF//DTD HTML 2.0//EN', 'quirks'),
            ('-//WebTechs//DTD Mozilla HTML//EN', 'quirks'),
            ('-//W3C//DTD HTML 4.01//EN', 'no-quirks'),
            ('-//W3C//DTD XHTML 1.0 tranSitional//EN', 'limited-quirks'),
            ('-//W3C//DTD XHTML 1.0 Frameset//', 'limited-quirks'),
            ('-//W3C//DTD XHTML 1.0 Frameset/', 'no-quirks'),
            ('-//W3C//DTD XHTML 1.0 Strict//EN', 'no-quirks'),
        ):
            with self.subTest(identifier=identifier):
                self.assertEqual(mode(f'<!doctype html PUBLIC "{identifier}">'), expected)

    def test_paragraph_and_table(self):
        for prefix, inside in (('', True), ('<!doctype html>', False),
                               ('<!doctype html PUBLIC "html">', True),
                               ('<!doctype html PUBLIC "-//W3C//DTD XHTML 1.0 Frameset//EN">', False)):
            with self.subTest(prefix=prefix):
                last = tree(prefix + '<p>x<table>').splitlines()[-1]
                self.assertEqual(last, '|       <table>' if inside else '|     <table>')
        self.assertEqual(tree({'context': 'div', 'html': '<p>x<table>'}),
                         '| <p>\n|   "x"\n| <table>')

    def test_argument_policy(self):
        result = run([ROOT / 'build/chromatic', 'mode', 'div'], input=b'',
                     env={'PATH': ''}, stdout=PIPE, timeout=5)
        self.assertEqual((result.returncode, result.stdout), (64, b''))


if __name__ == '__main__':
    unittest.main()
