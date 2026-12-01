"""Byte-level integrity works without optional imaging or rendering packages."""
import unittest
from email.message import EmailMessage
from payload_integrity import html_digest,extract_html_from_mime,verify_sent_html


class PayloadIntegrityTests(unittest.TestCase):
    def test_only_transport_newlines_are_ignored(self):
        a='<html>one\ntwo</html>'
        self.assertEqual(html_digest(a),html_digest(a.replace('\n','\r\n')+'\r\n'))
        self.assertNotEqual(html_digest(a),html_digest(a.replace('one','ONE')))
        self.assertNotEqual(html_digest(a),html_digest(a.replace('one','one ')))

    def test_real_mime_roundtrip_and_tamper_detection(self):
        html='<html>Stockholm — verified</html>'
        mail=EmailMessage();mail.set_content('Plain fallback');mail.add_alternative(html,subtype='html')
        decoded=extract_html_from_mime(mail.as_bytes());manifest={'html_sha256':html_digest(html)}
        self.assertTrue(verify_sent_html(decoded,manifest)['matched'])
        self.assertFalse(verify_sent_html(decoded+'changed',manifest)['matched'])

    def test_missing_or_ambiguous_html_fails_closed(self):
        mail=EmailMessage();mail.set_content('No HTML')
        with self.assertRaises(ValueError):extract_html_from_mime(mail.as_bytes())
        mail.add_alternative('<html>one</html>',subtype='html');mail.add_alternative('<html>two</html>',subtype='html')
        with self.assertRaises(ValueError):extract_html_from_mime(mail.as_bytes())


if __name__ == '__main__':
    unittest.main()
