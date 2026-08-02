"""
instagram_crawler.py

Crawls public Instagram profile posts using instaloader.

- Supports optional login via INSTAGRAM_USERNAME / INSTAGRAM_PASSWORD env vars
  (anonymous access is frequently blocked by Instagram).
- Reports progress through an optional callback so callers (e.g. the Flask
  background job system) can stream live status to the UI.
- Saves results as CSV into `output_dir` and returns the saved filename.
"""

import os
from datetime import datetime

import instaloader
import pandas as pd


def crawl_instagram(target_profile, max_posts=50, progress_callback=None, output_dir='data'):
    """
    Crawl `max_posts` recent posts from an Instagram profile.

    Args:
        target_profile:  Instagram username (e.g. 'bankbri_id').
        max_posts:       Maximum number of posts to collect.
        progress_callback: Optional callable(scraped_count, total, message).
        output_dir:      Directory where the resulting CSV is written.

    Returns:
        Path to the saved CSV file, or None if no data was collected.

    Raises:
        ValueError:  Profile not found, login required, or network/rate-limit.
    """
    print(f"Starting crawl for Instagram profile: {target_profile}")
    os.makedirs(output_dir, exist_ok=True)

    loader = instaloader.Instaloader(
        download_pictures=False,
        download_videos=False,
        download_video_thumbnails=False,
        download_geotags=False,
        download_comments=False,
        save_metadata=False,
        compress_json=False,
    )

    # Optional login: dramatically improves reliability vs. anonymous access.
    username = os.environ.get('INSTAGRAM_USERNAME')
    password = os.environ.get('INSTAGRAM_PASSWORD')
    if username and password:
        try:
            loader.login(username, password)
            print(f"Logged in as {username}")
        except Exception as exc:  # keep crawling anonymously on login failure
            print(f"Login failed, continuing anonymously: {exc}")

    try:
        profile = instaloader.Profile.from_username(loader.context, target_profile)
    except instaloader.exceptions.ProfileNotExistsException:
        raise ValueError(f'Instagram profile "{target_profile}" was not found.') from None
    except instaloader.exceptions.LoginRequiredException:
        raise ValueError(
            'Instagram requires login to view this profile. '
            'Set INSTAGRAM_USERNAME / INSTAGRAM_PASSWORD environment variables '
            'and try again.'
        ) from None
    except instaloader.exceptions.ConnectionException as exc:
        raise ValueError(f'Could not connect to Instagram (rate limit or network): {exc}') from None

    posts_data = []
    count = 0
    for post in profile.get_posts():
        if count >= max_posts:
            break

        owner = (
            getattr(post, 'owner_username', None)
            or (post.owner_profile.username if post.owner_profile else None)
            or target_profile
        )
        posts_data.append({
            'source': 'Instagram',
            'id': post.shortcode,
            'username': owner,
            'date': post.date_local.strftime('%Y-%m-%d %H:%M:%S'),
            'likes': post.likes,
            'comments_count': post.comments,
            'caption': post.caption,
            'url': f"https://www.instagram.com/p/{post.shortcode}/",
            'image': getattr(post, 'url', None),  # display media URL
            'is_video': post.is_video,
        })
        count += 1
        print(f"Scraped post {count}/{max_posts}: {post.shortcode}")
        if progress_callback:
            progress_callback(count, max_posts, f"Scraped post {count}/{max_posts}")

    if not posts_data:
        print("No data collected.")
        return None

    df = pd.DataFrame(posts_data)
    filename = os.path.join(
        output_dir,
        f"instagram_{target_profile}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv",
    )
    df.to_csv(filename, index=False, encoding='utf-8')
    print(f"Data saved to {filename}")
    return filename


if __name__ == "__main__":
    target = input("Enter Instagram username/profile to crawl: ")
    try:
        max_posts = int(input("Max posts to crawl [50]: ") or 50)
    except ValueError:
        max_posts = 50
    crawl_instagram(target, max_posts=max_posts)
