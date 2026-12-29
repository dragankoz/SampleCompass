"""Downloads for the fetch_*.py scripts."""
import http.client
import ssl
import sys
import time
import urllib.request


def download(url: str) -> bytes | None:
    """The file at this address, or None after a short message."""
    # The computer's own certificates, plus certifi's where it is installed: a new Windows only fetches a root certificate
    # when one of its own programs needs it, so Python may not find the one of a site there.
    context = ssl.create_default_context()
    try:
        import certifi
        context.load_verify_locations(certifi.where())
    except (ImportError, OSError):
        pass
    for wait in (5, 20, 60, None):  # a busy server often answers a little later
        try:
            with urllib.request.urlopen(url, timeout=60, context=context) as r:
                return r.read()
        except (OSError, http.client.HTTPException) as e:
            if getattr(e, "code", 500) in (403, 404):  # waiting won't help
                wait = None
            print(f"{url}\n  could not be downloaded: {getattr(e, 'reason', None) or e}"
                  + (f"; trying again in {wait} s" if wait else ""), file=sys.stderr, flush=True)
            if wait is None:
                return None
            time.sleep(wait)
