# paperfit/sources.py — get a paper's text from whatever the user has.
#
# Being arXiv-only means a whole field looks at the tool and concludes it is not
# for them. A researcher should be able to paste a DOI, a URL, a title, or drop
# a PDF on disk, and have it work.
#
# Coverage, all free and key-less:
#   OpenAlex      ~250M works, every discipline, and open-access PDF links
#   arXiv         fast path for preprints, HTML full text
#   Europe PMC    biomedical, including full text
#   Crossref      DOI metadata for anything with a publisher
#   local PDF     whatever the user already downloaded
from __future__ import annotations

import io
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path

UA = "paperfit/0.1 (open-source research triage; polite)"
_MIN_INTERVAL = 1.0
_last = [0.0]

ARXIV_RE = re.compile(r"\b(\d{4}\.\d{4,5})(v\d+)?\b")
DOI_RE = re.compile(r"\b(10\.\d{4,9}/[-._;()/:a-z0-9A-Z]+)\b")


@dataclass
class Paper:
    ident: str
    title: str = ""
    text: str = ""
    source: str = ""          # which route produced the text
    url: str = ""
    doi: str = ""
    licence: str = ""
    year: int | None = None
    is_full_text: bool = False

    @property
    def usable(self) -> bool:
        return len(self.text) > 400


def _get(url: str, timeout: int = 45, retries: int = 3) -> bytes:
    """Polite fetch with backoff. Public APIs 429 when hammered."""
    for attempt in range(1, retries + 1):
        wait = _MIN_INTERVAL - (time.monotonic() - _last[0])
        if wait > 0:
            time.sleep(wait)
        _last[0] = time.monotonic()
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code not in (429, 503) or attempt == retries:
                raise
            time.sleep(5 * attempt)
    raise RuntimeError("unreachable")


def _html_to_text(raw: str) -> str:
    t = re.sub(r"<script.*?</script>|<style.*?</style>", " ", raw, flags=re.DOTALL | re.I)
    t = re.sub(r"<[^>]+>", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def pdf_to_text(data: bytes, max_pages: int = 40) -> str:
    """Extract text from a PDF. Optional dependency — absence is not fatal."""
    try:
        import pypdf
    except ImportError:
        return ""
    try:
        rd = pypdf.PdfReader(io.BytesIO(data))
        pages = [(p.extract_text() or "") for p in rd.pages[:max_pages]]
        return re.sub(r"\s+", " ", " ".join(pages)).strip()
    except Exception:
        return ""


# ---------------------------------------------------------------- routes
def from_arxiv(aid: str) -> Paper:
    p = Paper(ident=aid, url=f"https://arxiv.org/abs/{aid}")
    try:
        xml = _get(f"http://export.arxiv.org/api/query?id_list={aid}").decode(
            "utf-8", "replace")
        # The feed itself has a <title> before the entry's, so take the LAST one.
        titles = re.findall(r"<title>(.*?)</title>", xml, re.DOTALL)
        if titles:
            p.title = " ".join(titles[-1].split())
        lic = re.search(r"<link[^>]*rel=\"license\"[^>]*href=\"([^\"]+)", xml)
        if lic:
            p.licence = lic.group(1)
    except Exception:
        pass
    for url, full in ((f"https://arxiv.org/html/{aid}v1", True),
                      (f"https://arxiv.org/abs/{aid}", False)):
        try:
            t = _html_to_text(_get(url).decode("utf-8", "replace"))
            if len(t) > len(p.text):
                p.text, p.source, p.is_full_text = t, "arxiv-html", full
            if full and len(t) > 5000:
                break
        except Exception:
            continue
    if not p.usable:
        try:
            p.text = pdf_to_text(_get(f"https://arxiv.org/pdf/{aid}"))
            p.source, p.is_full_text = "arxiv-pdf", True
        except Exception:
            pass
    return p


def from_openalex(query: str, by: str = "search") -> Paper | None:
    """OpenAlex covers every discipline and points at open-access PDFs."""
    if by == "doi":
        url = f"https://api.openalex.org/works/doi:{urllib.parse.quote(query, safe='')}"
    else:
        url = ("https://api.openalex.org/works?search="
               + urllib.parse.quote(query) + "&per-page=1")
    try:
        d = json.loads(_get(url))
    except Exception:
        return None
    w = d if by == "doi" else (d.get("results") or [None])[0]
    if not w:
        return None

    p = Paper(ident=query, title=w.get("title") or "", doi=(w.get("doi") or ""),
              year=w.get("publication_year"), source="openalex")
    loc = w.get("best_oa_location") or w.get("primary_location") or {}
    p.licence = loc.get("license") or ""
    p.url = loc.get("landing_page_url") or w.get("id") or ""

    # arXiv is cheaper and gives cleaner text - prefer it when available
    if p.doi and "arxiv" in p.doi.lower():
        m = ARXIV_RE.search(p.doi)
        if m:
            ap = from_arxiv(m.group(1))
            if ap.usable:
                ap.title = ap.title or p.title
                ap.doi, ap.licence, ap.year = p.doi, p.licence, p.year
                return ap

    # Try every open-access location, not just the "best" one — the preferred
    # location often has no direct PDF while another mirror does.
    candidates = []
    for l in ([loc] + (w.get("locations") or [])):
        u = (l or {}).get("pdf_url")
        if u and u not in candidates:
            candidates.append(u)
    for pdf_url in candidates[:3]:
        try:
            txt = pdf_to_text(_get(pdf_url, timeout=90))
            if len(txt) > len(p.text):
                p.text, p.source, p.is_full_text = txt, "openalex-pdf", True
            if p.usable:
                break
        except Exception:
            continue

    # Still no full text: the work may be on arXiv under a different id, or in
    # Europe PMC. An abstract-only result is a weaker verdict, so it is worth
    # one more lookup before settling for it.
    if not p.is_full_text and p.title:
        alt = from_arxiv_by_title(p.title)
        if alt and alt.usable:
            alt.title, alt.doi, alt.year = p.title, p.doi, p.year
            return alt

    if not p.usable:
        ab = w.get("abstract_inverted_index")
        if ab:
            words = sorted(((i, t) for t, idx in ab.items() for i in idx))
            p.text = f"{p.title}. Abstract " + " ".join(t for _, t in words)
            p.source, p.is_full_text = "openalex-abstract", False

    # OpenAlex sometimes has the record but neither an abstract nor an OA copy —
    # common for closed publishers. Returning an empty Paper makes the tool look
    # like it does not cover that publisher at all, so try two more routes.
    if not p.usable and p.doi:
        for route, label in ((lambda: from_crossref_abstract(p.doi), "crossref"),
                             (lambda: from_europepmc(f'DOI:"{p.doi}"'), "europepmc")):
            try:
                alt = route()
            except Exception:
                alt = None
            if alt and alt.usable:
                alt.title = alt.title or p.title
                alt.doi, alt.year = p.doi, alt.year or p.year
                return alt
    if not p.usable and p.title:
        alt = from_europepmc(p.title)
        if alt and alt.usable:
            return alt
    return p


def from_crossref_abstract(doi: str) -> Paper | None:
    """Crossref holds metadata for essentially every published DOI, and often an
    abstract even when the publisher is closed. Not full text, but enough to
    reject a paper — and far better than returning nothing."""
    doi = doi.replace("https://doi.org/", "").strip()
    try:
        d = json.loads(_get("https://api.crossref.org/works/"
                            + urllib.parse.quote(doi, safe="")))["message"]
    except Exception:
        return None
    title = " ".join((d.get("title") or [""])[0].split())
    abstract = _html_to_text(d.get("abstract") or "")
    if not title and not abstract:
        return None
    p = Paper(ident=doi, title=title, doi=doi, source="crossref-abstract",
              year=(d.get("issued", {}).get("date-parts") or [[None]])[0][0])
    lic = (d.get("license") or [{}])[0].get("URL", "")
    p.licence = lic
    p.text = f"{title}. Abstract {abstract}" if abstract else title
    p.url = d.get("URL", "")
    return p


def from_arxiv_by_title(title: str) -> Paper | None:
    """Many journal papers have a free arXiv preprint under a different id."""
    try:
        q = urllib.parse.quote(f'ti:"{title[:120]}"')
        xml = _get(f"http://export.arxiv.org/api/query?search_query={q}"
                   f"&max_results=1").decode("utf-8", "replace")
        m = re.search(r"arxiv\.org/abs/(\d{4}\.\d{4,5})", xml)
        return from_arxiv(m.group(1)) if m else None
    except Exception:
        return None


def from_europepmc(query: str) -> Paper | None:
    """Biomedical literature, including full text for open-access records."""
    try:
        d = json.loads(_get(
            "https://www.ebi.ac.uk/europepmc/webservices/rest/search?query="
            + urllib.parse.quote(query) + "&format=json&pageSize=1&resultType=core"))
        r = (d.get("resultList", {}).get("result") or [None])[0]
    except Exception:
        return None
    if not r:
        return None
    p = Paper(ident=query, title=r.get("title", ""), doi=r.get("doi", ""),
              source="europepmc", year=int(r.get("pubYear") or 0) or None)
    pmcid = r.get("pmcid")
    if pmcid and r.get("isOpenAccess") == "Y":
        try:
            xml = _get("https://www.ebi.ac.uk/europepmc/webservices/rest/"
                       f"{pmcid}/fullTextXML").decode("utf-8", "replace")
            p.text, p.source, p.is_full_text = _html_to_text(xml), "europepmc-fulltext", True
        except Exception:
            pass
    if not p.usable and r.get("abstractText"):
        p.text = f"{p.title}. Abstract " + _html_to_text(r["abstractText"])
        p.source = "europepmc-abstract"
    return p


def from_pdf_file(path: str) -> Paper:
    data = Path(path).read_bytes()
    txt = pdf_to_text(data)
    return Paper(ident=Path(path).name, title=Path(path).stem, text=txt,
                 source="local-pdf", is_full_text=bool(txt), url=str(path))


def from_url(url: str) -> Paper:
    data = _get(url, timeout=90)
    if data[:4] == b"%PDF":
        return Paper(ident=url, text=pdf_to_text(data), source="url-pdf",
                     is_full_text=True, url=url)
    txt = _html_to_text(data.decode("utf-8", "replace"))
    return Paper(ident=url, text=txt, source="url-html",
                 is_full_text=len(txt) > 5000, url=url)


# ---------------------------------------------------------------- resolver
def resolve(ident: str) -> Paper | None:
    """Accept whatever the researcher has: arXiv id, DOI, URL, PDF, or a title.

    Tries the cheapest route that can produce full text, and falls back rather
    than failing — an abstract is enough to reject a paper, just never enough to
    adopt one.
    """
    s = ident.strip()

    if s.lower().endswith(".pdf") and Path(s).exists():
        return from_pdf_file(s)

    if s.startswith(("http://", "https://")):
        m = ARXIV_RE.search(s)
        if "arxiv.org" in s and m:
            return from_arxiv(m.group(1))
        d = DOI_RE.search(s)
        if d:
            return from_openalex(d.group(1), by="doi") or from_url(s)
        return from_url(s)

    d = DOI_RE.fullmatch(s) or DOI_RE.search(s)
    if d and s.startswith("10."):
        return (from_openalex(d.group(1), by="doi")
                or from_europepmc(f'DOI:"{d.group(1)}"'))

    m = ARXIV_RE.fullmatch(s.replace("arXiv:", "").strip())
    if m:
        return from_arxiv(m.group(1))

    # free text: a title or a topic. Prefer whichever route yields full text.
    best = None
    for route in (from_openalex, from_europepmc):
        p = route(s)
        if p and p.is_full_text and p.usable:
            return p
        if p and p.usable and best is None:
            best = p
    return best


# ---------------------------------------------------------------- discovery
@dataclass
class Candidate:
    ident: str
    title: str
    abstract: str
    year: int | None
    source: str
    url: str = ""
    doi: str = ""
    cited_by: int = 0

    @property
    def blob(self) -> str:
        return f"{self.title}. {self.abstract}"


def _openalex_search(query: str, limit: int, since_year: int | None) -> list[Candidate]:
    # `search=` alone matches loosely across full records — a query like
    # "ternary quantization" comes back full of materials-science papers. The
    # title_and_abstract filter is far more precise for topical discovery.
    filters = [f"title_and_abstract.search:{query}"]
    if since_year:
        filters.append(f"from_publication_date:{since_year}-01-01")
    url = ("https://api.openalex.org/works?filter="
           + urllib.parse.quote(",".join(filters), safe=":,")
           + f"&per-page={min(limit, 50)}&sort=publication_date:desc")
    try:
        d = json.loads(_get(url))
    except Exception:
        return []
    out = []
    for w in d.get("results", []):
        ab = w.get("abstract_inverted_index")
        text = ""
        if ab:
            words = sorted(((i, t) for t, idx in ab.items() for i in idx))
            text = " ".join(t for _, t in words)
        doi = (w.get("doi") or "").replace("https://doi.org/", "")
        ident = doi or (w.get("id") or "").rsplit("/", 1)[-1]
        m = ARXIV_RE.search(doi)
        if m:
            ident = m.group(1)
        out.append(Candidate(ident=ident, title=w.get("title") or "", abstract=text,
                             year=w.get("publication_year"), source="openalex",
                             url=w.get("id") or "", doi=doi,
                             cited_by=w.get("cited_by_count") or 0))
    return out


def _arxiv_query_forms(query: str) -> list[str]:
    """Progressively looser arXiv queries, tightest first.

    ANDing every word as its own quoted phrase (the old behaviour) demands that
    all of them co-occur verbatim, which returns nothing for an ordinary
    multi-word query: measured against the live API, a four-word query built
    that way returned 0 results where its two-word head phrase returned 100.
    arXiv was therefore contributing almost nothing to a sweep while the other
    sources carried it, which is invisible unless you count per-source hits.

    So: try the whole query as a phrase, then AND, then OR, and take the first
    form that actually returns something.
    """
    terms = [t for t in re.split(r"\s+", query.strip()) if t]
    if not terms:
        return [f"all:{query}"]
    forms = [f'all:"{" ".join(terms)}"']            # exact phrase
    if len(terms) > 1:
        forms.append(" AND ".join(f'all:"{t}"' for t in terms))   # all words
        forms.append(" OR ".join(f'all:"{t}"' for t in terms))    # any word
    return forms


def _arxiv_search(query: str, limit: int) -> list[Candidate]:
    # Relevance, not recency: sorting by submittedDate buries the established
    # result you are looking for under last week's preprints.
    xml = ""
    for q in _arxiv_query_forms(query):
        url = ("http://export.arxiv.org/api/query?search_query="
               + urllib.parse.quote(q)
               + f"&max_results={limit}&sortBy=relevance&sortOrder=descending")
        try:
            xml = _get(url).decode("utf-8", "replace")
        except Exception:
            return []
        if re.search(r"<entry>", xml):
            break
    if not xml:
        return []
    out = []
    for entry in re.findall(r"<entry>(.*?)</entry>", xml, re.DOTALL):
        aid = re.search(r"arxiv\.org/abs/(\d{4}\.\d{4,5})", entry)
        title = re.search(r"<title>(.*?)</title>", entry, re.DOTALL)
        summ = re.search(r"<summary>(.*?)</summary>", entry, re.DOTALL)
        pub = re.search(r"<published>(\d{4})", entry)
        if not aid:
            continue
        out.append(Candidate(
            ident=aid.group(1),
            title=" ".join((title.group(1) if title else "").split()),
            abstract=" ".join((summ.group(1) if summ else "").split()),
            year=int(pub.group(1)) if pub else None, source="arxiv",
            url=f"https://arxiv.org/abs/{aid.group(1)}"))
    return out


def _europepmc_search(query: str, limit: int) -> list[Candidate]:
    try:
        d = json.loads(_get(
            "https://www.ebi.ac.uk/europepmc/webservices/rest/search?query="
            + urllib.parse.quote(query)
            + f"&format=json&pageSize={limit}&resultType=core&sort=P_PDATE_D%20desc"))
    except Exception:
        return []
    out = []
    for r in d.get("resultList", {}).get("result", []):
        out.append(Candidate(
            ident=r.get("doi") or r.get("id") or "",
            title=r.get("title", ""), abstract=_html_to_text(r.get("abstractText", "")),
            year=int(r.get("pubYear") or 0) or None, source="europepmc",
            doi=r.get("doi", ""), cited_by=int(r.get("citedByCount") or 0)))
    return out


def discover(queries: list[str], limit_per_query: int = 25,
             since_year: int | None = None,
             sources: tuple[str, ...] = ("openalex", "arxiv", "europepmc"),
             log=print) -> list[Candidate]:
    """Search several corpora at once and return de-duplicated candidates.

    Breadth is the point: a researcher should not have to know which database
    indexes their field. OpenAlex alone spans ~250M works across every
    discipline; arXiv and Europe PMC add fresher preprints in their areas.
    """
    routes = {"openalex": lambda q: _openalex_search(q, limit_per_query, since_year),
              "arxiv": lambda q: _arxiv_search(q, limit_per_query),
              "europepmc": lambda q: _europepmc_search(q, limit_per_query)}
    seen: dict[str, Candidate] = {}
    for q in queries:
        for name in sources:
            got = routes[name](q)
            new = 0
            for c in got:
                if not c.ident or not c.title:
                    continue
                key = re.sub(r"[^a-z0-9]+", "", c.title.lower())[:70]
                if key in seen:
                    continue
                seen[key] = c
                new += 1
            log(f"   {name:11} {q[:44]:46} {len(got):3} found, {new:3} new")
    return list(seen.values())
