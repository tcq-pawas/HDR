"""
Shared blog-fetching logic used by both the public website views
(Apps/PublicPage/views.py) and the REST API (Apps/PublicPage/api_views.py).

All content is pulled live from the configured InsightCMS instance —
the same source the website uses.
"""
import json
import logging
import re
import urllib.request
import xml.etree.ElementTree as ET
from urllib.parse import urlparse

from django.conf import settings

logger = logging.getLogger(__name__)

ALLOWED_RSS_DOMAINS = [
    '127.0.0.1',
    'localhost',
    'heydayrealty.com',
    'www.heydayrealty.com',
]

DEFAULT_BLOG_IMAGE = (
    'https://images.unsplash.com/photo-1500382017468-9049fed747ef'
    '?auto=format&fit=crop&w=800&q=80'
)


def _cms_config():
    cms_base = getattr(settings, 'INSIGHT_CMS_BASE_URL', 'http://127.0.0.1:8000').rstrip('/')
    company_slug = getattr(settings, 'INSIGHT_CMS_COMPANY_SLUG', 'hd-reality')
    return cms_base, company_slug


def _fetch_rss_items(rss_url):
    """Return (channel_title, items) parsed from an RSS feed, or (None, [])."""
    parsed = urlparse(rss_url)
    hostname = parsed.hostname or ''
    if hostname not in ALLOWED_RSS_DOMAINS:
        logger.warning("Blog RSS fetch blocked for host: %s", hostname)
        return None, []

    req = urllib.request.Request(
        rss_url,
        headers={'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)'}
    )
    with urllib.request.urlopen(req, timeout=5) as response:
        xml_data = response.read()
    root = ET.fromstring(xml_data)

    channel = root.find('channel')
    if channel is None:
        return None, []

    title_elem = channel.find('title')
    feed_title = title_elem.text if title_elem is not None and title_elem.text else 'Blogs & News'

    items = []
    for item in channel.findall('item'):
        enclosure = item.find('enclosure')
        image_url = ''
        if enclosure is not None and enclosure.get('type', '').startswith('image'):
            image_url = enclosure.get('url', '')
        items.append({
            'title': item.findtext('title', 'No Title'),
            'link': item.findtext('link', '#'),
            'pub_date': item.findtext('pubDate', ''),
            'description': item.findtext('description', ''),
            'image_url': image_url or DEFAULT_BLOG_IMAGE,
        })
    return feed_title, items


def fetch_blogs_feed():
    """Return (blogs, feed_title, error_message) for the blogs listing page/API."""
    cms_base, company_slug = _cms_config()
    rss_url = f"{cms_base}/company/{company_slug}/rss/"

    try:
        feed_title, blogs = _fetch_rss_items(rss_url)
        return blogs, feed_title or 'Blogs & News', None
    except Exception as exc:
        logger.exception("Failed to fetch blogs RSS feed")
        return [], 'Blogs & News', f"Could not load blogs: {exc}"


def fetch_blog_detail(slug):
    """
    Fetch full blog content (CMS page + RSS fallback) and live comments.
    Returns a dict ready for JSON/template use, or None if the blog
    cannot be found at all.
    """
    cms_base, company_slug = _cms_config()
    cms_blog_url = f"{cms_base}/blog/{slug}/"
    rss_url = f"{cms_base}/company/{company_slug}/rss/"

    blog = {
        'title': slug.replace('-', ' ').title(),
        'slug': slug,
        'author': 'Sham Sr',
        'pub_date': '',
        'description': '',
        'image_url': '',
        'body_html': '',
    }
    found = False

    # 1. Fetch live full rich HTML body from the CMS page
    try:
        req = urllib.request.Request(
            cms_blog_url,
            headers={'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)'}
        )
        with urllib.request.urlopen(req, timeout=4) as response:
            html = response.read().decode('utf-8')

        title_m = re.search(r'<h1[^>]*>([\s\S]*?)</h1>', html)
        if title_m:
            blog['title'] = title_m.group(1).strip()
            found = True

        desc_m = re.search(r'<p class="text-secondary mb-0 border-start[^>]*>([\s\S]*?)</p>', html)
        if desc_m:
            blog['description'] = desc_m.group(1).strip()

        img_m = re.search(r'<div class="bp-detail-image-box[^\"]*">(?:[\s\S]*?)<img[^>]+src=[\"\']([^\"\']+)[\"\']', html)
        if img_m:
            img_url = img_m.group(1)
            if img_url.startswith('/'):
                img_url = cms_base + img_url
            blog['image_url'] = img_url

        author_m = re.search(r'By <strong>([\s\S]*?)</strong>', html)
        if author_m:
            blog['author'] = author_m.group(1).strip()

        date_m = re.search(r'Published on\s*([A-Za-z0-9, ]+)', html)
        if date_m:
            blog['pub_date'] = date_m.group(1).strip()

        body_start = html.find('class="blog-content')
        if body_start != -1:
            content_open = html.find('>', body_start) + 1
            content_close = html.find('<!-- Tags', content_open)
            if content_close == -1:
                content_close = html.find('<!-- ─── Comments', content_open)
            if content_close == -1:
                content_close = html.find('</main>', content_open)

            body_chunk = html[content_open:content_close].strip()
            if body_chunk.endswith('</div>'):
                body_chunk = body_chunk[:-6].strip()

            # Fix relative media and static URLs
            body_chunk = body_chunk.replace('src="/media/', f'src="{cms_base}/media/')
            body_chunk = body_chunk.replace('src="/static/', f'src="{cms_base}/static/')
            blog['body_html'] = body_chunk
            found = True

    except Exception as exc:
        logger.info("Direct CMS fetch failed for blog %s, trying RSS: %s", slug, exc)

    # 2. Fallback to RSS metadata if needed
    if not found or not blog['body_html'] or not blog['image_url']:
        try:
            _, items = _fetch_rss_items(rss_url)
            for item in items:
                link = item.get('link', '')
                item_slug = link.strip('/').split('/')[-1] if link else ''
                if item_slug == slug or slug in link:
                    found = True
                    if blog['title'] == slug.replace('-', ' ').title():
                        blog['title'] = item.get('title', blog['title'])
                    if not blog['pub_date']:
                        blog['pub_date'] = item.get('pub_date', '')
                    if not blog['description']:
                        blog['description'] = item.get('description', '')
                    if not blog['image_url']:
                        blog['image_url'] = item.get('image_url', '')
                    break
        except Exception as exc:
            logger.info("RSS fallback failed for blog %s: %s", slug, exc)

    if not found:
        return None

    # 3. Fetch live approved comments from CMS
    comments, comments_count, allow_comments = fetch_blog_comments(slug)
    blog['allow_comments'] = allow_comments

    return {
        'blog': blog,
        'comments': comments,
        'comments_count': comments_count,
        'allow_comments': allow_comments,
    }


def fetch_blog_comments(slug):
    """Return (comments, count, allow_comments) for a blog slug."""
    cms_base, _ = _cms_config()
    comments_api_url = f"{cms_base}/blogs/{slug}/comments/api/"

    try:
        req = urllib.request.Request(
            comments_api_url,
            headers={'User-Agent': 'HeyDay-Client/1.0'}
        )
        with urllib.request.urlopen(req, timeout=4) as resp:
            data = json.loads(resp.read().decode('utf-8'))
        if data.get('success'):
            return (
                data.get('comments', []),
                data.get('count', 0),
                data.get('allow_comments', True),
            )
    except Exception as exc:
        logger.info("Failed to fetch comments for blog %s: %s", slug, exc)
    return [], 0, True


def submit_blog_comment(slug, author_name, author_email, content, parent_id=None):
    """Submit a comment to the CMS. Returns (success, message)."""
    cms_base, _ = _cms_config()
    comments_submit_url = f"{cms_base}/blogs/{slug}/comments/submit/"

    if not content or not str(content).strip():
        return False, 'Please fill in both Name and Comment.'

    try:
        payload = json.dumps({
            'author_name': author_name or 'Reader',
            'author_email': author_email or '',
            'content': str(content).strip(),
            'parent_id': parent_id if parent_id else None,
        }).encode('utf-8')
        req = urllib.request.Request(
            comments_submit_url,
            data=payload,
            headers={'Content-Type': 'application/json', 'User-Agent': 'HeyDay-Client/1.0'}
        )
        with urllib.request.urlopen(req, timeout=5) as resp:
            data = json.loads(resp.read().decode('utf-8'))
        if data.get('success'):
            return True, data.get('message', 'Your comment has been submitted and is awaiting approval.')
        return False, data.get('error', 'Could not post comment.')
    except Exception as exc:
        logger.exception("Failed to submit comment for blog %s", slug)
        return False, f'Failed to post comment: {exc}'


def delete_blog_comment(slug, comment_id):
    """Delete a comment via the CMS. Returns (success, message)."""
    cms_base, _ = _cms_config()
    comments_submit_url = f"{cms_base}/blogs/{slug}/comments/submit/"

    if not comment_id:
        return False, 'Missing comment id.'

    try:
        payload = json.dumps({
            'action': 'delete',
            'comment_id': comment_id,
        }).encode('utf-8')
        req = urllib.request.Request(
            comments_submit_url,
            data=payload,
            headers={'Content-Type': 'application/json', 'User-Agent': 'HeyDay-Client/1.0'}
        )
        with urllib.request.urlopen(req, timeout=5) as resp:
            data = json.loads(resp.read().decode('utf-8'))
        if data.get('success'):
            return True, 'Comment deleted successfully.'
        return False, data.get('error', 'Could not delete comment.')
    except Exception as exc:
        logger.exception("Failed to delete comment %s for blog %s", comment_id, slug)
        return False, f'Failed to delete comment: {exc}'
