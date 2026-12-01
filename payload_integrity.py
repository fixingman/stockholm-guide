"""Standard-library MIME integrity shared by rendering and private delivery.

The private checkpoint must not require image/render dependencies. Normalize
only MIME newline transport differences; preserve all interior HTML content.
"""
import hashlib
from email import policy
from email.parser import BytesParser


def html_digest(html):
    return hashlib.sha256(html.replace('\r\n', '\n').rstrip('\n').encode('utf-8')).hexdigest()


def extract_html_from_mime(mime_bytes):
    message = BytesParser(policy=policy.default).parsebytes(mime_bytes)
    parts = [p for p in message.walk() if p.get_content_type() == 'text/html']
    if len(parts) != 1:
        raise ValueError(f'Expected exactly one text/html part, got {len(parts)}')
    return parts[0].get_content()


def verify_sent_html(sent_html, manifest):
    digest = html_digest(sent_html)
    valid = digest == manifest.get('html_sha256')
    return {'matched': valid, 'expected_sha256': manifest.get('html_sha256'),
            'sent_html_sha256': digest, 'reason': None if valid else 'Sent HTML differs from preflight'}
