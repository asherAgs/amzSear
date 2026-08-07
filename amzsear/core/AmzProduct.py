import re

try:
    from amzsear.core.AmzBase import AmzBase
    from amzsear.core import requires_valid_data, capture_exception, build_url
    from amzsear.core.AmzRating import AmzRating
except ImportError:
    from .amzsear.core.AmzBase import AmzBase
    from .amzsear.core import requires_valid_data, capture_exception, build_url
    from .amzsear.core.AmzRating import AmzRating
"""
    The AmzProduct class extends the AmzBase class and, as such the following
    attributes are available to be called as an index call or as an attribute:

        title (str): The name of the product.
        product_url (str) A url directly to the product's Amazon page.
        image_url (str) A url to the product's default image.
        rating (AmzRating) An AmzRating object.
        prices (dict) A dictionary of prices, with the price type as a key and
          a string for the price value (see get_prices method to get float values).
        extra_attributes (dict) Any extra information that can be extracted
          from the product.
        subtext (list) A list of strings under the title, typically the author's
          name and/or the date of publication.

    This class should usually not be instantiated directly (rather be used in
    an (AmzSear object) but can be created by passing an HTML element to
    the constructor. If nothing is passed, an empty AmzProduct object is
    created.

    Optional Args:
        html_element (LXML root): A root for an HTML tree derived from an element on an Amazon search page.
"""
class AmzProduct(AmzBase):
    title = None
    product_url = None
    image_url = None
    rating = None
    prices = None
    extra_attributes = None 
    subtext = None
    is_sponsored = False

    _all_attrs = ['title','product_url','image_url','rating','prices',
        'extra_attributes', 'subtext', 'is_sponsored']

    def __init__(self, html_element=None, region=None):
        self._region = region or 'US'
        if html_element != None:
            html_dict = self._get_from_html(html_element)
            for k,v in html_dict.items():
                setattr(self, k, v)
            if len(html_dict) > 0:
                self._is_valid = True

    """
        Private method - used in to initialise fields from HTML

        Returns:
            dict: A dict of fields with extracted data
    """
    @capture_exception(IndexError,default={})
    def _get_from_html(self, root):
        d = {}

        # Modern extraction for current Amazon search pages (DE/UK primarily)
        title = ""
        title_els = root.cssselect("h2 span") or root.cssselect("h2 a span") or root.cssselect("span.a-text-normal")
        if title_els:
            title = title_els[0].text_content().strip()
        d['title'] = title

        
        # Product URL - robust extraction + region normalization (DE/UK focus)
        product_url = ""
        # Prefer direct /dp/ links
        for sel in ['a[href*="/dp/"]', 'h2 a', 'a[href]']:
            for le in root.cssselect(sel):
                h = le.get("href", "")
                if h and ("/dp/" in h or h.startswith("/")):
                    product_url = h
                    break
            if product_url:
                break

        sponsored_markers = ['sspa/click', 'slredirect', 'sponsored']
        is_sponsored = any(m in (product_url or '').lower() for m in sponsored_markers)
        d['is_sponsored'] = is_sponsored

        region = getattr(self, '_region', 'US')
        if product_url:
            if product_url.startswith('/'):
                d['product_url'] = build_url(product_url, region=region)
            elif 'amazon' in product_url.lower():
                try:
                    from urllib.parse import urlparse
                    parsed = urlparse(product_url)
                    path = parsed.path
                    if '/dp/' in path:
                        d['product_url'] = build_url(path, region=region)
                    else:
                        d['product_url'] = product_url
                except Exception:
                    d['product_url'] = product_url
            else:
                d['product_url'] = product_url
        else:
            d['product_url'] = ""
# Image
        img_els = root.cssselect("img.s-image") or root.cssselect("img[src]")
        if img_els:
            d['image_url'] = img_els[0].get("src")
        else:
            try:
                d['image_url'] = root.cssselect('img[src]')[0].get('src')
            except:
                d['image_url'] = None

        d['rating'] = AmzRating(root) or None

        # Prices - modern .a-price .a-offscreen is best (full formatted price)
        d['prices'] = {}
        price_els = root.cssselect("span.a-price .a-offscreen") or root.cssselect("span.a-price")
        if price_els:
            price_str = price_els[0].text_content().strip().replace("\xa0", " ")
            d['prices']["current"] = price_str
            for i, el in enumerate(price_els[:3]):
                key = "price" + str(i) if i > 0 else "current"
                d['prices'][key] = el.text_content().strip().replace("\xa0", " ")
        else:
            # old fallback (rare)
            price_names = root.cssselect('h3[data-attribute]')
            price_text = root.cssselect('span[class^="a"]')
            price_text = [x for x in price_text if re.match('^[^a-z\\-]+$',str(x.text)) and re.search('[\\.\\,]',str(x.text)) and re.search('\\d',str(x.text))]
            for i, el in enumerate(price_text[:5]):
                if i >= len(price_names):
                    price_key = str(len(d['prices']))
                else:
                    price_key = price_names[i].text or str(i)
                d['prices'][price_key] = el.text

        # subtext rough
        subtext_els = root.cssselect(".a-size-base-plus") or root.cssselect("span.a-size-small")
        if subtext_els:
            subs = []
            for el in subtext_els[:2]:
                t = el.text_content().strip()
                if t and len(t) > 3 and (not title or t != title[:len(t)]):
                    subs.append(t)
            if subs:
                d['subtext'] = subs

        d['extra_attributes'] = {}

        d['_index'] = root.get('data-index') or (root.get('id','').split('_')[-1] if root.get('id') else "")

        # clean
        cleaned = {}
        for k, v in d.items():
            if isinstance(v, str):
                cleaned[k] = v.strip()
            else:
                cleaned[k] = v
        return cleaned

    """
        Gets a list of floats from the dictionary of price text. A key can be passed
        to explicitly specify the prices to select. If the key is None, all prices keys
        are used.

        Optional Args:
            key (str or list): A key or list of keys to in the price dictionary.

        Returns:
            list: List of floats for the subset of price specified.
    """
    @requires_valid_data(default=[])
    def get_prices(self, key=None):
        keys = []
        if key == None:
            keys = self.prices.keys()
        elif isinstance(key,list):
            keys = key
        else:
            keys = [key]

        prices = []
        for k in keys:
            if k not in self.prices:
                raise KeyError(k)
            price_str = self.prices[k]
            # Handle EU format: 80,66 €  -> use . for decimal; also strip currency and spaces
            # Remove currency symbols and non-numeric except . ,
            cleaned = re.sub(r'[^\d,.\s]', '', price_str).strip()
            # If comma is used as decimal (common in DE/UK prices sometimes), normalize
            # Simple heuristic: if there's a comma and no dot, or comma after last dot? Treat last comma/dot as decimal
            if ',' in cleaned and '.' not in cleaned:
                cleaned = cleaned.replace(',', '.')
            elif ',' in cleaned and '.' in cleaned:
                # assume . is thousand, , is decimal e.g. 1.234,56 -> 1234.56
                cleaned = cleaned.replace('.', '').replace(',', '.')
            else:
                cleaned = cleaned.replace(',', '')
            # extract numbers
            matches = re.findall(r'[\d.]+', cleaned)
            for m in matches:
                try:
                    prices.append(float(m))
                except:
                    pass

        return sorted(prices)
        

    def get_main_price(self):
        """Return the primary/current price as float, or None."""
        prices = self.get_prices()
        return prices[0] if prices else None

    def get_currency_hint(self):
        """Crude currency detection from price text."""
        p = str(self.prices or {})
        if '€' in p:
            return 'EUR'
        if '£' in p:
            return 'GBP'
        if '$' in p:
            return 'USD'
        return None

    def get_asin(self):
        if not self.product_url:
            return None
        result = re.search('(?:/|%2F)dp(?:/|%2F)(B[0-9A-Z]{9})', self.product_url)
        if result is not None:
            result = result.group(1)
        return result

