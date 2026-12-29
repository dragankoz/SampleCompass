"""Downloads for the fetch_*.py scripts."""
import ssl
import sys
import time
import urllib.request


def download(url: str, tries: int = 3) -> bytes | None:
    """The file at this address, or None after a short message."""
    # The computer's own certificates, plus certifi's where it is installed: a new Windows only fetches a root certificate
    # when one of its own programs needs it, so Python may not find the one of a site there.
    context = ssl.create_default_context()
    try:
        import certifi
        context.load_verify_locations(certifi.where())
    except (ImportError, OSError):
        pass
    for left in reversed(range(tries)):
        try:
            with urllib.request.urlopen(url, timeout=60, context=context) as r:
                return r.read()
        except OSError as e:  # also a dropped connection and any HTTP error
            print(f"{url}\n  could not be downloaded: {getattr(e, 'reason', None) or e}" + ("; trying again" if left else ""),
                  file=sys.stderr, flush=True)
            if left:
                time.sleep(5)
    return None
