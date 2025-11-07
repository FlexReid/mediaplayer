from flask import Flask, request, render_template
import requests, re
from urllib.parse import urljoin, urlparse
from rapidfuzz import process, fuzz

app = Flask(__name__)

API_KEY = "46067132"
OMDB_CONFIDENCE_THRESHOLD = 10

# ----------------------------
# OMDb search helpers
# ----------------------------
def search_omdb(title):
    try:
        r = requests.get(f"http://www.omdbapi.com/?s={title}&apikey={API_KEY}", timeout=10)
        data = r.json()
    except Exception as e:
        return []
    return data.get("Search", []) if data.get("Response") == "True" else []

def get_best_match(title, results, threshold=OMDB_CONFIDENCE_THRESHOLD):
    titles = [r["Title"] for r in results]
    best_title, score, idx = process.extractOne(title, titles, scorer=fuzz.token_sort_ratio)
    if score > threshold:
        return results[idx]
    return None

# ----------------------------
# Video URL extraction
# ----------------------------
def get_player_iframe_src(vsrc_url):
    r = requests.get(vsrc_url, headers={"User-Agent": "Mozilla/5.0"}, timeout=10)
    m_iframe = re.search(
        r'<div[^>]+id=["\']the_frame["\'][^>]*>.*?<iframe[^>]+id=["\']player_iframe["\'][^>]*src=["\']([^"\']+)["\']',
        r.text, re.IGNORECASE | re.DOTALL
    )
    if m_iframe:
        iframe_src = m_iframe.group(1)
        if iframe_src.startswith("//"):
            iframe_src = "https:" + iframe_src
        elif iframe_src.startswith("/"):
            iframe_src = urljoin(vsrc_url, iframe_src)
        elif not urlparse(iframe_src).scheme:
            iframe_src = urljoin(vsrc_url, iframe_src)
        return iframe_src
    raise Exception("Could not find first iframe src")

def get_second_src_from_cloudnestra(first_src):
    full_url = urljoin("https://cloudnestra.com/", first_src.lstrip("/"))
    r = requests.get(full_url, headers={"User-Agent": "Mozilla/5.0"}, timeout=10)
    m_src = re.search(
        r"loadIframe\s*\(.*?\)\s*{.*?src:\s*['\"]([^'\"]+)['\"]",
        r.text, re.IGNORECASE | re.DOTALL
    )
    if m_src:
        second_src = m_src.group(1)
        if second_src.startswith("//"):
            second_src = "https:" + second_src
        elif second_src.startswith("/"):
            second_src = urljoin("https://cloudnestra.com/", second_src)
        return second_src
    raise Exception("Could not find second src in loadIframe")

def get_tmstr1_url(second_src):
    full_url = urljoin("https://cloudnestra.com/", second_src.lstrip("/"))
    r = requests.get(full_url, headers={"User-Agent": "Mozilla/5.0"}, timeout=10)
    m_file = re.search(
        r"Playerjs\([^)]*file:\s*['\"]([^'\"]+)['\"]",
        r.text, re.IGNORECASE | re.DOTALL
    )
    if m_file:
        tmstr1_url = m_file.group(1)
        if tmstr1_url.startswith("//"):
            tmstr1_url = "https:" + tmstr1_url
        elif tmstr1_url.startswith("/"):
            tmstr1_url = urljoin("https://cloudnestra.com/", tmstr1_url)
        return tmstr1_url
    raise Exception("Could not find tmstr1 URL")

def get_last_index_from_m3u8(tmstr1_url):
    r = requests.get(tmstr1_url, headers={"User-Agent": "Mozilla/5.0"}, timeout=10)
    lines = r.text.strip().splitlines()
    index_files = [line for line in lines if line and not line.startswith("#")]
    if not index_files:
        raise Exception("No index files found in m3u8")
    last_index = index_files[-1]
    if not last_index.startswith("http"):
        last_index = urljoin(tmstr1_url, last_index)
    return last_index

# ----------------------------
# Flask Routes
# ----------------------------
@app.route("/", methods=["GET", "POST"])
def index():
    video_url = None
    error = None
    if request.method == "POST":
        title = request.form.get("title")
        season = request.form.get("season", "1")
        episode = request.form.get("episode", "1")
        try:
            results = search_omdb(title)
            best = get_best_match(title, results)
            if not best:
                raise Exception("No confident match found on OMDb.")
            imdb_id = best['imdbID']
            show_type = best['Type']
            if show_type.lower() == "series":
                vsrc_url = f"https://vsrc.su/embed/tv?imdb={imdb_id}&season={season}&episode={episode}&dts=dd"
            else:
                vsrc_url = f"https://vsrc.su/embed/movie?imdb={imdb_id}&dts=dd"

            first_src = get_player_iframe_src(vsrc_url)
            second_src = get_second_src_from_cloudnestra(first_src)
            tmstr1_url = get_tmstr1_url(second_src)
            last_index_url = get_last_index_from_m3u8(tmstr1_url)

            video_url = last_index_url
        except Exception as e:
            error = str(e)
    return render_template("index.html", video_url=video_url, error=error)

if __name__ == "__main__":
    app.run(host='0.0.0.0', port=8080, debug=True)


