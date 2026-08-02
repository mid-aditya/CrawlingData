"""
facebook_crawler.py

Crawls public Facebook page posts using facebook-scraper.

NOTE: facebook-scraper is unmaintained and Meta changes its frontend often, so
this crawler may fail or return nothing. It is kept behind a lazy import so the
rest of the app still works if the package is missing.

Reports progress through an optional callback (total is unknown for Facebook,
so callers should treat total as None / indeterminate).
"""

import os
from datetime import datetime

import pandas as pd


def crawl_facebook(target_page, pages=2, progress_callback=None, output_dir='data'):
    """
    Crawl recent posts from a public Facebook page.

    Args:
        target_page:  Facebook page name or numeric page id (e.g. 'nintendo').
        pages:        Number of pagination pages to fetch.
        progress_callback: Optional callable(scraped_count, total=None, message).
        output_dir:   Directory where the resulting CSV is written.

    Returns:
        Path to the saved CSV file, or None if no data was collected.

    Raises:
        RuntimeError: Package missing, or page unreachable/not public.
    """
    print(f"Starting crawl for Facebook page: {target_page}")
    os.makedirs(output_dir, exist_ok=True)

    try:
        from facebook_scraper import get_posts
    except ImportError as exc:
        raise RuntimeError(
            'The "facebook-scraper" package is not installed. '
            'Run: pip install -r requirements.txt'
        ) from exc

    posts_data = []
    count = 0
    try:
        for post in get_posts(target_page, pages=pages):
            posts_data.append({
                'source': 'Facebook',
                'id': post.get('post_id'),
                'date': post.get('time'),
                'text': post.get('text'),
                'likes': post.get('likes'),
                'comments_count': post.get('comments'),
                'shares': post.get('shares'),
                'url': post.get('post_url'),
                'image': post.get('image'),
                'link': post.get('link'),
            })
            count += 1
            print(f"Scraped post: {post.get('post_id')}")
            if progress_callback:
                progress_callback(count, None, f"Scraped post {count}")
    except Exception as exc:
        print(f"Warning: crawl stopped early ({exc}). Collected {count} posts so far.")
        if count == 0:
            raise RuntimeError(
                f'Could not crawl Facebook page "{target_page}". '
                'Ensure the page is public and that facebook-scraper still works '
                '(Meta changes frequently break it).'
            ) from exc

    if not posts_data:
        print("No data collected.")
        return None

    df = pd.DataFrame(posts_data)
    filename = os.path.join(
        output_dir,
        f"facebook_{target_page}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv",
    )
    df.to_csv(filename, index=False, encoding='utf-8')
    print(f"Data saved to {filename}")
    return filename


if __name__ == "__main__":
    target = input("Enter Facebook Page ID or Name (e.g., 'nintendo'): ")
    try:
        pages = int(input("Pages to crawl [2]: ") or 2)
    except ValueError:
        pages = 2
    crawl_facebook(target, pages=pages)
