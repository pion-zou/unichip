"""Digi-Key Product Information API client for Unichip.

Kept in its own module so the Flask app only deals with plain dictionaries.
Uses urllib from the standard library: the deployment target (Vercel) has no
extra HTTP dependency installed.

The API terms forbid building a database out of the data, so nothing is stored:
every lookup is a live call, and only the OAuth token is cached in memory.
"""

import json
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

_lock = threading.Lock()
_token = {'value': '', 'expires_at': 0.0}


class DigiKeyError(Exception):
    """Raised when Digi-Key cannot answer; callers fall back to the quote form."""


def _config(app):
    return (
        app.config.get('DIGIKEY_CLIENT_ID', ''),
        app.config.get('DIGIKEY_CLIENT_SECRET', ''),
        app.config.get('DIGIKEY_CUSTOMER_ID', ''),
        app.config.get('DIGIKEY_HOST', 'https://api.digikey.com'),
        float(app.config.get('DIGIKEY_TIMEOUT', 8)),
    )


def is_configured(app):
    client_id, client_secret = _config(app)[:2]
    return bool(client_id and client_secret)


def _access_token(app):
    client_id, client_secret, _, host, timeout = _config(app)
    with _lock:
        if _token['value'] and time.time() < _token['expires_at']:
            return _token['value']

        payload = urllib.parse.urlencode({
            'client_id': client_id,
            'client_secret': client_secret,
            'grant_type': 'client_credentials',
        }).encode()
        request = urllib.request.Request(
            host + '/v1/oauth2/token',
            data=payload,
            headers={'Content-Type': 'application/x-www-form-urlencoded'},
        )
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                body = json.load(response)
        except Exception as error:  # noqa: BLE001 - any failure means "no data"
            raise DigiKeyError('token request failed: %s' % error)

        token = body.get('access_token')
        if not token:
            raise DigiKeyError('token response had no access_token')

        _token['value'] = token
        _token['expires_at'] = time.time() + max(int(body.get('expires_in', 600)) - 60, 30)
        return token


def _request(app, path, method='GET', payload=None):
    client_id, _, customer_id, host, timeout = _config(app)
    headers = {
        'X-DIGIKEY-Client-Id': client_id,
        'Authorization': 'Bearer ' + _access_token(app),
        'X-DIGIKEY-Locale-Site': 'US',
        'X-DIGIKEY-Locale-Language': 'en',
        'X-DIGIKEY-Locale-Currency': 'USD',
        'Accept': 'application/json',
    }
    if customer_id:
        headers['X-DIGIKEY-Customer-Id'] = customer_id

    data = None
    if payload is not None:
        headers['Content-Type'] = 'application/json'
        data = json.dumps(payload).encode()

    request = urllib.request.Request(host + path, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        raise DigiKeyError('%s returned %s' % (path, error.code))
    except Exception as error:  # noqa: BLE001
        raise DigiKeyError('%s failed: %s' % (path, error))


def _parameter(parameters, *names):
    for parameter in parameters or []:
        if parameter.get('ParameterText') in names:
            return parameter.get('ValueText') or ''
    return ''


def normalise(product):
    """Flatten one Digi-Key product into something Jinja and JSON can use."""
    parameters = product.get('Parameters') or []
    category = product.get('Category') or {}
    status = product.get('ProductStatus') or {}
    classifications = product.get('Classifications') or {}
    variants = product.get('ProductVariations') or []
    variation = variants[0] if variants else {}

    base = product.get('BaseProductNumber')
    if isinstance(base, dict):
        base = base.get('Name', '')

    return {
        'mpn': (product.get('ManufacturerProductNumber') or '').strip(),
        'base': (base or '').strip(),
        'manufacturer': (product.get('Manufacturer') or {}).get('Name', ''),
        'description': (product.get('Description') or {}).get('ProductDescription', ''),
        'category': category.get('Name', ''),
        'series': (product.get('Series') or {}).get('Name', ''),
        'package': _parameter(parameters, 'Supplier Device Package')
                   or _parameter(parameters, 'Package / Case'),
        'status': status.get('Status', ''),
        'datasheet': product.get('DatasheetUrl') or '',
        'photo': product.get('PhotoUrl') or '',
        'rohs': classifications.get('RohsStatus', ''),
        'parameters': [
            {'name': item.get('ParameterText', ''), 'value': item.get('ValueText', '')}
            for item in parameters
            if item.get('ParameterText') and item.get('ValueText')
        ],
    }


def search(app, keyword, limit=10):
    body = _request(app, '/products/v4/search/keyword', 'POST', {
        'Keywords': keyword,
        'RecordCount': min(max(limit, 1), 50),
        'RecordStartPosition': 0,
        'ExcludeMarketPlaceProducts': True,
    })
    return [normalise(item) for item in body.get('Products') or []]


def details(app, mpn):
    """Look one part up; returns None when Digi-Key does not know it.

    ``productdetails`` answers 404 for part numbers that several manufacturers
    share (LM358DR, NE555P), so a keyword search is used as a fallback.
    """
    try:
        body = _request(
            app,
            '/products/v4/search/%s/productdetails' % urllib.parse.quote(mpn),
        )
        product = body.get('Product')
        if product:
            return normalise(product)
    except DigiKeyError as error:
        if 'returned 404' not in str(error):
            raise

    results = search(app, mpn, limit=10)
    if not results:
        return None

    # Keyword search is fuzzy, so a hit is only accepted when it is the exact
    # part number or a real part number that starts with what was typed
    # (MAX30132 -> MAX30132CWA+T). Anything else would show a random part.
    wanted = mpn.strip().upper()

    for candidate in results:
        if candidate['mpn'].strip().upper() == wanted:
            return candidate

    if len(wanted) >= 4:
        for candidate in results:
            if candidate['mpn'].strip().upper().startswith(wanted):
                return candidate

    return None


def _substitute_summary(item):
    """A row of the substitutions endpoint: identity only, no specs."""
    return {
        'mpn': (item.get('ManufacturerProductNumber') or '').strip(),
        'manufacturer': (item.get('Manufacturer') or {}).get('Name', ''),
        'description': item.get('Description') or '',
        'category': '',
        'package': '',
        'status': '',
    }


def related(app, part, limit=6):
    """Parts worth showing under "similar parts".

    Digi-Key's own substitute list first, then a search on the base part number
    so the table can also show category and package.
    """
    mpn = (part.get('mpn') or '').strip()
    if not mpn:
        return []

    seen = {mpn.upper()}
    collected = []

    def add(item):
        key = (item.get('mpn') or '').strip().upper()
        if not key or key in seen:
            return False
        seen.add(key)
        collected.append(item)
        return len(collected) >= limit

    # 先按基础型号搜同系列（一次请求，最快），不够再补 Digi-Key 的替代料列表。
    base = part.get('base') or mpn
    try:
        for item in search(app, base, limit=25):
            if item['category'] and part['category'] and item['category'] != part['category']:
                continue
            if add(item):
                break
    except DigiKeyError:
        pass

    if len(collected) < 2:
        try:
            body = _request(
                app,
                '/products/v4/search/%s/substitutions' % urllib.parse.quote(mpn),
            )
            for item in body.get('ProductSubstitutes') or []:
                if add(_substitute_summary(item)):
                    break
        except DigiKeyError:
            pass

    return collected
